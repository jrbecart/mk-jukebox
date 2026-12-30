#!/usr/bin/env python3
# Game catalogue for the MK Jukebox "Games" page (imported by playweb.py).
#
# Reads EmulationStation's own files, so it always matches the arcade menu:
#   /userdata/roms/<system>/gamelist.xml              games + box art + metadata
#   .../emulationstation/collections/custom-*.cfg     "2 Players", "Adventure", ...
#   /usr/share/emulationstation/es_systems.cfg        system full names
# The catalogue is cached and rebuilt when a gamelist or collection file changes.
# Games are launched by id (never by a path sent from the phone) through ES's API.
import hashlib, json, os, re, threading, xml.etree.ElementTree as ET

ROMS = "/userdata/roms"
COLLECTIONS = "/userdata/system/configs/emulationstation/collections"
ES_SYSTEMS = ["/usr/share/emulationstation/es_systems.cfg",
              "/userdata/system/configs/emulationstation/es_systems_custom.cfg"]
SKIP_SYSTEMS = {"music", "kodi-shortcuts", "windows_installers", "moonlight", "steam",
                "imageviewer", "ports_installers"}
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
THUMBS = "/userdata/system/cache/mkgames-thumbs"   # small WebP copies of the box art
THUMB_W = 300

_lock = threading.Lock()
_cache = {"sig": None, "games": [], "by_id": {}, "json": b""}


def max_players(text):
    """'1-4' -> 4, '4+' -> 4, '' -> 0."""
    nums = [int(n) for n in re.findall(r"\d+", text or "")]
    return max(nums) if nums else 0


def _files():
    """Every file the catalogue depends on (its mtimes make the cache key)."""
    out = []
    try:
        for s in sorted(os.listdir(ROMS)):
            if s not in SKIP_SYSTEMS:
                p = os.path.join(ROMS, s, "gamelist.xml")
                if os.path.isfile(p):
                    out.append(p)
    except OSError:
        pass
    try:
        out += sorted(os.path.join(COLLECTIONS, f) for f in os.listdir(COLLECTIONS)
                      if f.startswith("custom-") and f.endswith(".cfg"))
    except OSError:
        pass
    return out


def _signature(files):
    sig = []
    for f in files:
        try:
            st = os.stat(f)
            sig.append((f, st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    return tuple(sig)


def _system_names():
    names = {}
    for f in ES_SYSTEMS:
        try:
            for s in ET.parse(f).getroot().iter("system"):
                n, full = s.findtext("name"), s.findtext("fullname")
                if n and full:
                    names[n.strip()] = full.strip()
        except (OSError, ET.ParseError):
            pass
    return names


def _abs(system, rel):
    """gamelist paths are './x', relative, or absolute."""
    rel = (rel or "").strip()
    if not rel:
        return ""
    if rel.startswith("/"):
        return os.path.normpath(rel)
    return os.path.normpath(os.path.join(ROMS, system, rel[2:] if rel.startswith("./") else rel))


def _gid(path):
    return hashlib.sha1(path.encode("utf-8", "surrogateescape")).hexdigest()[:12]


def _genre(text):
    """'Fighting / Versus, Fighting' -> 'Fighting' (the main genre)."""
    return re.split(r"[,/]", text or "")[0].strip()


def _art(system, path, t):
    """Candidate pictures, best first: the box cover suits the cards better than
    the scraper's 'mix' image (and is smaller). media/box/<name> sits next to
    media/image/<name>; gamelists only point at the image."""
    image = _abs(system, t("image"))
    stem = os.path.splitext(os.path.basename(path))[0]
    box = os.path.join(ROMS, system, "media", "box")
    out = [_abs(system, t("thumbnail"))]
    if image:
        out.append(os.path.join(os.path.dirname(os.path.dirname(image)), "box", os.path.basename(image)))
    out += [os.path.join(box, stem + e) for e in (".png", ".jpg")]
    return out + [image, _abs(system, t("marquee"))]


def _build(files):
    names = _system_names()
    games, by_id, seen = [], {}, set()
    for gl in files:
        if not gl.endswith("gamelist.xml"):
            continue
        system = os.path.basename(os.path.dirname(gl))
        try:
            root = ET.parse(gl).getroot()
        except (OSError, ET.ParseError):
            continue
        for g in root.iter("game"):
            t = lambda tag: (g.findtext(tag) or "").strip()
            if t("hidden") == "true":
                continue
            path = _abs(system, t("path"))
            if not path or path in seen:
                continue
            seen.add(path)
            img = ""
            for p in _art(system, path, t):
                if p.lower().endswith(IMG_EXT) and os.path.isfile(p):
                    img = p
                    break
            gid = _gid(path)
            try:
                rating = round(float(t("rating") or 0) * 5, 1)   # ES stores 0..1
            except ValueError:
                rating = 0
            game = {"id": gid, "name": t("name") or os.path.splitext(os.path.basename(path))[0],
                    "sys": system, "year": t("releasedate")[:4],
                    "pl": max_players(t("players")), "genre": _genre(t("genre")),
                    "rating": rating, "fav": t("favorite") == "true",
                    "played": t("lastplayed")[:8], "count": int(t("playcount") or 0)
                    if t("playcount").isdigit() else 0, "img": bool(img)}
            games.append(game)
            by_id[gid] = {"path": path, "img": img, "desc": t("desc"),
                          "dev": t("developer"), "pub": t("publisher"), "players": t("players")}
    # custom collections: ordered lists of rom paths
    cols = []
    for f in files:
        b = os.path.basename(f)
        if not (b.startswith("custom-") and b.endswith(".cfg")):
            continue
        ids = []
        try:
            for line in open(f, encoding="utf-8", errors="replace"):
                gid = _gid(os.path.normpath(line.strip())) if line.strip() else None
                if gid in by_id:
                    ids.append(gid)
        except OSError:
            continue
        cols.append({"name": b[len("custom-"):-len(".cfg")], "ids": ids})
    games.sort(key=lambda x: x["name"].lower())
    systems = {g["sys"] for g in games}
    data = {"games": games, "collections": cols,
            "systems": {s: names.get(s, s) for s in sorted(systems)}}
    return games, by_id, json.dumps(data, separators=(",", ":")).encode()


def catalogue():
    """(json bytes, by_id) -- rebuilt only when a source file changed."""
    files = _files()
    sig = _signature(files)
    with _lock:
        if sig != _cache["sig"]:
            _cache["games"], _cache["by_id"], _cache["json"] = _build(files)
            _cache["sig"] = sig
        return _cache["json"], _cache["by_id"]


def game(gid):
    return catalogue()[1].get(gid)


def image(gid):
    """Path of a game's box art, only if it really is an image file under /userdata."""
    g = game(gid)
    if not g or not g["img"]:
        return None
    p = os.path.realpath(g["img"])
    roots = ("/userdata/", os.path.realpath(ROMS) + "/")   # roms may live on another disk
    if not p.startswith(roots) or not p.lower().endswith(IMG_EXT) or not os.path.isfile(p):
        return None
    return p


def thumb(gid):
    """A small WebP of the box art (made once, kept in THUMBS), else the original.
    The originals are 200-700 KB each (~11 KB as a 300px WebP): too heavy for a
    phone scrolling 60 covers. Not JPEG: Batocera 41's Pillow JPEG encoder is
    broken ("Wrong JPEG library version")."""
    src = image(gid)
    if not src:
        return None
    dst = os.path.join(THUMBS, gid + ".webp")
    try:
        if os.path.getmtime(dst) >= os.path.getmtime(src):
            return dst
    except OSError:
        pass
    try:
        from PIL import Image
        os.makedirs(THUMBS, exist_ok=True)
        with Image.open(src) as im:
            im.thumbnail((THUMB_W, THUMB_W * 2))
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGBA")
            tmp = f"{dst}.{threading.get_ident()}.tmp"
            im.save(tmp, "WEBP", quality=80)
        os.replace(tmp, dst)
        return dst
    except Exception:                             # no Pillow, odd file: send the original
        return src


PAGE = r"""<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>MK Games</title><style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Arial;background:#111;color:#eee;padding:14px 14px 40px}
.wrap{max-width:900px;margin:0 auto}
.tabs{display:flex;gap:8px;margin:0 0 12px}.tabs a{flex:1;text-align:center;padding:10px;border-radius:12px;background:#222;color:#aaa;
text-decoration:none;font-weight:700;letter-spacing:1px}.tabs a.on{background:#c0392b;color:#fff}
button{border:0;border-radius:12px;color:#fff;font-weight:700;cursor:pointer;-webkit-tap-highlight-color:transparent}
.now{background:#1d1d1d;border-radius:12px;padding:8px 12px;display:flex;align-items:center;gap:10px;color:#aaa;font-size:.9rem;margin-bottom:10px}
.now span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.now b{color:#eee}
.now button{background:#7a1f1f;padding:7px 12px;font-size:.85rem}
input,select{font:inherit;color:#eee;background:#222;border:1px solid #333;border-radius:10px;padding:9px 10px;width:100%}
.chips{display:flex;gap:8px;overflow-x:auto;padding:10px 0 4px;scrollbar-width:none}.chips::-webkit-scrollbar{display:none}
.chips button{flex:none;background:#262626;color:#bbb;padding:8px 13px;font-size:.9rem;font-weight:600;white-space:nowrap}
.chips button.on{background:#c0392b;color:#fff}
.sel{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
.cnt{color:#888;font-size:.85rem;margin:12px 2px 8px;display:flex;justify-content:space-between}
.cnt a{color:#ff6b5b;cursor:pointer}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:10px}
.card{background:#1b1b1b;border-radius:10px;overflow:hidden;cursor:pointer}.card:active{transform:scale(.97)}
.art{aspect-ratio:3/4;background:#222;display:flex;align-items:center;justify-content:center;color:#555;font-size:.75rem;text-align:center;padding:4px}
.art img{width:100%;height:100%;object-fit:contain}
.card .n{font-size:.8rem;font-weight:600;padding:6px 7px 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.5em}
.card .m{font-size:.7rem;color:#888;padding:2px 7px 7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.more{display:block;margin:16px auto;background:#333;padding:12px 26px}
.msg{color:#888;text-align:center;padding:24px}
.sheet{position:fixed;inset:0;background:rgba(0,0,0,.7);display:none;align-items:flex-end;justify-content:center;z-index:5}
.sheet.open{display:flex}.box{background:#1b1b1b;width:100%;max-width:520px;max-height:92vh;overflow-y:auto;border-radius:18px 18px 0 0;padding:16px}
.box .top{display:flex;gap:14px}.box .top .art{width:120px;flex:none;border-radius:8px}
.box h3{margin:0 0 6px;font-size:1.15rem}.box .info{color:#aaa;font-size:.85rem;line-height:1.5}
.box .d{color:#bbb;font-size:.88rem;line-height:1.45;margin:12px 0;white-space:pre-line;max-height:9.5em;overflow:hidden}
.box .d.full{max-height:none}.go{width:100%;background:#c0392b;font-size:1.15rem;padding:15px;margin-top:6px;box-shadow:0 3px 0 rgba(0,0,0,.45)}
.go:disabled{opacity:.5}.close{width:100%;background:#333;padding:11px;margin-top:10px}
.toast{position:fixed;left:0;right:0;bottom:18px;text-align:center;opacity:0;transition:.3s;pointer-events:none;z-index:9}
.toast b{background:#333;padding:9px 16px;border-radius:18px;display:inline-block;max-width:90%}
</style></head><body><div class=wrap>
<div class=tabs><a href="/">&#127925; Music</a><a class=on href="/games">&#128377;&#65039; Games</a></div>
<div class=now><span id=now>&hellip;</span><button id=exg onclick="exitGame()" style="display:none">&#10006; Exit game</button></div>
<input id=q type=search placeholder="Search games…" autocomplete=off>
<div class=chips id=chips></div>
<div class=sel>
 <select id=sys><option value="">All systems</option></select>
 <select id=genre><option value="">All genres</option></select>
 <select id=dec><option value="">Any year</option></select>
 <select id=sort></select>
</div>
<div class=cnt><span id=cnt>Loading the games…</span><a id=reset onclick="resetF()" style="display:none">Clear filters</a></div>
<div class=grid id=grid></div><button class=more id=more onclick="draw(true)" style="display:none">Show more</button>
<div class=msg id=msg></div>
</div>
<div class=sheet id=sheet onclick="if(event.target==this)closeG()"><div class=box>
 <div class=top><div class=art id=gart></div><div><h3 id=gname></h3><div class=info id=ginfo></div></div></div>
 <div class=d id=gdesc onclick="this.classList.toggle('full')"></div>
 <button class=go id=go onclick="play(false)">&#9654; PLAY ON THE ARCADE</button>
 <button class=close onclick="closeG()">Close</button>
</div></div>
<div class=toast id=toast><b id=tmsg></b></div>
<script>
var $=function(i){return document.getElementById(i)};
var D={games:[],collections:[],systems:{}}, BY={}, F={list:"all",q:"",sys:"",genre:"",dec:"",sort:""}, shown=0, res=[], cur=null, st={};
var PAGE=60;
var LISTS=[["all","All"],["fav","★ Favourites"],["multi","👥 2+ players"],["recent","🕘 Recently played"]];
try{var saved=JSON.parse(localStorage.getItem("mkgames")||"null");if(saved)F=Object.assign(F,saved)}catch(e){}
function save(){try{localStorage.setItem("mkgames",JSON.stringify(F))}catch(e){}}
function toast(m){$('tmsg').textContent=m;$('toast').style.opacity=1;clearTimeout(toast.t);toast.t=setTimeout(function(){$('toast').style.opacity=0},2200)}
function opt(sel,v,t){var o=document.createElement('option');o.value=v;o.textContent=t;sel.appendChild(o)}
function sysName(s){return D.systems[s]||s}
function col(name){for(var i=0;i<D.collections.length;i++)if(D.collections[i].name==name)return D.collections[i];return null}
function setup(){
 var lists=LISTS.slice(0,1).concat(D.collections.map(function(c){return["c:"+c.name,c.name]}),LISTS.slice(1))
  .filter(function(l){return l[0]!="fav"||D.games.some(function(g){return g.fav})});
 lists.forEach(function(l){var b=document.createElement('button');b.textContent=l[1];b.dataset.v=l[0];
  b.onclick=function(){F.list=l[0];F.sort="";update()};$('chips').appendChild(b)});
 var cnt={};D.games.forEach(function(g){cnt[g.sys]=(cnt[g.sys]||0)+1});
 Object.keys(D.systems).sort(function(a,b){return sysName(a).localeCompare(sysName(b))})
  .forEach(function(s){opt($('sys'),s,sysName(s)+" ("+cnt[s]+")")});
 var gc={};D.games.forEach(function(g){if(g.genre)gc[g.genre]=(gc[g.genre]||0)+1});
 Object.keys(gc).filter(function(g){return gc[g]>=3}).sort().forEach(function(g){opt($('genre'),g,g+" ("+gc[g]+")")});
 var ds={};D.games.forEach(function(g){if(/^\d{4}$/.test(g.year))ds[g.year.slice(0,3)+"0"]=1});
 Object.keys(ds).sort().forEach(function(d){opt($('dec'),d,d+"s")});
 [["sys","sys"],["genre","genre"],["dec","dec"],["sort","sort"]].forEach(function(p){$(p[0]).onchange=function(){F[p[1]]=this.value;update()}});
 var t;$('q').oninput=function(){var v=this.value;clearTimeout(t);t=setTimeout(function(){F.q=v;update()},200)};
}
function sorts(){var o=[["name","Name A–Z"],["year","Oldest first"],["year-","Newest first"],["rating","Best rated"],["count","Most played"],["played","Recently played"]];
 if(F.list.indexOf("c:")==0)o.unshift(["menu","Menu order"]);return o}
function norm(s){return(s||"").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g,"")}
function update(){
 if(![].some.call($('chips').children,function(b){return b.dataset.v==F.list}))F.list="all";
 var so=sorts(),sel=$('sort');sel.innerHTML="";so.forEach(function(s){opt(sel,s[0],s[1])});
 if(!so.some(function(s){return s[0]==F.sort}))F.sort=F.list=="recent"?"played":so[0][0];
 sel.value=F.sort;$('sys').value=F.sys;$('genre').value=F.genre;$('dec').value=F.dec;$('q').value=F.q;
 if($('sys').value!=F.sys)F.sys="";if($('genre').value!=F.genre)F.genre="";if($('dec').value!=F.dec)F.dec="";
 [].forEach.call($('chips').children,function(b){b.className=b.dataset.v==F.list?"on":""});
 var base=D.games,c=F.list.indexOf("c:")==0?col(F.list.slice(2)):null;
 if(c)base=c.ids.map(function(id){return BY[id]}).filter(Boolean);
 var words=norm(F.q).split(/\s+/).filter(Boolean);
 res=base.filter(function(g){
  if(F.list=="fav"&&!g.fav)return false;if(F.list=="multi"&&g.pl<2)return false;if(F.list=="recent"&&!g.played)return false;
  if(F.sys&&g.sys!=F.sys)return false;if(F.genre&&g.genre!=F.genre)return false;
  if(F.dec&&(g.year||"").slice(0,3)+"0"!=F.dec)return false;
  if(words.length){var h=norm(g.name+" "+sysName(g.sys)+" "+g.sys+" "+g.genre+" "+g.year);
   for(var i=0;i<words.length;i++)if(h.indexOf(words[i])<0)return false}
  return true});
 var by=function(f,dir){return function(a,b){var x=f(a),y=f(b);return x<y?-dir:x>y?dir:a.name.localeCompare(b.name)}};
 var s=F.sort;
 if(s=="name")res.sort(function(a,b){return a.name.localeCompare(b.name)});
 else if(s=="year"||s=="year-"){var d=s=="year"?1:-1;res.sort(function(a,b){if(!a.year!=!b.year)return a.year?-1:1;return by(function(g){return g.year},d)(a,b)})}
 else if(s=="rating")res.sort(by(function(g){return g.rating},-1));
 else if(s=="count")res.sort(by(function(g){return g.count},-1));
 else if(s=="played")res.sort(by(function(g){return g.played},-1));
 $('reset').style.display=(F.list!="all"||F.q||F.sys||F.genre||F.dec)?"":"none";
 $('cnt').textContent=res.length+(res.length==1?" game":" games");
 $('msg').textContent=res.length?"":"No game matches these filters";
 save();draw(false);
}
function resetF(){F={list:"all",q:"",sys:"",genre:"",dec:"",sort:""};update()}
function meta(g){return[g.sys.toUpperCase(),g.year,g.pl>1?"👥"+g.pl:""].filter(Boolean).join(" · ")}
function art(el,g){el.innerHTML="";if(g.img){var i=document.createElement('img');i.loading="lazy";i.alt="";i.src="/api/img?id="+g.id;
 i.onerror=function(){el.textContent=g.name};el.appendChild(i)}else el.textContent=g.name}
function draw(more){var gr=$('grid');if(!more){gr.innerHTML="";shown=0}
 res.slice(shown,shown+PAGE).forEach(function(g){var c=document.createElement('div');c.className="card";
  c.innerHTML='<div class=art></div><div class=n></div><div class=m></div>';art(c.children[0],g);
  c.children[1].textContent=(g.fav?"★ ":"")+g.name;c.children[2].textContent=meta(g);c.onclick=function(){openG(g)};gr.appendChild(c)});
 shown=Math.min(res.length,shown+PAGE);$('more').style.display=shown<res.length?"":"none";
 $('more').textContent="Show more ("+(res.length-shown)+" left)"}
function openG(g){cur=g;art($('gart'),g);$('gname').textContent=g.name;
 var info=[sysName(g.sys),g.year,g.genre,g.pl?(g.pl>1?"1–"+g.pl+" players":"1 player"):"",
  g.rating?"★".repeat(Math.round(g.rating))+" "+g.rating+"/5":"",g.count?"played "+g.count+"×":""].filter(Boolean);
 $('ginfo').innerHTML="";info.forEach(function(t){var d=document.createElement('div');d.textContent=t;$('ginfo').appendChild(d)});
 $('gdesc').textContent="";$('gdesc').className="d";$('go').disabled=false;$('sheet').className="sheet open";
 fetch("/api/game?id="+g.id).then(function(r){return r.json()}).then(function(d){if(cur!==g||!d.ok)return;
  $('gdesc').textContent=d.desc||"";if(d.dev||d.pub){var x=document.createElement('div');x.textContent=[d.dev,d.pub].filter(Boolean).filter(function(v,i,a){return a.indexOf(v)==i}).join(" / ");$('ginfo').appendChild(x)}}).catch(function(){})}
function closeG(){$('sheet').className="sheet";cur=null}
function play(replace){var g=cur;if(!g)return;$('go').disabled=true;toast("Starting "+g.name+"…");
 fetch("/api/launch?id="+g.id+(replace?"&replace=1":""),{method:"POST"}).then(function(r){return r.json()}).then(function(d){
  $('go').disabled=false;
  if(d.busy){if(confirm(d.busy+" is running on the arcade.\nClose it and start "+g.name+"?")){play(true)}else toast("Nothing changed");return}
  toast(d.ok?"▶ "+g.name+" is starting on the arcade":d.msg);if(d.ok){closeG();setTimeout(poll,4000)}})
 .catch(function(){$('go').disabled=false;toast("No answer from the arcade")})}
function exitGame(){if(!confirm("Close "+st.game+"?"))return;
 fetch("/api/system?c=exitgame",{method:"POST"}).then(function(r){return r.json()}).then(function(d){toast(d.msg);setTimeout(poll,2500)})
 .catch(function(){toast("No answer from the arcade")})}
function poll(){fetch("/api/state").then(function(r){return r.json()}).then(function(s){st=s;
 $('now').innerHTML="Now: <b></b>";$('now').children[0].textContent=s.game?"playing "+s.game:s.kodi?"music (Kodi)":s.starting?"starting Kodi…":"arcade menu";
 $('exg').style.display=s.game?"":"none"}).catch(function(){$('now').textContent="The arcade is not answering"})}
fetch("/api/games").then(function(r){return r.json()}).then(function(d){D=d;d.games.forEach(function(g){BY[g.id]=g});setup();update()})
 .catch(function(){$('cnt').textContent="Could not load the games"});
poll();setInterval(poll,5000);
</script></body></html>"""

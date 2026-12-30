#!/usr/bin/env python3
# MK Jukebox: LAN web remote for the arcade's Kodi music.
#   - one-tap playlists (starts Kodi if needed, via play.sh)
#   - now playing, previous / play-pause / next
#   - the current song list: tap a song to play it
#   - system: back to the arcade menu, exit game, restart, shut down
#   - /games: browse every game (lists, system, genre, decade, search), tap to play
#
# Runs on the cabinet (port 8081) as the Batocera service "playweb".
# Open http://<cabinet-ip>:8081/ on a phone or computer on the same network.
import json, os, subprocess, base64, time, gzip, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import gamelib                              # web/gamelib.py, next to this file

PORT = 8081
PLAY = "/userdata/system/scripts/play.sh"
PLAYLISTS = [("80s", "#e0457b"), ("90s", "#2d8cf0"), ("2000s", "#19be6b"),
             ("Disney", "#9b59b6"), ("Kids", "#f0a020")]
KODI_URL = "http://localhost:8080/jsonrpc"
ES_API = "http://127.0.0.1:1234"           # EmulationStation's HTTP API
POWER = {"reboot": ["reboot"], "shutdown": ["shutdown", "-h", "now"]}


def _kodi_auth():
    """Kodi web credentials, read from Kodi's own settings (no password in this file)."""
    import re
    try:
        g = open("/userdata/system/.kodi/userdata/guisettings.xml", encoding="utf-8").read()
    except OSError:
        g = ""
    def s(i, d=""):
        m = re.search(r'id="%s"[^>]*>([^<]*)<' % re.escape(i), g)
        return m.group(1) if m else d
    return base64.b64encode(f"{s('services.webserverusername', 'kodi')}:{s('services.webserverpassword')}".encode()).decode()
KODI_AUTH = _kodi_auth()


class KodiDown(Exception):
    pass


def rpc(method, params=None):
    """Call Kodi JSON-RPC; raise KodiDown if Kodi isn't running."""
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params:
        body["params"] = params
    req = urllib.request.Request(KODI_URL, data=json.dumps(body).encode(),
          headers={"Content-Type": "application/json", "Authorization": "Basic " + KODI_AUTH})
    try:
        return json.load(urllib.request.urlopen(req, timeout=6))
    except OSError as e:
        raise KodiDown(str(e))


def audio_player():
    for p in rpc("Player.GetActivePlayers").get("result") or []:
        if p.get("type") == "audio":
            return p["playerid"]
    return None


def secs(t):
    t = t or {}
    return t.get("hours", 0) * 3600 + t.get("minutes", 0) * 60 + t.get("seconds", 0)


def song(item):
    """Display title/artist for a queue item or the playing item."""
    title = item.get("title") or item.get("label") or ""
    if not item.get("title") and "." in title[-5:]:
        title = title.rsplit(".", 1)[0]          # file name without .mp3
    artist = ", ".join(a for a in (item.get("artist") or []) if a)
    return title, artist


def kodi_starting():
    """Kodi's process (or launcher) exists but JSON-RPC isn't answering yet."""
    return subprocess.run(["sh", "-c", "pgrep -x kodi.bin || pgrep -f [b]atocera-kodilauncher"],
                          stdout=subprocess.DEVNULL).returncode == 0


def queue():
    items = rpc("Playlist.GetItems", {"playlistid": 0,
                "properties": ["title", "artist"]}).get("result", {}).get("items") or []
    out = []
    for i, it in enumerate(items):
        t, a = song(it)
        out.append({"i": i, "title": t, "artist": a})
    return out


def es(path, post=False, data=None):
    """Call EmulationStation's API; None if ES isn't answering."""
    body = data.encode("utf-8", "surrogateescape") if data is not None else b"" if post else None
    req = urllib.request.Request(ES_API + path, data=body)
    try:
        return urllib.request.urlopen(req, timeout=4).read().decode()
    except OSError:
        return None


def running_game():
    """Name of the game ES is running, or None (music shortcuts don't count)."""
    r = es("/runningGame")
    if not r or "NO GAME RUNNING" in r:
        return None
    try:
        g = json.loads(r)
    except ValueError:
        return "a game"
    path = g.get("path", "")
    if "/kodi-shortcuts/" in path:
        return None
    return g.get("name") or os.path.splitext(os.path.basename(path))[0] or "a game"


def quit_kodi():
    try:
        pid = audio_player()
        if pid is not None:
            rpc("Player.Stop", {"playerid": pid})
        rpc("Application.Quit")
        return True
    except KodiDown:
        return False


def system(c):
    """menu: leave music or game; exitgame: leave the game; reboot / shutdown."""
    if c in ("menu", "exitgame"):
        if c == "menu" and quit_kodi():
            return True, "Back to the arcade menu"
        if running_game():
            return es("/emukill") is not None, "Game closed"   # GET only: ES 404s a POST
        return True, "Already at the arcade menu" if c == "menu" else "No game is running"
    # reboot / shutdown: close Kodi first so it saves its settings
    if quit_kodi():
        for _ in range(16):
            if not kodi_starting():
                break
            time.sleep(0.5)
    subprocess.Popen(POWER[c], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True, "Restarting…" if c == "reboot" else "Shutting down…"


_launching = threading.Lock()


def wait_menu(seconds):
    """Wait until ES runs nothing at all (a music shortcut counts as running)."""
    for _ in range(seconds * 2):
        r = es("/runningGame")
        if r and "NO GAME RUNNING" in r:
            return True
        time.sleep(0.5)
    return False


def launch(gid, replace=False):
    """Start a game through ES, like picking it in the menu.

    Something already running (a game, or the music) -> ask first: returns
    {"busy": ...} unless replace is set, then closes it and starts the game."""
    g = gamelib.game(gid)
    if not g:
        return {"ok": False, "msg": "Unknown game"}
    if not _launching.acquire(blocking=False):
        return {"ok": False, "msg": "Already starting a game, wait a moment"}
    try:
        cur = running_game()
        music = not cur and (kodi_starting() or es_busy_with_music())
        if (cur or music) and not replace:
            return {"ok": False, "busy": cur or "the music"}
        if cur:
            es("/emukill")   # GET only: ES answers 404 to POST
        else:
            quit_kodi()
        if (cur or music) and not wait_menu(20):
            return {"ok": False, "msg": "The arcade did not get back to the menu, try again"}
        if es("/launch", data=g["path"]) is None:
            return {"ok": False, "msg": "EmulationStation is not answering"}
        return {"ok": True, "msg": "Starting…"}
    finally:
        _launching.release()


def es_busy_with_music():
    r = es("/runningGame")
    return bool(r) and "/kodi-shortcuts/" in r


def state():
    try:
        pid = audio_player()
    except KodiDown:
        return {"kodi": False, "starting": kodi_starting(), "game": running_game()}
    st = {"kodi": True, "playing": pid is not None, "game": None}
    q = rpc("Playlist.GetItems", {"playlistid": 0, "limits": {"start": 0, "end": 1}}).get("result", {})
    st["count"] = (q.get("limits") or {}).get("total", 0)
    first = (q.get("items") or [{}])[0].get("label", "")
    st["sig"] = f"{st['count']}:{first}"          # changes when a new playlist is loaded
    if pid is not None:
        p = rpc("Player.GetProperties", {"playerid": pid,
                "properties": ["position", "speed", "time", "totaltime"]}).get("result", {})
        it = rpc("Player.GetItem", {"playerid": pid,
                 "properties": ["title", "artist"]}).get("result", {}).get("item", {})
        t, a = song(it)
        st.update(pos=p.get("position", -1), paused=p.get("speed", 1) == 0,
                  time=secs(p.get("time")), total=secs(p.get("totaltime")), title=t, artist=a)
    return st


def command(c):
    pid = audio_player()
    if pid is None:
        return False
    if c == "pause":
        rpc("Player.PlayPause", {"playerid": pid})
    elif c in ("next", "prev"):
        rpc("Player.GoTo", {"playerid": pid, "to": "next" if c == "next" else "previous"})
    return True


def goto(i):
    pid = audio_player()
    if pid is not None:
        rpc("Player.GoTo", {"playerid": pid, "to": i})
    else:  # queue loaded but stopped: start it at that song
        rpc("Player.Open", {"item": {"playlistid": 0, "position": i}})
    return True


PAGE = r"""<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>MK Jukebox</title><style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Arial;background:#111;color:#eee;padding:14px 14px 40px}
.wrap{max-width:460px;margin:0 auto}h1{font-size:1.3rem;letter-spacing:2px;margin:4px 0 12px;text-align:center}
button{border:0;border-radius:14px;color:#fff;font-weight:700;cursor:pointer;-webkit-tap-highlight-color:transparent;
box-shadow:0 3px 0 rgba(0,0,0,.45)}button:active{transform:translateY(2px);box-shadow:0 1px 0 rgba(0,0,0,.45)}
.pl{display:flex;flex-wrap:wrap;gap:10px}.pl button{flex:1 1 28%;font-size:1.15rem;padding:16px 4px}
.row{display:flex;gap:10px;margin-top:10px}.row button{flex:1;background:#333;padding:11px;font-size:.95rem}
.np{background:#1d1d1d;border-radius:14px;padding:12px;margin-top:14px}
.np .t{font-size:1.1rem;font-weight:700;min-height:1.3em}.np .a{color:#aaa;font-size:.9rem;min-height:1.1em}
.bar{height:5px;background:#333;border-radius:3px;margin:10px 0 4px}.bar div{height:100%;width:0;background:#e74c3c;border-radius:3px}
.tm{display:flex;justify-content:space-between;color:#888;font-size:.75rem}
.tr{display:flex;gap:10px;margin-top:10px}.tr button{flex:1;background:#2b2b2b;font-size:1.6rem;padding:12px}
.tr .pp{flex:1.3;background:#c0392b}
h2{font-size:.85rem;color:#999;letter-spacing:1px;margin:16px 4px 6px;display:flex;justify-content:space-between}
ol{list-style:none;margin:0;padding:0}li{display:flex;gap:10px;align-items:center;padding:9px 10px;border-bottom:1px solid #222;cursor:pointer}
li:active{background:#222}li .n{color:#666;width:2.2em;text-align:right;font-size:.8rem}li .s{flex:1;min-width:0}
li .s b{display:block;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
li .s span{color:#888;font-size:.8rem}li.on{background:#2a1515}li.on b{color:#ff6b5b}
.msg{color:#888;text-align:center;padding:14px}.toast{position:fixed;left:0;right:0;bottom:18px;text-align:center;opacity:0;transition:.3s;pointer-events:none}
.toast b{background:#333;padding:9px 16px;border-radius:18px}
.sys{background:#1d1d1d;border-radius:14px;padding:12px;margin-top:16px}.sys .now{color:#aaa;font-size:.9rem;margin-bottom:10px;text-align:center}
.sys .now b{color:#eee}.sys .g{display:grid;grid-template-columns:1fr 1fr;gap:10px}.sys button{background:#333;padding:12px 6px;font-size:.95rem}
.sys button:disabled{opacity:.35}.sys .off{background:#7a1f1f}
.tabs{display:flex;gap:8px;margin:0 0 14px}.tabs a{flex:1;text-align:center;padding:10px;border-radius:12px;background:#222;color:#aaa;
text-decoration:none;font-weight:700;letter-spacing:1px}.tabs a.on{background:#c0392b;color:#fff}</style></head><body><div class=wrap>
<div class=tabs><a class=on href="/">&#127925; Music</a><a href="/games">&#128377;&#65039; Games</a></div>
<div class=pl id=pl></div>
<div class=row><button id=modebtn>&#128256; Shuffle</button><button onclick="stopKodi()">&#9209;&#65039; Stop music</button></div>
<div class=np>
 <div class=t id=title>&hellip;</div><div class=a id=artist></div>
 <div class=bar><div id=prog></div></div><div class=tm><span id=cur></span><span id=tot></span></div>
 <div class=tr><button onclick="cmd('prev')">&#9198;</button><button class=pp id=ppb onclick="cmd('pause')">&#9199;</button><button onclick="cmd('next')">&#9197;</button></div>
</div>
<h2><span>SONG LIST</span><span id=cnt></span></h2>
<ol id=list></ol><div class=msg id=msg></div>
<h2><span>SYSTEM</span></h2>
<div class=sys><div class=now id=now>&hellip;</div><div class=g>
 <button onclick="sys('menu')">&#9167;&#65039; Arcade menu</button>
 <button id=exg onclick="sys('exitgame')" disabled>&#10006;&#65039; Exit game</button>
 <button onclick="sys('reboot','Restart the arcade?')">&#128260; Restart</button>
 <button class=off onclick="sys('shutdown','Shut down the arcade?')">&#128268; Shut down</button>
</div></div>
</div><div class=toast id=toast><b id=tmsg></b></div>
<script>
var PL=__PLAYLISTS__, mode="shuffle", sig="", st={}, lastPoll=0;
var $=function(i){return document.getElementById(i)};
PL.forEach(function(p){var b=document.createElement('button');b.textContent=p[0];b.style.background=p[1];
 b.onclick=function(){play(p[0])};$('pl').appendChild(b)});
$('modebtn').onclick=function(){mode=mode=="shuffle"?"play":"shuffle";this.innerHTML=mode=="shuffle"?"&#128256; Shuffle":"&#9654;&#65039; In order"};
function toast(m){$('tmsg').textContent=m;$('toast').style.opacity=1;clearTimeout(toast.t);toast.t=setTimeout(function(){$('toast').style.opacity=0},1800)}
function api(u){return fetch(u).then(function(r){return r.json()})}
var busy=false;
function play(n){if(busy){toast("Please wait…");return}busy=true;toast("Starting "+n+"…");
 api("/api/play?name="+n+"&mode="+mode).then(function(d){toast(d.ok?n+" ✓":d.msg);setTimeout(poll,1500)})
 .catch(function(){toast("No answer from the arcade")}).then(function(){busy=false})}
function sys(c,ask){if(ask&&!confirm(ask))return;
 fetch("/api/system?c="+c,{method:"POST"}).then(function(r){return r.json()})
 .then(function(d){toast(d.msg);setTimeout(poll,2500)}).catch(function(){toast("No answer from the arcade")})}
function stopKodi(){toast("Stopping…");api("/api/stop").then(function(){toast("Stopped ✓");setTimeout(poll,1500)})}
function cmd(c){api("/api/cmd?c="+c).then(function(d){if(!d.ok)toast(st.kodi?"Nothing playing":"Music is not on yet");setTimeout(poll,400)})}
function go(i){api("/api/goto?i="+i).then(function(d){if(!d.ok)toast(d.msg||"Could not play that song");setTimeout(poll,600)})}
function fmt(s){s=Math.max(0,Math.floor(s||0));return Math.floor(s/60)+":"+("0"+s%60).slice(-2)}
function render(){
 $('now').innerHTML=st.game?"Now: <b>playing "+st.game.replace(/[<>&]/g,"")+"</b>":st.kodi?"Now: <b>music (Kodi)</b>":st.starting?"Now: <b>starting Kodi…</b>":"Now: <b>arcade menu</b>";
 $('exg').disabled=!st.game;
 if(!st.kodi){$('title').textContent=st.starting||busy?"Starting the music…":"Music is off";
  $('artist').textContent=st.starting||busy?"Kodi is starting, wait a few seconds":"Tap a playlist above to start";
  $('prog').style.width=0;$('cur').textContent=$('tot').textContent="";$('list').innerHTML="";$('cnt').textContent="";sig="";return}
 $('title').textContent=st.playing?st.title:"Stopped";$('artist').textContent=st.playing?st.artist:"Tap a song or a playlist";
 $('ppb').innerHTML=st.playing&&!st.paused?"&#9208;&#65039;":"&#9654;&#65039;";$('cnt').textContent=st.count?st.count+" songs":"";
 var items=$('list').children;for(var k=0;k<items.length;k++)items[k].className=(k==st.pos?"on":"");
 $('msg').textContent=st.count?"":"No songs queued";
}
function tick(){ if(st.playing&&!st.paused&&st.total){var t=st.time+(Date.now()-lastPoll)/1000;
  $('prog').style.width=Math.min(100,100*t/st.total)+"%";$('cur').textContent=fmt(t);$('tot').textContent=fmt(st.total)}
 else if(st.playing){$('prog').style.width=(st.total?100*st.time/st.total:0)+"%";$('cur').textContent=fmt(st.time);$('tot').textContent=fmt(st.total)}}
function loadQueue(scroll){api("/api/queue").then(function(q){var ol=$('list');ol.innerHTML="";
 q.forEach(function(s){var li=document.createElement('li');li.innerHTML='<span class=n></span><span class=s><b></b><span></span></span>';
  li.children[0].textContent=s.i+1;li.children[1].children[0].textContent=s.title;li.children[1].children[1].textContent=s.artist;
  li.onclick=function(){toast("▶ "+s.title);go(s.i)};ol.appendChild(li)});render();
 if(scroll&&st.pos>=0&&ol.children[st.pos])ol.children[st.pos].scrollIntoView({block:"center"})})}
function poll(){api("/api/state").then(function(s){st=s;lastPoll=Date.now();
 if(s.kodi&&s.sig!==sig){sig=s.sig;loadQueue(true)}else render()}).catch(function(){st={kodi:false};render()})}
poll();setInterval(poll,3000);setInterval(tick,500);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json", cache=False, extra=None):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "max-age=86400" if cache else "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj))

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        arg = lambda k, d="": q.get(k, [d])[0]
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, PAGE.replace("__PLAYLISTS__", json.dumps(PLAYLISTS)),
                                  "text/html; charset=utf-8")
            if u.path == "/games":
                return self._send(200, gamelib.PAGE, "text/html; charset=utf-8")
            if u.path == "/api/games":
                body, _ = gamelib.catalogue()
                if "gzip" in (self.headers.get("Accept-Encoding") or ""):
                    return self._send(200, gzip.compress(body, 5), extra={"Content-Encoding": "gzip"})
                return self._send(200, body)
            if u.path == "/api/game":
                g = gamelib.game(arg("id"))
                if not g:
                    return self._json({"ok": False, "msg": "unknown game"}, 404)
                return self._json({"ok": True, **{k: g[k] for k in ("desc", "dev", "pub", "players")}})
            if u.path == "/api/img":
                p = gamelib.thumb(arg("id"))
                if not p:
                    return self._json({"ok": False, "msg": "no image"}, 404)
                ext = os.path.splitext(p)[1].lower()
                ctype = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                         ".gif": "image/gif"}.get(ext, "image/png")
                with open(p, "rb") as f:
                    return self._send(200, f.read(), ctype, cache=True)
            if u.path == "/api/play":
                name, mode = arg("name", "90s"), arg("mode", "shuffle")
                if name not in [p[0] for p in PLAYLISTS] or mode not in ("shuffle", "play"):
                    return self._json({"ok": False, "msg": "bad params"}, 400)
                r = subprocess.run([PLAY, name, mode], capture_output=True, text=True)
                return self._json({"ok": r.returncode == 0, "msg": (r.stdout + r.stderr).strip()})
            if u.path == "/api/stop":
                quit_kodi()
                return self._json({"ok": True})
            if u.path == "/api/state":
                return self._json(state())
            if u.path == "/api/queue":
                return self._json(queue())
            if u.path == "/api/cmd":
                c = arg("c")
                if c not in ("pause", "next", "prev"):
                    return self._json({"ok": False, "msg": "bad command"}, 400)
                return self._json({"ok": command(c)})
            if u.path == "/api/goto":
                i = arg("i")
                if not i.isdigit():
                    return self._json({"ok": False, "msg": "bad index"}, 400)
                return self._json({"ok": goto(int(i))})
        except KodiDown:
            return self._json({"ok": False, "msg": "Kodi is not running"})
        self._json({"ok": False, "msg": "not found"}, 404)

    def do_POST(self):
        # system actions are POST-only so a link preview or prefetch can't trigger them
        u = urlparse(self.path); q = parse_qs(u.query); c = q.get("c", [""])[0]
        if u.path == "/api/launch":
            return self._json(launch(q.get("id", [""])[0], q.get("replace", [""])[0] == "1"))
        if u.path == "/api/system" and c in ("menu", "exitgame", "reboot", "shutdown"):
            ok, msg = system(c)
            return self._json({"ok": ok, "msg": msg})
        self._json({"ok": False, "msg": "not found"}, 404)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()

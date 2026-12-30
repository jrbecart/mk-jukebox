#!/usr/bin/env python3
"""Offline test for web/playweb.py (MK Jukebox) against a fake Kodi JSON-RPC server.

    python3 tools/test_jukebox.py      # needs nothing but Python; uses ports 18080/18081
    node --check /tmp/jukebox-page.js /tmp/games-page.js  # optional: syntax-check the pages' JavaScript
"""
import json, threading, time, urllib.request, urllib.error, importlib.util, sys, os, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---- fake Kodi JSON-RPC ----
Q = [{"label":"Bloodhound Gang - Fire Water Burn.mp3","title":"Fire Water Burn","artist":["Bloodhound Gang"]},
     {"label":"2 Unlimited - No Limit (1993).mp3","title":"","artist":[]},
     {"label":"Ace of Base - All That She Wants.mp3","title":"All That She Wants","artist":["Ace of Base"]}]
S = {"playing": True, "pos": 0, "speed": 1, "calls": []}
class K(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        m, p = b["method"], b.get("params", {}); S["calls"].append(m); r = "OK"
        if m == "Player.GetActivePlayers": r = [{"playerid":0,"type":"audio"}] if S["playing"] else []
        elif m == "Playlist.GetItems":
            lim = (p.get("limits") or {}).get("end", len(Q))
            r = {"items": [{k:v for k,v in it.items() if k=="label" or k in p.get("properties",[])} for it in Q[:lim]],
                 "limits": {"start":0,"end":lim,"total":len(Q)}}
        elif m == "Player.GetProperties": r = {"position":S["pos"],"speed":S["speed"],
                 "time":{"hours":0,"minutes":1,"seconds":5},"totaltime":{"hours":0,"minutes":3,"seconds":30}}
        elif m == "Player.GetItem": r = {"item": dict(Q[S["pos"]])}
        elif m == "Player.PlayPause": S["speed"] = 0 if S["speed"] else 1
        elif m == "Player.GoTo":
            to = p["to"]; S["pos"] = (S["pos"]+1)%3 if to=="next" else (S["pos"]-1)%3 if to=="previous" else to
        elif m == "Player.Open": S["playing"]=True; S["pos"]=p["item"]["position"]
        elif m == "Player.Stop": S["playing"]=False
        out = json.dumps({"id":1,"jsonrpc":"2.0","result":r}).encode()
        self.send_response(200); self.send_header("Content-Length",str(len(out))); self.end_headers(); self.wfile.write(out)

# ---- fake EmulationStation API ----
E = {"game": None, "calls": []}
class ES(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _reply(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        E["calls"].append(self.command + " " + self.path + (" " + body if body else ""))
        if self.command == "POST" and self.path in ("/emukill", "/runningGame"):   # like the real ES
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        if self.path == "/runningGame":
            out = json.dumps(E["game"]) if E["game"] else '{"msg":"NO GAME RUNNING"}'
        else:
            if self.path == "/emukill": E["game"] = None
            if self.path == "/launch": E["game"] = {"name": os.path.basename(body), "path": body}
            out = "OK"
        out = out.encode(); self.send_response(200); self.send_header("Content-Length",str(len(out))); self.end_headers(); self.wfile.write(out)
    do_GET = do_POST = _reply

# ---- fake /userdata/roms with gamelists, box art and a custom collection ----
TMP = tempfile.mkdtemp(prefix="mkgames-")
ROMS = os.path.join(TMP, "roms"); COLS = os.path.join(TMP, "collections")
for d in ("snes/images", "mame", "kodi-shortcuts", "n64"): os.makedirs(os.path.join(ROMS, d))
os.makedirs(COLS)
PNG = b"\x89PNG\r\n\x1a\nfake"
open(os.path.join(ROMS, "snes/images/smk-thumb.png"), "wb").write(PNG)
open(os.path.join(TMP, "secret.png"), "wb").write(b"outside")
open(os.path.join(ROMS, "snes/gamelist.xml"), "w").write("""<?xml version="1.0"?><gameList>
<game><path>./Super Mario Kart (USA).sfc</path><name>Super Mario Kart</name><releasedate>19920827T000000</releasedate>
 <players>1-2</players><genre>Racing, Driving</genre><rating>0.9</rating><favorite>true</favorite>
 <thumbnail>./images/smk-thumb.png</thumbnail><desc>Kart racing &amp; items.</desc><developer>Nintendo</developer></game>
<game><path>./Zelda (USA).sfc</path><name>Zelda: A Link to the Past</name><releasedate>19911121T000000</releasedate>
 <players>1</players><genre>Action / Adventure</genre><image>../../secret.png</image><lastplayed>20261001T200000</lastplayed><playcount>4</playcount></game>
<game><path>./Hidden.sfc</path><name>Hidden one</name><hidden>true</hidden></game>
</gameList>""")
open(os.path.join(ROMS, "mame/gamelist.xml"), "w").write("""<gameList>
<game><path>./mk2.zip</path><name>Mortal Kombat II</name><releasedate>1993</releasedate><players>2</players><genre>Fighting / Versus</genre></game>
</gameList>""")
open(os.path.join(ROMS, "kodi-shortcuts/gamelist.xml"), "w").write("<gameList><game><path>./Kodi-90s.sh</path><name>90s</name></game></gameList>")
open(os.path.join(ROMS, "n64/gamelist.xml"), "w").write("<gameList><game><path>broken")      # bad XML is skipped
open(os.path.join(COLS, "custom-2 Players.cfg"), "w").write(f"{ROMS}/mame/mk2.zip\n{ROMS}/snes/Super Mario Kart (USA).sfc\n{ROMS}/snes/gone.sfc\n")

# ---- load the real jukebox, pointed at the fakes ----
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
sys.path.insert(0, WEB)
import gamelib
gamelib.ROMS, gamelib.COLLECTIONS, gamelib.ES_SYSTEMS = ROMS, COLS, []
gamelib.THUMBS = os.path.join(TMP, "thumbs")
spec = importlib.util.spec_from_file_location("pw", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "playweb.py"))
pw = importlib.util.module_from_spec(spec); spec.loader.exec_module(pw)
pw.KODI_URL = "http://127.0.0.1:18080/jsonrpc"; pw.PLAY = "/bin/echo"
pw.ES_API = "http://127.0.0.1:18082"
POWERLOG = os.path.join(tempfile.gettempdir(), "jukebox-power.log")
pw.POWER = {c: ["sh", "-c", f"echo {c} >> {POWERLOG}"] for c in ("reboot", "shutdown")}
pw.kodi_starting = lambda: False   # no real Kodi process on the test machine
threading.Thread(target=ThreadingHTTPServer(("127.0.0.1",18081), pw.H).serve_forever, daemon=True).start()
def get(path):
    with urllib.request.urlopen("http://127.0.0.1:18081"+path, timeout=10) as r: return r.status, r.read().decode()
def j(path): return json.loads(get(path)[1])
ok = lambda c, msg: print(("PASS " if c else "FAIL ") + msg) or (c or sys.exit(1))

time.sleep(.3)
ok(j("/api/state") == {"kodi": False, "starting": False, "game": None}, "Kodi and ES down -> arcade idle, no game")
ok(j("/api/cmd?c=next")["ok"] is False, "Kodi down -> next fails gracefully")
threading.Thread(target=ThreadingHTTPServer(("127.0.0.1",18080), K).serve_forever, daemon=True).start(); time.sleep(.3)
st = j("/api/state")
ok(st["kodi"] and st["playing"] and st["count"]==3 and st["pos"]==0, f"state: playing pos 0 of 3 ({st['title']} / {st['artist']})")
ok(st["time"]==65 and st["total"]==210, "state: time 1:05 / 3:30")
q = j("/api/queue"); ok([s["title"] for s in q]==["Fire Water Burn","2 Unlimited - No Limit (1993)","All That She Wants"], "queue: titles (filename fallback without .mp3)")
j("/api/cmd?c=next"); ok(j("/api/state")["pos"]==1, "next -> pos 1")
j("/api/cmd?c=prev"); ok(j("/api/state")["pos"]==0, "prev -> pos 0")
j("/api/cmd?c=pause"); ok(j("/api/state")["paused"] is True, "pause -> paused")
j("/api/cmd?c=pause"); ok(j("/api/state")["paused"] is False, "pause again -> playing")
j("/api/goto?i=2"); ok(j("/api/state")["pos"]==2, "tap song 3 -> pos 2")
try: urllib.request.urlopen("http://127.0.0.1:18081/api/goto?i=abc", timeout=5); ok(False,"bad index")
except urllib.error.HTTPError as e: ok(e.code==400, "bad song index rejected (400)")
try: urllib.request.urlopen("http://127.0.0.1:18081/api/cmd?c=rm", timeout=5); ok(False,"bad cmd")
except urllib.error.HTTPError as e: ok(e.code==400, "unknown command rejected (400)")
j("/api/stop"); ok(j("/api/state")["playing"] is False, "stop -> stopped")
j("/api/goto?i=1"); ok(j("/api/state")["playing"] and j("/api/state")["pos"]==1, "tap song while stopped -> starts at it")
ok(j("/api/play?name=Disney&mode=shuffle")["ok"], "playlist button still works")
code, html = get("/"); ok(code==200 and "SONG LIST" in html and "SYSTEM" in html and "__PLAYLISTS__" not in html, "page renders (with SYSTEM)")

# ---- system section ----
def post(path):
    req = urllib.request.Request("http://127.0.0.1:18081"+path, data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=10) as r: return json.loads(r.read())
threading.Thread(target=ThreadingHTTPServer(("127.0.0.1",18082), ES).serve_forever, daemon=True).start(); time.sleep(.3)
try: get("/api/system?c=shutdown"); ok(False, "GET system")
except urllib.error.HTTPError as e: ok(e.code==404, "system actions refuse GET (no accidental shutdown)")
try: post("/api/system?c=rm"); ok(False, "bad system cmd")
except urllib.error.HTTPError as e: ok(e.code==404, "unknown system action rejected")
S["calls"].clear(); d = post("/api/system?c=menu")
ok(d["ok"] and "Application.Quit" in S["calls"], "back to menu while music plays -> Kodi quits")
E["game"] = {"name": "Mortal Kombat II", "path": "/userdata/roms/mame/mk2.zip", "systemName": "mame"}
pw.audio_player = lambda: (_ for _ in ()).throw(pw.KodiDown("off"))   # Kodi closed, a game runs
ok(j("/api/state")["game"] == "Mortal Kombat II", "state shows the running game")
d = post("/api/system?c=exitgame"); ok(d["ok"] and "GET /emukill" in E["calls"] and j("/api/state")["game"] is None, "exit game -> ES emukill")
ok(post("/api/system?c=exitgame")["msg"] == "No game is running", "exit game with nothing running -> message")
E["game"] = {"name": "Kodi-90s", "path": "/userdata/roms/kodi-shortcuts/Kodi-90s.sh"}
ok(j("/api/state")["game"] is None, "music shortcut is not reported as a game")
E["game"] = None
if os.path.exists(POWERLOG): os.remove(POWERLOG)
post("/api/system?c=reboot"); post("/api/system?c=shutdown"); time.sleep(.5)
ok(open(POWERLOG).read().split() == ["reboot", "shutdown"], "restart / shut down run the power commands")
open(os.path.join(tempfile.gettempdir(), "jukebox-page.js"), "w").write(html.split("<script>")[1].split("</script>")[0])

# ---- games page ----
code, gp = get("/games"); ok(code == 200 and "PLAY ON THE ARCADE" in gp, "games page renders")
open(os.path.join(tempfile.gettempdir(), "games-page.js"), "w").write(gp.split("<script>")[1].split("</script>")[0])
cat = j("/api/games"); G = {g["name"]: g for g in cat["games"]}
ok(sorted(G) == ["Mortal Kombat II", "Super Mario Kart", "Zelda: A Link to the Past"], "catalogue: hidden game, music shortcuts and broken gamelist skipped")
smk, mk, zelda = G["Super Mario Kart"], G["Mortal Kombat II"], G["Zelda: A Link to the Past"]
ok((smk["year"], smk["pl"], smk["genre"], smk["fav"], smk["rating"]) == ("1992", 2, "Racing", True, 4.5), "catalogue: year, players, main genre, favourite, rating /5")
ok((zelda["played"], zelda["count"], mk["genre"]) == ("20261001", 4, "Fighting"), "catalogue: last played, play count")
ok(cat["collections"] == [{"name": "2 Players", "ids": [mk["id"], smk["id"]]}], "collection '2 Players' in menu order, missing rom dropped")
req = urllib.request.Request("http://127.0.0.1:18081/api/games", headers={"Accept-Encoding": "gzip"})
with urllib.request.urlopen(req, timeout=5) as r:
    import gzip; ok(r.headers["Content-Encoding"] == "gzip" and json.loads(gzip.decompress(r.read()))["games"], "catalogue is gzipped for the phone")
d = j("/api/game?id=" + smk["id"]); ok(d["desc"] == "Kart racing & items." and d["dev"] == "Nintendo", "game details (description, developer)")
with urllib.request.urlopen("http://127.0.0.1:18081/api/img?id=" + smk["id"], timeout=5) as r:
    ok(r.read() == PNG and r.headers["Content-Type"] == "image/png", "unreadable picture -> original file served")
for bad, why in ((zelda["id"], "image outside the roms folder refused"), ("nope", "unknown image id -> 404")):
    try: get("/api/img?id=" + bad); ok(False, why)
    except urllib.error.HTTPError as e: ok(e.code == 404, why)
# launching
E["calls"].clear(); E["game"] = None
d = post("/api/launch?id=" + mk["id"])
ok(d["ok"] and f"POST /launch {ROMS}/mame/mk2.zip" in E["calls"], "launch at the menu -> ES /launch with the rom path")
d = post("/api/launch?id=" + smk["id"])
ok(d.get("busy") == "mk2.zip" and not any("Mario" in c for c in E["calls"]), "a game is running -> asks first, launches nothing")
d = post("/api/launch?id=" + smk["id"] + "&replace=1")
ok(d["ok"] and "GET /emukill" in E["calls"] and E["calls"][-1].endswith("Super Mario Kart (USA).sfc"), "confirm -> closes the game, then launches")
E["game"] = {"name": "Kodi-90s", "path": f"{ROMS}/kodi-shortcuts/Kodi-90s.sh"}
ok(post("/api/launch?id=" + mk["id"]).get("busy") == "the music", "music playing -> asks first")
threading.Timer(1.2, lambda: E.update(game=None)).start()      # Kodi takes a moment to quit
E["calls"].clear(); t0 = time.time(); d = post("/api/launch?id=" + mk["id"] + "&replace=1")
ok(d["ok"] and time.time() - t0 > 1 and E["calls"][-1].endswith("mk2.zip"), "confirm -> stops the music, waits for the menu, launches")
ok(post("/api/launch?id=../../etc/passwd")["msg"] == "Unknown game", "only known game ids can be launched")
open(os.path.join(ROMS, "mame/gamelist.xml"), "w").write('<gameList><game><path>./sf2.zip</path><name>Street Fighter II</name></game></gameList>')
ok("Street Fighter II" in [g["name"] for g in j("/api/games")["games"]], "catalogue refreshes when a gamelist changes")
try:
    from PIL import Image
    os.makedirs(os.path.join(ROMS, "mame/media/image")); os.makedirs(os.path.join(ROMS, "mame/media/box"))
    Image.new("RGB", (900, 700), "red").save(os.path.join(ROMS, "mame/media/image/sf2.png"))
    Image.new("RGBA", (600, 800), (0, 0, 255, 128)).save(os.path.join(ROMS, "mame/media/box/sf2.png"))
    open(os.path.join(ROMS, "mame/gamelist.xml"), "w").write('<gameList><game><path>./sf2.zip</path><name>Street Fighter II</name><image>./media/image/sf2.png</image></game></gameList>')
    sf2 = [g for g in j("/api/games")["games"] if g["name"] == "Street Fighter II"][0]
    import io
    with urllib.request.urlopen("http://127.0.0.1:18081/api/img?id=" + sf2["id"], timeout=10) as r:
        im = Image.open(io.BytesIO(r.read()))
        ok(r.headers["Content-Type"] == "image/webp" and im.size == (300, 400) and im.getpixel((5, 5))[2] > 100,
           "box cover preferred over the mix image, shrunk to a 300px WebP")
    ok(os.path.exists(os.path.join(gamelib.THUMBS, sf2["id"] + ".webp")), "thumbnail cached on disk")
except ImportError:
    print("SKIP thumbnail test (no Pillow)")
print("ALL TESTS PASSED")

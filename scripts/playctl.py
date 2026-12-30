#!/usr/bin/env python3
# Unified playlist launcher for the MK arcade. Used by play.sh and the web remote.
#   playctl.py <80s|90s|2000s|Disney|Kids> [shuffle|play]
#
# - Kodi already running  -> drives Kodi directly over JSON-RPC (instant switch:
#   populate the queue with every track, play, loop, show the visualizer).
# - At EmulationStation    -> asks ES (HTTP API, port 1234) to launch the matching
#   roms/kodi-shortcuts/Kodi-<name>.sh, exactly like picking it in the menu;
#   the shortcut writes the flag file and service.autoexec plays it.
import sys, os, json, base64, time, fcntl, subprocess, urllib.request

PLAYLISTS = {"80s":"Playlist80","90s":"Playlist90","2000s":"Playlist2000",
             "Disney":"PlaylistDisney","Kids":"PlaylistKids"}
PLDIR   = "/userdata/system/.kodi/userdata/playlists/music"
SPECIAL = "special://profile/playlists/music"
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
AUTH = _kodi_auth()

def jrpc(method, params=None, timeout=8):
    body = {"jsonrpc":"2.0","id":1,"method":method}
    if params: body["params"] = params
    req = urllib.request.Request("http://localhost:8080/jsonrpc",
            data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json","Authorization":"Basic "+AUTH})
    return json.load(urllib.request.urlopen(req, timeout=timeout))

def kodi_up():
    try:
        jrpc("JSONRPC.Ping", timeout=3); return True
    except Exception:
        return False

def kodi_running():
    """Kodi (or its launcher) is alive, even if JSON-RPC isn't answering yet.
    Never cold-start a second Kodi: batocera-kodilauncher recreates its message
    fifo, which makes the first launcher kill its Kodi and restart
    EmulationStation -> two ES/X sessions."""
    return subprocess.run(["sh", "-c", "pgrep -x kodi.bin || pgrep -f [b]atocera-kodilauncher"],
                          stdout=subprocess.DEVNULL).returncode == 0

def wait_up(seconds):
    for _ in range(seconds * 2):
        if kodi_up():
            return True
        time.sleep(0.5)
    return False

def warm(pl, mode):
    tracks = [l.strip() for l in open(f"{PLDIR}/{pl}.m3u", encoding="utf-8", errors="ignore")
              if l.strip() and not l.startswith("#")]
    jrpc("Playlist.Clear", {"playlistid":0})
    if tracks:
        jrpc("Playlist.Add", {"playlistid":0, "item":[{"file":t} for t in tracks]})
    # explicit both ways: Kodi keeps the previous shuffle state otherwise
    params = {"item":{"playlistid":0}, "options":{"shuffled": mode == "shuffle"}}
    jrpc("Player.Open", params)
    # wait for audio, then loop + show visualizer
    for _ in range(40):
        if any(p.get("type")=="audio" for p in jrpc("Player.GetActivePlayers")["result"]):
            break
        time.sleep(0.25)
    try: jrpc("Player.SetRepeat", {"playerid":0, "repeat":"all"})
    except Exception: pass
    time.sleep(0.8)
    jrpc("GUI.ActivateWindow", {"window":"visualisation"})
    return f"playing {pl} ({mode}) [live], {len(tracks)} songs"

ES_API = "http://127.0.0.1:1234"
SHORTCUTS = "/userdata/roms/kodi-shortcuts"

def es(path, data=None, timeout=5):
    req = urllib.request.Request(ES_API + path, data=data.encode() if data else None)
    return urllib.request.urlopen(req, timeout=timeout).read().decode()

def cold(name, pl, mode):
    """Start Kodi by asking EmulationStation to launch the playlist shortcut.

    Kodi must run inside ES's X session (like the shortcuts do). The old way,
    `batocera-es-swissknife --kodi`, stops X and runs Kodi on GBM, which on
    this Intel HD 2500 can't get the screen: black screen, fd leak, crashes."""
    try:
        if "NO GAME RUNNING" not in es("/runningGame"):
            return "a game is running: quit it first", False
        es("/launch", f"{SHORTCUTS}/Kodi-{name}.sh")
    except OSError:
        return "EmulationStation is not answering, try again in a moment", False
    return f"starting Kodi with {pl} ({mode}) [cold]", True

def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "90s"
    mode = sys.argv[2] if len(sys.argv) > 2 else "shuffle"
    if name not in PLAYLISTS:
        print(f"unknown playlist '{name}' (use {'|'.join(PLAYLISTS)})"); sys.exit(1)
    if mode not in ("shuffle","play"):
        print("mode must be shuffle|play"); sys.exit(1)
    pl = PLAYLISTS[name]
    # one launcher at a time (two quick taps on the phone)
    lock = open("/tmp/playctl.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    if kodi_up():
        print(warm(pl, mode))
    elif kodi_running():
        if wait_up(30):
            print(warm(pl, mode))
        else:
            print("Kodi is still starting, try again in a moment"); sys.exit(1)
    else:
        msg, ok = cold(name, pl, mode)
        print(msg)
        if not ok:
            sys.exit(1)
        # Hold the lock until Kodi's autoexec add-on has started this playlist,
        # so a second tap switches *after* it instead of being mixed into it.
        for _ in range(90):
            try:
                if any(p.get("type") == "audio" for p in jrpc("Player.GetActivePlayers", timeout=2)["result"]):
                    break
            except Exception:
                pass
            time.sleep(0.5)
        if mode == "play":           # the shortcuts always shuffle
            warm(pl, mode)

if __name__ == "__main__":
    main()

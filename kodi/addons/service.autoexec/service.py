# -*- coding: utf-8 -*-
# Kodi service for the Mortal Kombat arcade (Batocera).
#
# Reads a flag file written by the kodi-shortcuts launcher scripts and:
#   1. Loads the requested .m3u as INDIVIDUAL songs into the music play
#      queue (playlist id 0) -- this is what makes the "Now Playing" song
#      list browsable so you can change tracks while it plays.
#   2. Starts playback (optionally shuffled / looped).
#   3. Switches to the full-screen ProjectM visualizer.
#
# Flag file: special://profile/play-on-start.txt
# Supported line formats (written by Kodi-*.sh):
#     shuffle:special://profile/playlists/music/Playlist90.m3u
#     play:special://profile/playlists/music/Playlist90.m3u
#
# IMPORTANT (the bug this fixes):
#   The previous version did Player.Open({"file": <m3u>}) which plays the
#   playlist but leaves the music queue (playlistid 0) EMPTY. With an empty
#   queue the "Now Playing" window shows nothing, so you can't see or change
#   the songs. Here we read the m3u and add every track to the queue, so the
#   song list (button Y -> MusicPlaylist) is fully populated and selectable.

import json
import traceback

import xbmc
import xbmcvfs

# =======================
# CONFIG
# =======================
FLAG_FILE = xbmcvfs.translatePath("special://profile/play-on-start.txt")

# Service loop heartbeat (seconds)
POLL_INTERVAL = 0.5

# After playback is confirmed started, switch to the full-screen visualizer.
SHOW_VIZ = True

# Loop the playlist forever (nice for a party arcade). Set False to stop at end.
ENABLE_REPEAT_ALL = True

# Max time to wait for the audio player to actually start (ms) before showing viz
WAIT_FOR_AUDIO_MS = 15000

# Write extra debug into kodi.log
VERBOSE_LOG = True

# Music play queue id in Kodi
MUSIC_PLAYLIST_ID = 0

ADDON_TAG = "service.autoexec"


# =======================
# LOGGING
# =======================
def log(msg, level=xbmc.LOGINFO):
    try:
        if isinstance(msg, (dict, list)):
            msg = json.dumps(msg, ensure_ascii=False)
        xbmc.log(f"{ADDON_TAG}: {msg}", level)
    except Exception:
        xbmc.log(f"{ADDON_TAG}: <log-failed>", xbmc.LOGERROR)


# =======================
# JSON-RPC HELPER
# =======================
def jrpc(method, params=None):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params:
        payload["params"] = params
    raw = xbmc.executeJSONRPC(json.dumps(payload))
    try:
        data = json.loads(raw)
        if VERBOSE_LOG:
            log({"jrpc": {"method": method, "resp": data}}, xbmc.LOGDEBUG)
        return data
    except Exception:
        log(f"JSON parse error for {method}: {raw}", xbmc.LOGERROR)
        return {}


# =======================
# M3U / PLAYBACK
# =======================
def read_m3u_tracks(uri):
    """Read an .m3u (special:// or absolute) and return the list of track paths."""
    path = xbmcvfs.translatePath(uri) if uri.startswith("special://") else uri
    tracks = []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    tracks.append(line)
    except Exception:
        log("read_m3u_tracks failed\n" + traceback.format_exc(), xbmc.LOGERROR)
    log(f"read_m3u_tracks: {len(tracks)} tracks from {uri}")
    return tracks


def wait_for_audio(timeout_ms):
    waited = 0
    while waited < timeout_ms:
        r = jrpc("Player.GetActivePlayers")
        for p in (r.get("result") or []):
            if p.get("type") == "audio":
                return True
        xbmc.sleep(250)
        waited += 250
    return False


def start_playlist(uri, shuffled=False):
    """Populate the music queue with individual songs, then play + show viz."""
    tracks = read_m3u_tracks(uri)

    jrpc("Playlist.Clear", {"playlistid": MUSIC_PLAYLIST_ID})

    if tracks:
        # Add every track as its own item so the Now-Playing list is browsable.
        items = [{"file": t} for t in tracks]
        jrpc("Playlist.Add", {"playlistid": MUSIC_PLAYLIST_ID, "item": items})
    else:
        # Fallback: let Kodi resolve the playlist file directly.
        log("no tracks parsed; falling back to opening the m3u directly",
            xbmc.LOGWARNING)
        jrpc("Playlist.Add",
             {"playlistid": MUSIC_PLAYLIST_ID, "item": {"file": uri}})

    params = {"item": {"playlistid": MUSIC_PLAYLIST_ID}}
    if shuffled:
        params["options"] = {"shuffled": True}
    log(f"start_playlist: uri={uri} shuffled={shuffled}")
    jrpc("Player.Open", params)

    if ENABLE_REPEAT_ALL:
        xbmc.executebuiltin("PlayerControl(repeatall)")

    if SHOW_VIZ:
        if wait_for_audio(WAIT_FOR_AUDIO_MS):
            # small settle so ProjectM initialises cleanly before the switch
            xbmc.sleep(800)
            jrpc("GUI.ActivateWindow", {"window": "visualisation"})
            log("visualisation activated")
        else:
            log("audio did not start in time; skipping viz switch",
                xbmc.LOGWARNING)


# =======================
# FLAG FILE
# =======================
def read_flag():
    if not xbmcvfs.exists(FLAG_FILE):
        return None
    try:
        f = xbmcvfs.File(FLAG_FILE, "r")
        try:
            line = f.read().strip()
        finally:
            f.close()
        if not line:
            return None

        parts = line.split(":", 1)
        if len(parts) != 2:
            log(f"flag parse: unexpected line: {line}", xbmc.LOGWARNING)
            return None

        cmd = parts[0].strip().lower()
        uri = parts[1].strip()
        if cmd not in ("shuffle", "play"):
            log(f"flag parse: unsupported cmd '{cmd}' in '{line}'", xbmc.LOGWARNING)
            return None
        return {"cmd": cmd, "uri": uri}
    except Exception:
        log("read_flag failed\n" + traceback.format_exc(), xbmc.LOGERROR)
        return None


def clear_flag():
    try:
        if xbmcvfs.exists(FLAG_FILE):
            xbmcvfs.delete(FLAG_FILE)
    except Exception:
        log("clear_flag failed\n" + traceback.format_exc(), xbmc.LOGERROR)


# =======================
# SERVICE LOOP
# =======================
def main():
    log("service starting")
    mon = xbmc.Monitor()

    while not mon.abortRequested():
        try:
            flag = read_flag()
            if flag:
                start_playlist(flag["uri"], shuffled=(flag["cmd"] == "shuffle"))
                clear_flag()
        except Exception:
            log("service loop error\n" + traceback.format_exc(), xbmc.LOGERROR)

        if mon.waitForAbort(POLL_INTERVAL):
            break

    log("service exiting")


if __name__ == "__main__":
    main()

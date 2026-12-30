# Kodi playlist / visualizer fix

## How the music feature works

1. In EmulationStation you open the **Kodi Shortcuts** system and pick a decade
   (`80s`, `90s`, `2000s`, `Disney`, `Kids`). That runs e.g.
   `roms/kodi-shortcuts/Kodi-90s.sh`, which:
   * writes a flag file
     `special://profile/play-on-start.txt` containing
     `shuffle:special://profile/playlists/music/Playlist90.m3u`, then
   * launches Kodi.
2. The Kodi service add-on **`service.autoexec`** (runs at Kodi startup) reads the
   flag and starts the playlist, then shows the **ProjectM** visualizer.

## The bug

The old `service.autoexec/service.py` started playback with:

```python
Player.Open({"item": {"file": "<the .m3u>"}})
```

That plays the playlist, **but it never fills the music play queue
(`playlistid 0`)**. Verified live: while music was playing,
`Playlist.GetItems(playlistid=0)` returned `total: 0`.

Consequence: pressing a button to "go back" left the visualizer and dropped you on
the Kodi Home screen, and the **Now Playing** song list was *empty* — so there was
no way to see the playlist or jump to another track. (This is almost certainly why
the earlier `gamepad.xml` with `Y → ActivateWindow(MusicPlaylist)` looked broken and
was disabled: it opened an empty list.)

## The fix

Two changes, both in this repo:

### 1. `kodi/addons/service.autoexec/service.py`

Instead of opening the `.m3u` as one opaque item, the service now **reads the m3u
and adds every track individually** to the queue, then plays it:

```python
tracks = read_m3u_tracks(uri)            # ['/userdata/music/90s/a.mp3', ...]
Playlist.Clear({"playlistid": 0})
Playlist.Add({"playlistid": 0, "item": [{"file": t} for t in tracks]})
Player.Open({"item": {"playlistid": 0}, "options": {"shuffled": True}})
```

It then waits for audio to actually start and switches to the visualizer
(`GUI.ActivateWindow("visualisation")`). `ENABLE_REPEAT_ALL = True` loops the
playlist so the music never stops on its own.

Verified live through the real launcher flow: queue now holds **55 songs** and the
window is **12006 (Audio visualisation)**.

### 2. `kodi/keymaps/zzz_arcade_music.xml`

A controller keymap (modern `game.controller.default` format) that makes the
arcade buttons navigate between the visualizer and the song list:

* **In the visualizer (`<Visualisation>`):**
  * **START** or any face button (the four corner buttons) → open the
    Now-Playing **song list**
  * **L1 / R1** (Run / Block) → previous / next track
* **In the song list (`<MusicPlaylist>`):**
  * joystick ↑/↓ → choose, **any corner button** → play the highlighted song
  * **START** → back to the visualizer
  * **L1 / R1** → previous / next track

START is the toggle because it's the one button Kodi and Batocera read from the
same encoder input (9). The corner buttons have different letters in Kodi's
controller map, so they're all bound to the same action in each window.

So the loop is: **START → pick a song with the stick + a corner button → START.**

## Applying after a restore

Both files load automatically the next time Kodi starts (each playlist launch
starts a fresh Kodi). No manual reload needed. To hot-reload while Kodi is running:

```sh
# reload just the service add-on
curl -u kodi:<pw> 'http://<ip>:8080/jsonrpc' -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"service.autoexec","enabled":false}}'
# ...then enabled:true. Keymaps reload on next Kodi start.
```

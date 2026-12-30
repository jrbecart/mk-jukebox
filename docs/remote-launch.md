# Controlling the arcade from a phone or computer

To **switch the arcade on** from the phone, see [remote-power.md](remote-power.md).

## Games: `http://<cabinet-ip>:8081/games`

The **Games** tab of the MK Jukebox page (tabs at the top: *Music* / *Games*).

* **Lists** (the chips under the search box): *All*, the custom menus
  (*2 Players*, *Adventure*, any new `custom-*` collection appears by itself),
  *★ Favourites*, *2+ players*, *Recently played*.
* **Filters:** system, genre, decade, plus a **search** box (name, system,
  genre or year; several words narrow it down). *Clear filters* resets them.
  The page remembers your last filters.
* **Sort:** menu order (for the custom menus: the hand-ranked 2 Players order),
  name, oldest / newest, best rated, most played, recently played.
* **Tap a game:** box art, players, rating, description, and **▶ PLAY ON THE
  ARCADE**. If a game or the music is already running, the page asks before
  closing it. *Exit game* at the top closes the running game.

Hidden games are left out. The list is read from EmulationStation's own
`gamelist.xml` files and collections, so it follows any change made on the
cabinet (refreshes by itself). Games start through EmulationStation's API
(`POST /launch`), exactly like picking them in the menu.

# Controlling the music

Five ways, from simplest to most technical. All of them need the device to be on
the **same Wi-Fi / network** as the cabinet (`<cabinet-ip>`).

| Way | Start a playlist | Next / prev / pause | Pick a song | Needs Kodi already running |
|-----|:---:|:---:|:---:|:---:|
| 1. **MK Jukebox** page `:8081` | ✅ | ✅ | ✅ | no (starts it) |
| 2. Kodi web remote `:8080` | (library) | ✅ | ✅ | yes |
| 3. Kodi remote app (Kore / iOS) | (library) | ✅ | ✅ | yes |
| 4. AirPlay from an iPhone | your own music | on the phone | on the phone | yes |
| 5. SSH command | ✅ | ✅ | — | no |

## 1. MK Jukebox: `http://<cabinet-ip>:8081/` (recommended)

Our own page, no login. Open it in any browser. On a phone, use **Add to Home
Screen** to get an app-like icon.

* **Playlists:** one tap on **80s / 90s / 2000s / Disney / Kids**. If Kodi isn't
  running it is started for you; if it is, the playlist switches instantly.
  **Shuffle / In order** toggle, **Stop music** (quits Kodi back to the arcade menu).
* **Now playing:** title, artist and a progress bar.
* **⏮ ⏯ ⏭:** previous, play/pause, next.
* **Song list:** the whole current playlist. **Tap any song to play it**; the
  current song is highlighted in red. The list refreshes by itself when the
  playlist changes, even if it was changed on the cabinet.

It runs on the cabinet as the Batocera service `playweb` and starts at boot.

## 2. Kodi's web remote: `http://<cabinet-ip>:8080/`

Kodi's built-in web interface ("Chorus"). It only answers **while Kodi is
running**, so start a playlist first (jukebox or arcade menu).

* Login: user **`kodi`**, password = `KODI_WEB_PASSWORD` in your `secrets.env`.
* Full control: now-playing queue, tap a song, next/previous, pause, **volume**,
  search and browse the whole music library, start any album or artist.

## 3. Kodi remote app

Same control as the web remote, in an app:

* **Android:** **Kore** (the official Kodi remote, Play Store).
* **iPhone / iPad:** **Official Kodi Remote** (App Store).

Kodi announces itself on the network (zeroconf is on), so the app should find it
by itself, listed as **`batocera.linux`**. If it doesn't, add it by hand:
host `<cabinet-ip>`, port `8080`, user `kodi`, the same password. Kodi must be
running.

## 4. AirPlay (iPhone / iPad / Mac)

AirPlay is enabled in Kodi, so you can play **your own music** (Apple Music,
Spotify…) through the cabinet's speakers:

1. Make sure Kodi is running on the cabinet: start any playlist (jukebox page or
   arcade menu).
2. On the iPhone: **Control Center → AirPlay icon → `batocera.linux`**.
3. Your music takes over on the cabinet's speakers. Control it from the phone.

Audio only (AirPlay video is off), no password. Kodi must be running: AirPlay
disappears from the phone's list when Kodi is closed.

## 5. SSH (laptop, or phone apps like Termius)

```sh
ssh root@<cabinet-ip> '/userdata/system/scripts/play.sh 90s'          # shuffle 90s
ssh root@<cabinet-ip> '/userdata/system/scripts/play.sh Disney play'  # in order
```

Playlists: `80s | 90s | 2000s | Disney | Kids` · mode: `shuffle` (default) or `play`.
The jukebox page uses the same launcher.

## How it works

| File in the repo | On the cabinet | Role |
|------|----------------|------|
| `web/playweb.py`      | `/userdata/system/scripts/playweb.py` | the MK Jukebox web server (port 8081) |
| `web/gamelib.py`      | `/userdata/system/scripts/gamelib.py` | the Games page and game catalogue |
| `web/playweb.service` | `/userdata/system/services/playweb`   | Batocera service (autostart) |
| `scripts/playctl.py`  | `/userdata/system/scripts/playctl.py` | launcher logic |
| `scripts/play.sh`     | `/userdata/system/scripts/play.sh`    | SSH wrapper around playctl |

* **Starting a playlist (`playctl.py`):** if Kodi is running, it fills Kodi's
  play queue with every song of the `.m3u` over Kodi's JSON-RPC API, plays it,
  turns on repeat-all and shows the visualizer. If the cabinet is at the arcade
  menu, it asks EmulationStation (HTTP API on port 1234, `POST /launch`) to
  start `roms/kodi-shortcuts/Kodi-<name>.sh`, exactly like picking the shortcut
  in the menu; the shortcut writes the flag file
  `…/.kodi/userdata/play-on-start.txt` and Kodi's `service.autoexec` add-on plays
  it. If a game is running it refuses instead of killing the game.
  *Don't* use `batocera-es-swissknife --kodi` here: it stops X and runs Kodi on
  GBM, which on this Intel HD 2500 can't get the screen (black screen, Kodi
  leaks GPU fence handles until it crashes). From the shortcut, Kodi runs inside
  EmulationStation's X session and works.
* **Controls (`playweb.py`):** the page polls `/api/state` every 3 s. Buttons call
  `/api/cmd?c=prev|pause|next` and `/api/goto?i=<n>`, which map to Kodi's
  `Player.GoTo` / `Player.PlayPause`. The song list comes from `/api/queue`
  (`Playlist.GetItems`). No password is stored in the scripts: they read Kodi's
  web credentials from Kodi's own settings on the cabinet.

Manage the service on the cabinet:

```sh
batocera-services enable playweb                    # autostart (already on)
/userdata/system/services/playweb restart           # after updating playweb.py
```

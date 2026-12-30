# MK Jukebox

Turn a [Batocera](https://batocera.org) arcade cabinet into a jukebox, and control it from your phone.

Built for a Mortal Kombat II cabinet running Batocera 41 with Kodi 21. It has no dependencies on the cabinet beyond the
Python that Batocera ships.

| Music | Games | Start a game | System |
|:---:|:---:|:---:|:---:|
| <img src="docs/img/music.jpg" width="200" alt="Playlist buttons, player controls and the song list"> | <img src="docs/img/games.jpg" width="200" alt="Grid of game covers with search and filters"> | <img src="docs/img/game.jpg" width="200" alt="Game details with a Play on the arcade button"> | <img src="docs/img/system.jpg" width="200" alt="Arcade menu, exit game, restart and shut down buttons"> |

*The real pages, with made-up songs, games and covers.*

## What it does

- **Music:** start a playlist with one tap, see what's playing, skip, pause, and tap any song in the list. If Kodi isn't
  running, it is started for you.
- **Games:** browse every game on the cabinet by list, system, genre, decade or name, and start it from the phone.
- **System:** exit a game, go back to the menu, restart or shut down.
- **On the cabinet:** any corner button opens the song list over the visualizer, START switches between the two.

It works on a computer too:

<img src="docs/img/games-computer.jpg" width="720" alt="The Games page in a computer browser, showing the 2 Players list">

## The cabinet

<img src="docs/button-map.jpg" width="520" alt="Photo of the Mortal Kombat II control panel with every button labelled">

## How it works

<img src="docs/img/how-it-works.jpg" width="720" alt="The phone talks to MK Jukebox on port 8081, which controls Kodi and EmulationStation on the cabinet">

More detail is in [the phone control guide](docs/remote-launch.md#how-it-works).

## Install

You need SSH access to the cabinet with a key (`ssh-copy-id root@<cabinet-ip>`), `rsync` on your computer, and Kodi's web
server switched on (*Settings > Services > Control > Allow remote control via HTTP*, port 8080, with a password).

```sh
./install.sh <cabinet-ip>
ssh root@<cabinet-ip> 'bash -s' < scripts/generate-playlists.sh
```

Put your music in `/userdata/music/` in the folders `80s`, `90s`, `2000s`, `Disney` and `Kids` before the second command.
Then enable the *Autoexec Service* add-on in Kodi, restart EmulationStation, and open `http://<cabinet-ip>:8081/`.

**Your own playlists:** the names are listed in `web/playweb.py`, `scripts/playctl.py` and
`scripts/generate-playlists.sh`, with one `Kodi-<name>.sh` per playlist in `roms/kodi-shortcuts/`.

## Security

**Home network only.** The page has no login: anyone who can reach port 8081 can start games or shut the cabinet down.
Never forward that port to the internet. Batocera's default SSH password is public, so change it too.

## Guides

- [Controlling music and games from a phone](docs/remote-launch.md)
- [Switching the cabinet on from a phone](docs/remote-power.md)
- [Button mapping](docs/button-mapping.md) for a Mortal Kombat II panel
- [Why Kodi's song list was empty, and the fix](docs/kodi-playlist-fix.md)
- Printable cheat sheet with your own QR codes: `python3 tools/make_cheatsheet.py <cabinet-ip>`

<img src="docs/img/cheatsheet.jpg" width="420" alt="Printable one-page cheat sheet with button map, combos and QR codes">

*The cheat sheet, made with a sample address.*

## Backup and restore

`backup.sh` pulls the cabinet's settings into this folder and moves known passwords into `secrets.env`. `restore.sh` puts
them back; try `--dry-run` first. The list of files is in `tools/common.sh`. Pulled settings are git-ignored, because
they can still hold private details: keep them in a private place.

## Tests

```sh
python3 tools/test_jukebox.py    # the page, against a fake Kodi and EmulationStation
python3 tools/test_redact.py     # the password redaction
```

## License

[MIT](LICENSE). This is a fan project, not affiliated with Batocera, Kodi or the owners of Mortal Kombat. No games, music
or artwork are included.

# MK Jukebox

Turn a [Batocera](https://batocera.org) arcade cabinet into a jukebox, and control it from your phone.

Built for a Mortal Kombat II cabinet running Batocera 41 with Kodi 21. It has no dependencies on the cabinet beyond the
Python that Batocera ships.

<img src="docs/jukebox.jpg" width="300" alt="The jukebox page on a phone: playlist buttons, player controls and a song list">

*Sample songs.*

## What it does

- **Music:** start a playlist with one tap, see what's playing, skip, pause, and tap any song in the list. If Kodi isn't
  running, it is started for you.
- **Games:** browse every game on the cabinet by list, system, genre, decade or name, and start it from the phone.
- **System:** exit a game, go back to the menu, restart or shut down.
- **On the cabinet:** any corner button opens the song list over the visualizer, START switches between the two.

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

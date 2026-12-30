#!/bin/bash
# Install MK Jukebox on a Batocera cabinet over SSH.
#
#   ./install.sh <cabinet-ip>
#
# Copies the web page, the playlist launcher, the Kodi add-on, the button keymap
# and the five music shortcuts, then starts the page on port 8081.
# Files with the same names on the cabinet are overwritten; nothing is deleted.
# An existing kodi-shortcuts/gamelist.xml or system entry is left alone.
set -euo pipefail
cd "$(dirname "$0")"
. tools/common.sh
IP="${1:?usage: ./install.sh <cabinet-ip>}"
open_ssh "$IP"
S=/userdata/system; R=/userdata/roms/kodi-shortcuts; ES=$S/configs/emulationstation

rsh "mkdir -p $S/scripts $S/services $S/logs $ES $K/addons/service.autoexec $K/userdata/keymaps $K/userdata/playlists/music $R"
push() { rsync -a --no-owner --no-group -e "$RSH" "$@"; }
push web/playweb.py web/gamelib.py scripts/play.sh scripts/playctl.py "$HOST:$S/scripts/"
push web/playweb.service "$HOST:$S/services/playweb"
push kodi/addons/service.autoexec/ "$HOST:$K/addons/service.autoexec/"
push kodi/keymaps/zzz_arcade_music.xml "$HOST:$K/userdata/keymaps/"
push roms/kodi-shortcuts/*.sh "$HOST:$R/"
push --ignore-existing roms/kodi-shortcuts/gamelist.xml "$HOST:$R/"
if ! rsh "grep -qs '<name>kodi-shortcuts</name>' $ES/es_systems_*.cfg"; then
  push roms/es_systems_kodi-shortcuts.cfg "$HOST:$ES/"
fi
rsh "chmod +x $S/scripts/play.sh $S/scripts/playctl.py $S/services/playweb $R/*.sh
     batocera-services enable playweb; $S/services/playweb restart"
echo ">> installed: http://$IP:8081/"
echo "   Next: build the playlists (scripts/generate-playlists.sh), enable the"
echo "   'Autoexec Service' add-on in Kodi, and restart EmulationStation."

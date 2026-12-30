# Shared by backup.sh and restore.sh -- sourced, not executed.
#
# MAP: one line per item, "repo path|cabinet path".
#   - a trailing "/" means a directory (synced recursively, never --delete)
#   - no trailing "/" means a single file
# Keep this list as the single source of truth: backup pulls it, restore pushes it.

K=/userdata/system/.kodi
MAP=(
  # --- Kodi: our add-ons + the extra plugins in use -----------------------
  "kodi/addons/service.autoexec/|$K/addons/service.autoexec/"
  "kodi/addons/visualization.projectm/|$K/addons/visualization.projectm/"
  "kodi/addons/script.globalsearch/|$K/addons/script.globalsearch/"
  "kodi/addons/script.module.unidecode/|$K/addons/script.module.unidecode/"
  "kodi/addons/plugin.library.node.editor/|$K/addons/plugin.library.node.editor/"
  # --- Kodi: settings, keymaps, playlists, library nodes, add-on settings --
  "kodi/keymaps/|$K/userdata/keymaps/"
  "kodi/userdata/guisettings.xml|$K/userdata/guisettings.xml"
  "kodi/userdata/advancedsettings.xml|$K/userdata/advancedsettings.xml"
  "kodi/userdata/sources.xml|$K/userdata/sources.xml"
  "kodi/userdata/profiles.xml|$K/userdata/profiles.xml"
  "kodi/userdata/Lircmap.xml|$K/userdata/Lircmap.xml"
  "kodi/userdata/RssFeeds.xml|$K/userdata/RssFeeds.xml"
  "kodi/userdata/PartyMode.xsp|$K/userdata/PartyMode.xsp"
  "kodi/userdata/playlists/|$K/userdata/playlists/"
  "kodi/userdata/library/|$K/userdata/library/"
  "kodi/userdata/addon_data/|$K/userdata/addon_data/"
  "kodi/userdata/peripheral_data/|$K/userdata/peripheral_data/"
  # --- Batocera / EmulationStation / RetroArch ---------------------------
  "batocera/batocera.conf|/userdata/system/batocera.conf"
  "batocera/custom.sh|/userdata/system/custom.sh"
  "batocera/pro-custom.sh|/userdata/system/pro-custom.sh"
  "batocera/configs/emulationstation/es_systems_custom.cfg|/userdata/system/configs/emulationstation/es_systems_custom.cfg"
  "batocera/configs/emulationstation/es_settings.cfg|/userdata/system/configs/emulationstation/es_settings.cfg"
  "batocera/configs/emulationstation/es_input.cfg|/userdata/system/configs/emulationstation/es_input.cfg"
  "batocera/configs/emulationstation/collections/|/userdata/system/configs/emulationstation/collections/"
  "batocera/configs/emulationstation/themesettings/|/userdata/system/configs/emulationstation/themesettings/"
  "batocera/configs/retroarch/retroarchcustom.cfg|/userdata/system/configs/retroarch/retroarchcustom.cfg"
  "batocera/configs/retroarch/overlay.cfg|/userdata/system/configs/retroarch/overlay.cfg"
  "batocera/configs/retroarch/remaps/|/userdata/system/configs/retroarch/config/remaps/"
  "batocera/configs/retroarch/retroarch-core-options.cfg|/userdata/system/configs/retroarch/cores/retroarch-core-options.cfg"
  "batocera/splash/|/userdata/splash/"
  # --- Music launchers (EmulationStation "Kodi Shortcuts" system) ---------
  "roms/kodi-shortcuts/|/userdata/roms/kodi-shortcuts/"
  # --- Remote launcher + phone web remote --------------------------------
  "scripts/play.sh|/userdata/system/scripts/play.sh"
  "scripts/playctl.py|/userdata/system/scripts/playctl.py"
  "web/playweb.py|/userdata/system/scripts/playweb.py"
  "web/gamelib.py|/userdata/system/scripts/gamelib.py"
  "web/playweb.service|/userdata/system/services/playweb"
)

# Never copied in either direction (media, caches, junk).
RSYNC_EXCLUDES=(--exclude='*.mp3' --exclude='*.MP3' --exclude='*.log'
                --exclude='*.pyc' --exclude='__pycache__/' --exclude='.DS_Store')

# Files made immutable (chattr +i) on the cabinet so Batocera's controller wizard
# can't overwrite the button mapping (Mortal Kombat's MAME configs depend on it).
# restore.sh unlocks them before pushing and locks them again afterwards.
LOCKED_FILES=(/userdata/system/configs/emulationstation/es_input.cfg)

# Kodi add-ons that must be enabled after a fresh restore (Kodi may register
# add-ons copied onto disk as disabled).
KODI_ADDONS_TO_ENABLE=(service.autoexec visualization.projectm script.globalsearch
                       script.module.unidecode plugin.library.node.editor)

# Keys merged into /boot/batocera-boot.conf (the file itself isn't copied:
# it holds a per-install randomseed).
BOOT_KEYS=(sharedevice amdgpu wifi.enabled system.hostname system.timezone wifi.ssid wifi.key)

# Secret placeholders: __SECRET_<NAME>__ in committed files, real values in the
# git-ignored ./secrets.env as NAME=value.
SECRET_RE='__SECRET_[A-Z0-9_]+__'

# ---- SSH: one multiplexed connection (Batocera's dropbear rate-limits reconnects)
open_ssh() {  # open_ssh <ip>
  HOST="root@$1"; SOCK="$(mktemp -u /tmp/bato-XXXXXX.sock)"
  ssh -M -S "$SOCK" -fN -o BatchMode=yes -o StrictHostKeyChecking=accept-new \
      -o ConnectTimeout=20 -o ServerAliveInterval=10 -o ServerAliveCountMax=12 "$HOST" \
    || { echo "!! cannot SSH to $HOST (is your key installed? ssh-copy-id $HOST)"; exit 1; }
  trap cleanup EXIT
  RSH="ssh -S $SOCK"
}
rsh() { ssh -S "$SOCK" "$HOST" "$@"; }
cleanup() {
  [ -n "${SOCK:-}" ] && ssh -S "$SOCK" -O exit "$HOST" >/dev/null 2>&1
  [ -n "${STAGE:-}" ] && rm -rf "$STAGE"
  true
}

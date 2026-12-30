#!/bin/bash
# Remote playlist launcher for the MK arcade.
#   play.sh <80s|90s|2000s|Disney|Kids> [shuffle|play]
# Thin wrapper around playctl.py, which handles both cases:
#   - Kodi already running -> switches playlist live over JSON-RPC
#   - at EmulationStation  -> cold-starts Kodi with the chosen playlist
exec python3 /userdata/system/scripts/playctl.py "${1:-90s}" "${2:-shuffle}"

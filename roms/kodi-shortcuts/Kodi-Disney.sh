#!/bin/bash
set -e
# Tell autoexec.py what to play
echo "shuffle:special://profile/playlists/music/PlaylistDisney.m3u" > /userdata/system/.kodi/userdata/play-on-start.txt
# Launch Kodi (pick the one that exists on your build)
if command -v kodi-standalone >/dev/null 2>&1; then
  kodi-standalone
elif command -v kodi >/dev/null 2>&1; then
  kodi
elif command -v kodilauncher >/dev/null 2>&1; then
  kodilauncher
else
  echo "No Kodi launcher found on PATH." >&2
  exit 1
fi

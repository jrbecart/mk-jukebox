#!/bin/bash
# Regenerate the Kodi music .m3u playlists from the music folders on the cabinet.
# Run this ON the Batocera machine (over SSH) whenever you add/remove songs.
#
#   ssh root@<cabinet-ip> 'bash -s' < scripts/generate-playlists.sh
#
# It does NOT touch any mp3 — it only rebuilds the .m3u index files.
set -e

MUSIC=/userdata/music
OUT=/userdata/system/.kodi/userdata/playlists/music
mkdir -p "$OUT"

gen() {  # gen <folder> <PlaylistName>
  local dir="$MUSIC/$1" name="$2"
  if [ -d "$dir" ]; then
    find "$dir" -type f -iname '*.mp3' | sort > "$OUT/$name.m3u"
    echo "  $name.m3u  <- $(wc -l < "$OUT/$name.m3u") tracks"
  else
    echo "  (skip $name: $dir not found)"
  fi
}

echo "Rebuilding playlists:"
gen 80s        Playlist80
gen 90s        Playlist90
gen 2000s      Playlist2000
gen Disney     PlaylistDisney
gen Kids       PlaylistKids

echo "Done. (If Kodi shows stale tags, wipe the music DB:"
echo "  rm /userdata/system/.kodi/userdata/Database/MyMusic*.db )"

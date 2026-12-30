#!/bin/bash
# Restore this backup onto a Batocera cabinet over SSH.
#
#   ./restore.sh <cabinet-ip> [--dry-run] [--no-reboot] [--post-only] [--allow-missing-secrets]
#
#   --dry-run    show what would change on the cabinet; change nothing
#   --no-reboot  restart EmulationStation instead of rebooting at the end
#   --post-only  only run the final step (enable Kodi add-ons)
#
# What it does:
#   1. stages a copy of the repo and puts the real secrets back from ./secrets.env
#   2. stops Kodi and EmulationStation (both rewrite their config files on exit)
#   3. pushes every item in tools/common.sh (MAP) -- never deletes anything
#   4. merges hostname / Wi-Fi / timezone into /boot/batocera-boot.conf
#   5. reboots, then starts Kodi once to enable the restored add-ons
set -euo pipefail
cd "$(dirname "$0")"
. tools/common.sh
IP=""; DRY=0; REBOOT=1; POST_ONLY=0; ALLOW_MISSING=0
for a in "$@"; do case "$a" in
  --dry-run) DRY=1;; --no-reboot) REBOOT=0;; --post-only) POST_ONLY=1;;
  --allow-missing-secrets) ALLOW_MISSING=1;;
  -*) echo "unknown option $a"; exit 1;; *) IP="$a";;
esac; done
[ -n "$IP" ] || { sed -n '4,10p' "$0"; exit 1; }

# ---- enable restored Kodi add-ons (needs Kodi running) ----------------------
post_step() {
  echo ">> enabling Kodi add-ons (starts Kodi once, then quits back to the menu)"
  rsh "pgrep -x kodi.bin >/dev/null || (nohup batocera-es-swissknife --kodi >/dev/null 2>&1 &)"
  rsh "python3 - ${KODI_ADDONS_TO_ENABLE[*]}" <<'PY'
import sys, re, json, time, base64, urllib.request
g = open("/userdata/system/.kodi/userdata/guisettings.xml").read()
def setting(i, d=""):
    m = re.search(r'id="%s"[^>]*>([^<]*)<' % re.escape(i), g); return m.group(1) if m else d
auth = base64.b64encode(f"{setting('services.webserverusername','kodi')}:{setting('services.webserverpassword')}".encode()).decode()
def rpc(method, params=None):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, **({"params": params} if params else {})}
    req = urllib.request.Request("http://localhost:8080/jsonrpc", json.dumps(body).encode(),
          {"Content-Type": "application/json", "Authorization": "Basic " + auth})
    return json.load(urllib.request.urlopen(req, timeout=8))
for _ in range(60):
    try: rpc("JSONRPC.Ping"); break
    except Exception: time.sleep(2)
else: sys.exit("   !! Kodi web server did not come up")
for a in sys.argv[1:]:
    rpc("Addons.SetAddonEnabled", {"addonid": a, "enabled": True})
    d = rpc("Addons.GetAddonDetails", {"addonid": a, "properties": ["enabled", "version"]})
    info = d.get("result", {}).get("addon", {})
    print(f"   {a:32} {'enabled ' + info.get('version','') if info.get('enabled') else 'NOT enabled: ' + str(d.get('error'))}")
rpc("Application.Quit")
PY
}

if [ "$POST_ONLY" = 1 ]; then open_ssh "$IP"; post_step; exit 0; fi

# ---- 1. stage + secrets ----------------------------------------------------
STAGE="$(mktemp -d)"; trap cleanup EXIT
for entry in "${MAP[@]}"; do cp -a --parents "${entry%%|*}" "$STAGE/" 2>/dev/null || true; done
cp -a --parents batocera/boot/batocera-boot.keys "$STAGE/" 2>/dev/null || true
echo ">> filling secrets from secrets.env"
if ! python3 tools/redact.py --fill "$STAGE"; then
  [ "$ALLOW_MISSING" = 1 ] || { echo "!! add them to secrets.env (NAME=value) or pass --allow-missing-secrets"; exit 1; }
fi

open_ssh "$IP"
echo ">> cabinet: $(rsh 'cat /usr/share/batocera/batocera.version') | $(rsh 'kodi --version 2>/dev/null | head -1')"
echo "   backup:  $(sed -n 's/^batocera: //p;s/^kodi: *//p' batocera/system-info.txt 2>/dev/null | paste -sd'|' | sed 's/|/ | /')"
echo "   (ProjectM is a compiled add-on: after a Kodi major-version change, reinstall it from the Kodi repo)"

# ---- 2. stop Kodi + ES -------------------------------------------------------
if [ "$DRY" = 0 ]; then
  echo ">> stopping Kodi and EmulationStation"
  rsh "killall kodi.bin 2>/dev/null; /etc/init.d/S31emulationstation stop >/dev/null 2>&1; sleep 2; true"
  rsh "chattr -i ${LOCKED_FILES[*]} 2>/dev/null; true"
fi

# ---- 3. push -------------------------------------------------------------------
echo ">> $([ $DRY = 1 ] && echo 'DRY RUN - would change:' || echo 'pushing:')"
total=0
for entry in "${MAP[@]}"; do
  repo="${entry%%|*}"; dev="${entry#*|}"; src="$STAGE/$repo"
  [ -e "$src" ] || { echo "   (not in backup) $repo"; continue; }
  parent="$(dirname "${dev%/}")"
  rpath="rsync"; [ "$DRY" = 0 ] && rpath="mkdir -p '$parent' && rsync"
  dryflag=(); [ "$DRY" = 1 ] && dryflag=(--dry-run)
  out="$(rsync -a --checksum --no-owner --no-group --itemize-changes "${dryflag[@]}" \
          "${RSYNC_EXCLUDES[@]}" -e "$RSH" --rsync-path="$rpath" \
          "$src" "$HOST:$dev" | grep -E '^[<>c]' || true)"
  n=$(printf '%s' "$out" | grep -c . || true); total=$((total + n))
  if [ "$n" -gt 0 ]; then
    echo "   $repo  ($n)"; printf '%s\n' "$out" | head -8 | sed 's/^/      /'
    [ "$n" -gt 8 ] && echo "      ..."
  fi
done
echo "   => $total file(s) $([ $DRY = 1 ] && echo 'would change' || echo 'updated')"

# ---- 4. boot settings -------------------------------------------------------
if [ -s "$STAGE/batocera/boot/batocera-boot.keys" ]; then
  echo ">> /boot/batocera-boot.conf"
  cur="$(rsh cat /boot/batocera-boot.conf)"; changes=()
  while IFS= read -r line; do
    k="${line%%=*}"
    [ "$(grep -E "^${k//./\\.}=" <<<"$cur" | head -1)" = "$line" ] || changes+=("$line")
  done < "$STAGE/batocera/boot/batocera-boot.keys"
  if [ ${#changes[@]} = 0 ]; then echo "   up to date"
  else
    for c in "${changes[@]}"; do echo "   ${c%%=*}"; done
    if [ "$DRY" = 0 ]; then
      rsh "mount -o remount,rw /boot"
      for c in "${changes[@]}"; do
        k="${c%%=*}"; v="${c#*=}"
        printf '%s\n%s\n' "$k" "$v" | rsh 'read -r k; read -r v; f=/boot/batocera-boot.conf
          grep -v "^${k//./\\.}=" "$f" > /tmp/bb.$$; printf "%s=%s\n" "$k" "$v" >> /tmp/bb.$$; cat /tmp/bb.$$ > "$f"; rm /tmp/bb.$$'
      done
      rsh "sync; mount -o remount,ro /boot"
    fi
  fi
fi

[ "$DRY" = 1 ] && { echo ">> dry run done - nothing was changed"; exit 0; }

rsh "chattr +i ${LOCKED_FILES[*]} 2>/dev/null; true"
rsh "chmod +x /userdata/system/scripts/* /userdata/system/services/playweb /userdata/system/custom.sh \
     /userdata/system/pro-custom.sh /userdata/roms/kodi-shortcuts/*.sh 2>/dev/null; true"

# ---- 5. reboot + enable add-ons ------------------------------------------------
if [ "$REBOOT" = 1 ]; then
  echo ">> rebooting the cabinet"
  rsh "(sleep 1; reboot) >/dev/null 2>&1 &" || true
  ssh -S "$SOCK" -O exit "$HOST" >/dev/null 2>&1 || true
  sleep 40
  for i in $(seq 1 30); do ping -c1 -W2 "$IP" >/dev/null 2>&1 && break; sleep 5; done
  sleep 20; open_ssh "$IP"; sleep 20   # let EmulationStation finish starting
else
  echo ">> restarting EmulationStation"
  rsh "/etc/init.d/S31emulationstation start >/dev/null 2>&1 &"; sleep 15
fi
post_step
echo ">> restore complete"

#!/bin/bash
# Make an update package for tablets that already run Permafrost. Run as root where build.sh ran:
#   make-update.sh <device> <system folder of the old version> <output .tar> [add-on .deb files to bring along]
set -euo pipefail; export LC_ALL=C
HERE=$(cd "$(dirname "$0")/.." && pwd); DEV=$1; OLD=$2; OUT=$3; shift 3; B=${BUILD_DIR:-/var/tmp/permafrost-build}; W=$B/update/permafrost-update; export TMPDIR=$B/tmp
VERSION=$(cat "$HERE/VERSION"); NEW=$B/root
rm -rf "${B:?}/update"; mkdir -p "$W/bin/device-$DEV" "$W/debs" "$W/addons" "$W/app"; chmod 777 "$W/debs"
cp -r "$HERE/app/py" "$W/app/"; cp -r "$HERE"/{overlay,overlay-image,devices,tools} "$W/"; cp "$HERE/addons/catalogue.json" "$W/addons/"; cp "$HERE/build/apply.sh" "$W/"; [ $# = 0 ] || cp "$@" "$W/addons/"
cp "$B"/frost-{test,desktop,midid,once} "$B/frost-keys.so" "$B/internal.kpart" "$W/bin/"; [ ! -d "$B/device-$DEV/ucm2" ] || cp -r "$B/device-$DEV/ucm2" "$W/bin/device-$DEV/"; echo "$VERSION" > "$W/VERSION"; echo "$DEV" > "$W/DEVICE"
q() { chroot "$1" dpkg-query -W -f '${Package}=${Version}\n' | grep -v '^permafrost-addon-' | sort; }
q "$OLD" > "$B/update/old"; q "$NEW" > "$B/update/new"
( cd "$W/debs"; comm -13 "$B/update/old" "$B/update/new" | xargs -r apt-get download >/dev/null )
: > "$W/remove"      # add-ons may need packages Permafrost itself no longer does, so nothing is taken away
[ "$(ls "$W/debs" | wc -l)" = "$(comm -13 "$B/update/old" "$B/update/new" | wc -l)" ] || { echo "some packages did not download"; exit 1; }
cat > $W/install.sh <<'X'
#!/bin/bash
# Install this update on the running Permafrost. Keeps your files, password, Wi-Fi and settings.
set -euo pipefail; export LC_ALL=C
[ "$(id -u)" = 0 ] || { echo "Run this with sudo"; exit 1; }
grep -q '^ID=permafrost' /etc/os-release || { echo "This is not Permafrost. Nothing was changed."; exit 1; }
cd "$(dirname "$0")"; [ "$(df --output=avail -m / | tail -1)" -gt 1500 ] || { echo "Not enough free space. Nothing was changed."; exit 1; }
sha256sum --quiet -c SHA256SUMS || { echo "The update did not copy over properly. Nothing was changed."; exit 1; }
export DEBIAN_FRONTEND=noninteractive
echo "1 of 3  Installing new software (the longest step)..."
software() { # some packages must be fully set up before others can start, so go over the list again until all are in
  [ -n "$(ls debs)" ] || return 0; local i; : > /var/log/permafrost-update.log
  for i in 1 2 3 4; do local ok=1; dpkg --force-confold --skip-same-version -i debs/*.deb >> /var/log/permafrost-update.log 2>&1 || ok=0; dpkg --configure -a >> /var/log/permafrost-update.log 2>&1 || ok=0; [ $ok = 0 ] || return 0; done; return 1; }
software || { tail -15 /var/log/permafrost-update.log; echo "STOPPED: software install failed"; exit 1; }
echo "2 of 3  Applying Permafrost $(cat VERSION)..."; ./apply.sh "$PWD" "$(cat DEVICE)" "$PWD/bin" "$(cat VERSION)" / >> /var/log/permafrost-update.log 2>&1 || { tail -15 /var/log/permafrost-update.log; echo "STOPPED: settings step failed"; exit 1; }
echo "3 of 3  Add-ons..."
# Shove, KO II Samples and FM-1 Firmware were part of Permafrost itself before 0.5
A=/usr/share/applications; if [ -e /usr/bin/frost-shove ]; then rm -f /usr/bin/frost-shove /usr/lib/permafrost/m-flasher /etc/udev/rules.d/70-m-flasher.rules $A/frost-shove.desktop $A/frost-ko2.desktop $A/frost-fm1.desktop; rm -rf /usr/share/doc/m-flasher; fi
if ls addons/*.deb >/dev/null 2>&1; then dpkg -i addons/*.deb >> /var/log/permafrost-update.log 2>&1 || { tail -15 /var/log/permafrost-update.log; echo "STOPPED: an add-on could not be installed"; exit 1; }; fi
for l in /home/frost/Desktop/*.desktop; do if [ -L "$l" ] && [ ! -e "$l" ]; then rm -f "$l"; fi; done
/usr/lib/permafrost/addons-changed
[ -z "$(dpkg --audit)" ] || { dpkg --audit; echo "STOPPED: some software is not fully installed"; exit 1; }
sync; echo "SUCCESS: Permafrost $(cat VERSION) is installed. Restart to use it."
X
chmod +x "$W/install.sh"; ( cd "$W"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 sha256sum > SHA256SUMS ); tar -C "$B/update" -cf "$OUT" permafrost-update
echo "packages: $(ls "$W/debs" | wc -l), add-ons: $(ls "$W"/addons/*.deb 2>/dev/null | wc -l)"; ls -la "$OUT"

#!/bin/bash
# Put Permafrost on a tablet or computer that already runs Debian 13 (trixie), on ARM or Intel/AMD.
#   ./install-on-debian.sh --check   say what would happen, change nothing
#   ./install-on-debian.sh           install
#   ./install-on-debian.sh --undo    go back to the desktop that was there before
# It keeps the system's kernel, drivers, network and accounts. It adds a user called "frost", who is signed in at start.
set -euo pipefail
stop() { echo; echo "STOPPED: $*"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd); S=/var/lib/permafrost; MODE=${1:-install}; ARCH=$(dpkg --print-architecture 2>/dev/null || true)
. /etc/os-release; [ "${VERSION_CODENAME:-}" = trixie ] || stop "this needs Debian 13 (trixie). This is ${PRETTY_NAME:-something else}."
case $ARCH in arm64|amd64) ;; *) stop "this only works on arm64 and amd64. This is ${ARCH:-unknown}.";; esac
DM=$(basename "$(readlink -f /etc/systemd/system/display-manager.service 2>/dev/null || true)")
NM=; if systemctl -q is-enabled NetworkManager 2>/dev/null; then NM=1; fi

if [ "$MODE" = --undo ]; then
  [ "$(id -u)" = 0 ] || exec sudo "$0" --undo
  [ -e $S/installed-on-debian ] || stop "Permafrost was not installed with this script here."
  systemctl -q disable permafrost.service permafrost-cover.service; systemctl -q --global disable frost-midid.service
  OLD=$(cat $S/previous-desktop 2>/dev/null || true); [ -z "$OLD" ] || systemctl -q enable "$OLD";
  systemctl -q set-default "$(cat $S/previous-target)"; echo "Permafrost no longer starts by itself. Restart to get the old desktop back."
  echo "The files and the user \"frost\" are still there. Remove the user and its files with: sudo deluser --remove-home frost"; exit 0
fi

echo "Permafrost $(cat "$HERE/VERSION") on ${PRETTY_NAME} ($ARCH)"; echo
echo "  - installs Permafrost's desktop and its packages, about 1.5 GB"
echo "  - adds a user called \"frost\", signed in at start, who picks a password the first time"
if [ -n "$DM" ]; then echo "  - $DM no longer starts by itself. --undo brings it back"; fi
if [ -n "$NM" ]; then echo "  - keeps NetworkManager for the network"; else echo "  - uses iwd for Wi-Fi"; fi
echo "  - leaves your kernel, drivers, files and other users alone"; echo
[ "$(df --output=avail -m / | tail -1)" -gt 3500 ] || stop "at least 3.5 GB of free space is needed."
if [ -e $S/icons-placed ] && [ ! -e $S/installed-on-debian ]; then stop "this already is a Permafrost image. Use its updates instead."; fi
if id frost >/dev/null 2>&1 && [ ! -e $S/installed-on-debian ]; then stop "there already is a user called \"frost\". Permafrost needs that name for itself."; fi
[ "$MODE" != --check ] || { echo "Ready to install."; exit 0; }
[ "$(id -u)" = 0 ] || exec sudo "$0" "$@"
if [ "$MODE" != --yes ]; then read -rp "Type YES to go ahead: " A; [ "$A" = YES ] || { echo "Nothing was changed."; exit 0; }; fi

export DEBIAN_FRONTEND=noninteractive; P=("$HERE/build/packages.sh")
echo "1 of 4  Installing packages..."; apt-get -qq update
"${P[@]}" "$HERE/build/packages.txt" | xargs apt-get install -y --no-install-recommends >/dev/null
[ -n "$NM" ] || apt-get install -y --no-install-recommends iwd iwgtk systemd-resolved >/dev/null
"${P[@]}" "$HERE/build/build-packages.txt" | xargs apt-get install -y --no-install-recommends >/dev/null
echo "2 of 4  Compiling Permafrost's programs..."; B=$(mktemp -d); trap 'rm -rf "${B:?}"' EXIT; "$HERE/build/compile.sh" "$B"
echo "3 of 4  Setting up..."; mkdir -p $S
if [ ! -e $S/installed-on-debian ]; then echo "$DM" > $S/previous-desktop; systemctl get-default > $S/previous-target; fi
groupadd -r -f netdev
id frost >/dev/null 2>&1 || { useradd -m -s /bin/bash frost; usermod -p '*' frost; }
usermod -aG sudo,audio,video,render,input,netdev frost
"$HERE/build/apply.sh" "$HERE" generic "$B" "$(cat "$HERE/VERSION")" /; touch $S/installed-on-debian $S/grown
echo "4 of 4  Making it start by itself..."; systemctl daemon-reload
[ -z "$DM" ] || systemctl -q disable "$DM"
systemctl -q enable permafrost.service; systemctl -q --global enable pipewire.socket pipewire-pulse.socket wireplumber.service; systemctl -q set-default graphical.target
[ -n "$NM" ] || systemctl -q enable iwd.service systemd-resolved.service
echo; echo "SUCCESS: restart to begin. Go back at any time with: $HERE/install-on-debian.sh --undo"

#!/bin/bash
# Get a Debian 13 machine ready to build Permafrost. Run as root. Add --rust to also build the FM-1 add-on.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this with sudo"; exit 1; }
. /etc/os-release; [ "${VERSION_CODENAME:-}" = trixie ] || { echo "This needs Debian 13 (trixie). This is ${PRETTY_NAME:-something else}."; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd); export DEBIAN_FRONTEND=noninteractive
apt-get -qq update; "$HERE/packages.sh" "$HERE/build-packages.txt" image | xargs apt-get install -y --no-install-recommends >/dev/null
[ "${1:-}" != --rust ] || apt-get install -y --no-install-recommends rustup make libc6-dev >/dev/null
echo "Ready to build."; [ "${1:-}" != --rust ] || echo "Now run as your ordinary user: rustup default stable"

#!/bin/bash
# Download the newest Nura image for one tablet family, check it, and unpack it. Prints the path of the raw image.
# usage: fetch-nura.sh <device folder> <folder to keep it in>
set -euo pipefail
. "$1/device.conf"; KEEP=$2; RELEASE=${NURA_RELEASE:-v26.12}; BASE=https://images.nura.eco/bpo/$RELEASE/${NURA:?}/console; mkdir -p "$KEEP"
newest() { curl -fsSL --retry 3 "$1" | grep -oE "href=\"$2\"" | sed 's/^href="//; s/"$//' | sort | tail -1; }
DAY=$(newest "$BASE/" '[0-9]{8}-[0-9]{4}/'); [ -n "$DAY" ] || { echo "No image found at $BASE. Nura removes old releases: try NURA_RELEASE=<newer release>" >&2; exit 1; }
F=$(newest "$BASE/$DAY" '[^"/]*\.img\.xz'); XZ="${KEEP:?}/${F:?}"; RAW="${XZ%.xz}"
if [ ! -s "$RAW" ]; then
  echo "Downloading $F from Nura..." >&2; curl -fsSL --retry 3 -o "$XZ.part" "$BASE/$DAY$F"
  WANT=$(curl -fsSL --retry 3 "$BASE/$DAY$F.sha256" | grep -oE '[0-9a-f]{64}' | head -1)
  [ "$(sha256sum "$XZ.part" | cut -d' ' -f1)" = "$WANT" ] || { echo "The download is damaged: $XZ.part. Delete that file and try again." >&2; exit 1; }
  xz -dc "$XZ.part" > "$RAW.part"; mv "$RAW.part" "$RAW"; : > "$XZ.part"          # empty it: the unpacked copy is enough
fi
echo "$RAW"

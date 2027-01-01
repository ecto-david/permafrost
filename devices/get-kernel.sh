#!/bin/bash
# Take the kernel, drivers and firmware for one tablet family out of a Nura image. The image is only read.
# usage: get-kernel.sh <device folder> <raw Nura image> <output folder>
set -euo pipefail; shopt -s nullglob
. "$1/device.conf"; IMG=$(realpath "$2"); OUT=$(realpath -m "$3"); M=$(mktemp -d); mkdir -p "$M/b" "$M/r"
trap 'umount "$M/b" "$M/r" 2>/dev/null || true; rmdir "$M/b" "$M/r" "$M"' EXIT
part() { python3 -I - "$IMG" "$1" <<'PY'
import struct, sys
f = open(sys.argv[1], "rb"); f.seek(512)
if f.read(8) != b"EFI PART": sys.exit("This is not a raw disk image. Unpack it first (xz -d).")
f.seek(1024 + 128 * (int(sys.argv[2]) - 1) + 32); a, b = struct.unpack("<QQ", f.read(16)); print(a * 512, (b - a + 1) * 512)
PY
}
# Nura's layout on these devices: 1 start-up package, 2 /boot, 3 the system
read -r o s < <(part 2); mount -o ro,loop,offset=$o,sizelimit=$s "$IMG" "$M/b"
read -r o s < <(part 3); mount -o ro,noload,loop,offset=$o,sizelimit=$s "$IMG" "$M/r"
[ -e "$M/b/vmlinuz" ] || { echo "No kernel where it was expected. Nura may have changed its layout. The start folder holds:"; ls "$M/b"; exit 1; }
rm -rf "${OUT:?}"; mkdir -p "$OUT/dtbs" "$OUT/firmware" "$OUT/modules" "$OUT/ucm2"
cp "$M/b/vmlinuz" "$OUT/"
for f in config System.map; do F=("$M/b/$f" "$M/b/$f"-*); for x in "${F[@]}"; do if [ -e "$x" ]; then cp "$x" "$OUT/$f"; fi; done; [ -e "$OUT/$f" ] || echo "(no $f in this image)"; done
read -ra PATTERNS <<< "$DTBS"; T=(); for p in "${PATTERNS[@]}"; do T+=("$M"/b/$p); done
[ ${#T[@]} -gt 0 ] || { echo "No device trees match $DTBS. The start folder holds:"; ls "$M/b"; exit 1; }
cp "${T[@]}" "$OUT/dtbs/"
cp -a "$M"/r/usr/lib/modules/* "$OUT/modules/"
( cd "$M/r/usr/lib/firmware"; tar --exclude='./regulatory.db*' -cf - . ) | tar -C "$OUT/firmware" -xf -      # Debian has its own regulatory.db
# Nura keeps some files in a folder only its own start-up system knows. Put them where every kernel looks
if [ -d "$OUT/firmware/postmarketos" ]; then cp -a "$OUT/firmware/postmarketos/." "$OUT/firmware/"; rm -rf "${OUT:?}/firmware/postmarketos"; fi
# what it was made from, for the source code that belongs to it
awk -v RS= '/(^|\n)P:linux-(postmarketos|nura|firmware)/' "$M/r/lib/apk/db/installed" 2>/dev/null | grep -E '^[PVLUc]:' | sed 's/^P:/\nPackage: /; s/^V:/Version: /; s/^L:/Licence: /; s/^U:/Home: /; s/^c:/Recipe: /' > "$OUT/kernel.txt" || true
U="$M/r/usr/share/alsa/ucm2"; if [ -d "$U" ]; then ( cd "$U"; for p in ${UCM:-}; do cp -a --parents "$p" "$OUT/ucm2/"; done ); fi
ls "$OUT/modules" > "$OUT/version"; [ "$(wc -l < "$OUT/version")" = 1 ] || { echo "Expected one kernel version, found:"; cat "$OUT/version"; exit 1; }
du -sh "$OUT"; echo "kernel $(cat "$OUT/version"), ${#T[@]} device trees, $(find "$OUT/ucm2" -type f | wc -l) sound profile files, $(find "$OUT/firmware" -type f | wc -l) firmware files"

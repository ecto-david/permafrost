#!/bin/bash
# check-image.sh <image>: look inside a finished image before it is shared. Run as root on Debian. Needs room for a copy
# of the system next to the image, and removes it again. Does not change the image.
set -uo pipefail; IMG=$1; HERE=$(cd "$(dirname "$0")/.." && pwd); bad=0
t() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
part() { cgpt show -i "$1" "-$2" "$IMG" 2>/dev/null; }
T=$(mktemp -d -p "$(dirname "$IMG")"); mkdir "$T/r"; trap 'umount "$T/r" 2>/dev/null; rm -rf "${T:?}"' EXIT
K=$(part 1 b) KS=$(part 1 s) R=$(part 2 b) RS=$(part 2 s)
t "partition table" 'cgpt show "$IMG" 2>&1 | grep "Pri GPT table" >/dev/null && ! cgpt show "$IMG" 2>&1 | grep -i invalid >/dev/null'
t "start-up partition is a ChromeOS kernel, may be tried and counts as good" '[ "$(part 1 t)" = FE3A2A5D-4F32-41A7-B725-ACCC3285A309 ] && [ "$(part 1 S)" = 1 ] && [ "$(part 1 P)" -gt 0 ]'
dd if="$IMG" of="$T/k" bs=512 skip="$K" count="$KS" status=none
t "start-up package is signed and whole" 'futility vbutil_kernel --verify "$T/k" > "$T/v" 2>&1'
UU=$(part 2 u | tr A-Z a-z); t "start-up package points at the system in this image" 'grep -qi "root=PARTUUID=$UU" "$T/v"'
t "system has no errors" 'dd if="$IMG" of="$T/fs" bs=1M skip=$((R / 2048)) count=$((RS / 2048)) status=none && e2fsck -fn "$T/fs" >/dev/null 2>&1'
mount -o ro,loop "$T/fs" "$T/r" || { echo "FAIL system cannot be opened"; exit 1; }; S=$T/r; D=$S/usr/share/doc/permafrost
. "$S/etc/permafrost/device.conf" 2>/dev/null; V=$(ls "$S/usr/lib/modules")
t "no passwords, keys or machine identity" '! awk -F: "\$2 ~ /^\\$/" "$S/etc/shadow" | grep . >/dev/null && [ ! -e "$S/home/frost/.ssh" ] && ! ls "$S"/etc/ssh/ssh_host_* >/dev/null 2>&1 && [ ! -s "$S/etc/machine-id" ]'
t "remote sign-in is off" '! ls "$S"/etc/systemd/system/*/ssh.s* "$S"/etc/systemd/system/sshd.service >/dev/null 2>&1'
t "only firmware that may be passed on" '"$HERE/build/firmware-check.py" "$S/usr/lib/firmware" "$D/linux-firmware/WHENCE"'
t "licences and lists are inside" '[ -s "$D/packages.txt" ] && [ -s "$D/LICENSE" ] && [ -s "$D/kernel.txt" ] && [ "$(ls "$D/linux-firmware/LICENSES" | wc -l)" -gt 100 ]'
lsinitramfs "$S/boot/initrd.img-$V" > "$T/start" 2>/dev/null
t "start-up system can reach a USB stick" 'grep -q "usb-storage.ko" "$T/start" && grep -q "uas.ko" "$T/start"'
t "screen drivers are there" '[ -n "$(find "$S/usr/lib/modules/$V" -name "panel-*.ko*" | head -1)" ] || grep -q panel "$S/usr/lib/modules/$V/modules.builtin"'
t "starts into the desktop" '[ -L "$S/etc/systemd/system/graphical.target.wants/permafrost.service" ] && [ -x "$S/usr/bin/frost-midid" ] && [ -s "$S/usr/share/permafrost/internal.kpart" ]'
echo "$(basename "$IMG"): ${NAME:-?}, kernel $V, start-up package $(( $(stat -c %s "$S/usr/share/permafrost/internal.kpart") / 1048576 )) of $((KS / 2048)) MB"; [ $bad = 0 ] && echo "all checks passed" || { echo "$bad failed"; exit 1; }

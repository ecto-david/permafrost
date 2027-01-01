#!/bin/bash
# Build a Permafrost image for a USB stick. Run as root on Debian 13 for ARM (a computer, a virtual machine, or GitHub Actions).
#   build.sh [options]
#     --device NAME      a folder in devices/ that has an image (default: kukui)
#     --nura FILE        a raw Nura image you already have; otherwise the newest one is downloaded
#     --addons "A B"     put these add-ons in the image, or "all"
#     --ssh-key FILE     allow remote sign-in with this public key; otherwise remote sign-in is off
#     --shareable        leave out firmware that may not be passed on. Use it for images you give to others
#     --out FILE         where the image goes (default: permafrost-VERSION-DEVICE.img in the current folder)
#     --steps "..."      only some of: kernel app addons base system image
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd); VERSION=$(cat "$HERE/VERSION"); DEV=kukui NURA_IMG= ADDONS= KEY= OUT= SHARE= STEPS="kernel app addons base system image"
usage() { sed -n '2,/^set /{/^set /d;s/^# \{0,1\}//;p;}' "$0"; }
while [ $# -gt 0 ]; do case $1 in
  --device) DEV=$2; shift 2;; --nura) NURA_IMG=$2; shift 2;; --addons) ADDONS=$2; shift 2;; --ssh-key) KEY=$2; shift 2;; --out) OUT=$2; shift 2;; --shareable) SHARE=1; shift;; --steps) STEPS=$2; shift 2;;
  -h|--help) usage; exit 0;; *) echo "Unknown option: $1"; usage; exit 2;; esac; done
[ "$(id -u)" = 0 ] || { echo "Run this with sudo"; exit 1; }
[ "$(dpkg --print-architecture)" = arm64 ] || { echo "Images can only be built on an ARM (arm64) Debian. docs/INSTALL.md shows three ways to get one, also without owning an ARM computer."; exit 1; }
case $DEV in *[!a-z0-9-]*|"") echo "That is not a device name: $DEV"; exit 1;; esac
[ -r "$HERE/devices/$DEV/device.conf" ] || { echo "There is no device called $DEV. Choose from:"; ls -d "$HERE"/devices/*/ | xargs -n1 basename; exit 1; }
. "$HERE/devices/$DEV/device.conf"; [ "$BOOT" = depthcharge ] || { echo "No images are made for $DEV. Use install-on-debian.sh instead."; exit 1; }
OUT=${OUT:-$PWD/permafrost-$VERSION-$DEV.img}; B=${BUILD_DIR:-/var/tmp/permafrost-build}; mkdir -p "$B"; B=$(cd "$B" && pwd); R=$B/root; K=$B/device-$DEV
export TMPDIR=$B/tmp; mkdir -p -m1777 "$TMPDIR"; export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(date +%s)}
want() { [[ " $STEPS " == *" $1 "* ]]; }; say() { echo; echo "== $*"; }
ROOT_AT=$((8192 + KPART_SECTORS))

if want kernel; then say "Kernel, drivers and firmware for $NAME"
  [ -n "$NURA_IMG" ] || NURA_IMG=$("$HERE/devices/fetch-nura.sh" "$HERE/devices/$DEV" "$B/nura"); "$HERE/devices/get-kernel.sh" "$HERE/devices/$DEV" "$NURA_IMG" "$K"; fi
if want app; then say "Permafrost's own programs"; "$HERE/build/compile.sh" "$B"; fi
[ "$ADDONS" != all ] || ADDONS="shove ko2-samples fm1-firmware"
if want addons && [ -n "$ADDONS" ]; then say "Add-ons: $ADDONS"; rm -rf "${B:?}/addons"; for a in $ADDONS; do "$HERE/tools/permafrost-addon" pack "$HERE/addons/$a" "$B/addons"; done; fi
if want base; then say "Debian 13 packages"
  rm -f "${B:?}/base.tar"
  mmdebstrap --quiet --variant=minbase --architectures=arm64 --include="$( { "$HERE/build/packages.sh" "$HERE/build/packages.txt" image; printf '%s\n' ${PACKAGES:-}; } | grep . | paste -sd,)" \
    --aptopt='APT::Install-Recommends "false"' \
    --dpkgopt='path-exclude=/usr/share/man/*' --dpkgopt='path-exclude=/usr/share/doc/*' --dpkgopt='path-include=/usr/share/doc/*/copyright' \
    --dpkgopt='path-exclude=/usr/share/locale/*' trixie "$B/base.tar"; fi

if want system; then say "Putting the system together"
  V=$(cat "$K/version"); rm -rf "${R:?}"; mkdir -p "$R"; tar -C "$R" -xpf "$B/base.tar"
  mkdir -p "$R/usr/lib/modules" "$R/usr/lib/firmware"; cp -a "$K/modules/." "$R/usr/lib/modules/"; cp -a "$K/firmware/." "$R/usr/lib/firmware/"
  for f in config System.map; do if [ -e "$K/$f" ]; then cp "$K/$f" "$R/boot/$f-$V"; fi; done
  L=$HERE/licenses/linux-firmware; if [ -n "$SHARE" ]; then "$HERE/build/firmware-check.py" "$R/usr/lib/firmware" "$L/WHENCE" --remove; fi
  # one ordinary user, no passwords anywhere: the first start asks for one
  chroot "$R" groupadd -r -f netdev
  chroot "$R" useradd -m -s /bin/bash -G sudo,audio,video,render,input,netdev,adm,systemd-journal frost
  chroot "$R" usermod -p '*' frost; chroot "$R" usermod -p '*' root
  "$HERE/build/apply.sh" "$HERE" "$DEV" "$B" "$VERSION" "$R"
  if [ -n "$KEY" ]; then install -d -m700 "$R/home/frost/.ssh"; install -m600 "$KEY" "$R/home/frost/.ssh/authorized_keys"; chroot "$R" chown -R frost:frost /home/frost/.ssh; chroot "$R" systemctl -q enable ssh.service
  else chroot "$R" systemctl -q disable ssh.service ssh.socket; fi
  D=$R/usr/share/doc/permafrost; mkdir -p "$D"; cp "$HERE/LICENSE" "$HERE/NOTICE.md" "$K/kernel.txt" "$D/"; cp -r --no-preserve=ownership "$L" "$D/"
  chroot "$R" dpkg-query -W -f '${Package} ${Version} ${Architecture} (source: ${source:Package} ${source:Version})\n' > "$D/packages.txt"
  echo permafrost > "$R/etc/hostname"; printf '127.0.0.1 localhost\n127.0.1.1 permafrost\n' > "$R/etc/hosts"
  echo '# The kernel mounts the system itself. The internal drive is deliberately not listed.' > "$R/etc/fstab"
  ln -sf ../run/systemd/resolve/stub-resolv.conf "$R/etc/resolv.conf"; mkdir -p "$R/var/log/journal"
  rm -f "${R:?}"/etc/ssh/ssh_host_*; : > "$R/etc/machine-id"; rm -f "${R:?}/var/lib/dbus/machine-id"
  chroot "$R" systemctl -q enable permafrost.service permafrost-grow.service permafrost-hostkeys.service iwd.service systemd-resolved.service systemd-timesyncd.service
  chroot "$R" systemctl -q --global enable pipewire.socket pipewire-pulse.socket wireplumber.service
  chroot "$R" systemctl -q set-default graphical.target
  chroot "$R" systemctl -q mask getty@tty1.service systemd-networkd.service apt-daily.timer apt-daily-upgrade.timer dpkg-db-backup.timer e2scrub_all.timer
  if [ -n "$ADDONS" ]; then
    mkdir -p "$R/run/addons"; cp "$B"/addons/*.deb "$R/run/addons/"; mount -t proc proc "$R/proc"; trap 'umount "$R/proc" 2>/dev/null || true' EXIT
    # what the add-ons need comes from the internet, with this machine's name lookup
    cp --remove-destination /etc/resolv.conf "$R/etc/resolv.conf"; chroot "$R" apt-get -qq update
    chroot "$R" sh -c 'DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends /run/addons/*.deb' > "$B/addons.log" 2>&1 || { tail -20 "$B/addons.log"; exit 1; }
    chroot "$R" apt-get clean; rm -rf "${R:?}"/var/lib/apt/lists/*; umount "$R/proc"; trap - EXIT; rm -rf "${R:?}/run/addons"; ln -sf ../run/systemd/resolve/stub-resolv.conf "$R/etc/resolv.conf"; fi
  # startup stage: only what is needed to reach a USB stick
  # without the kernel's settings nothing says which packing it can open. Every one can open gzip
  PACK=gzip; if [ -e "$K/config" ]; then PACK=zstd; fi      # update-initramfs itself goes back to gzip if the settings say no to zstd
  sed -i "s/^MODULES=.*/MODULES=list/; s/^COMPRESS=.*/COMPRESS=$PACK/" "$R/etc/initramfs-tools/initramfs.conf"
  printf '%s\n' usb-storage uas ${START_MODULES:-} > "$R/etc/initramfs-tools/modules"
  mount -t proc proc "$R/proc"; trap 'umount "$R/proc" 2>/dev/null || true' EXIT
  chroot "$R" depmod "$V"; chroot "$R" update-initramfs -c -k "$V"; umount "$R/proc"; trap - EXIT
  # a second startup package for the built-in drive, used by install-internal
  mkdepthcharge -A arm64 --format fit -C lzma -n "Permafrost $VERSION" -c "root=PARTUUID=$INTERNAL_ROOT rootwait rw console=tty1 loglevel=4${CMDLINE:+ $CMDLINE}" -o "$B/internal.kpart" -d "$K/vmlinuz" -i "$R/boot/initrd.img-$V" -b "$K"/dtbs/*.dtb
  install -m644 "$B/internal.kpart" "$R/usr/share/permafrost/internal.kpart"
  # the library and hardware lists are already built above, so the first start need not rebuild them
  touch "$R/etc/.updated" "$R/var/.updated"; du -sh --exclude=proc "$R"; fi

if want image; then say "The image"
  V=$(cat "$K/version"); PU=$(cat /proc/sys/kernel/random/uuid)
  mkdepthcharge -A arm64 --format fit -C lzma -n "Permafrost $VERSION" -c "root=PARTUUID=$PU rootwait rw console=tty1 loglevel=4${CMDLINE:+ $CMDLINE}" -o "$B/permafrost.kpart" -d "$K/vmlinuz" -i "$R/boot/initrd.img-$V" -b "$K"/dtbs/*.dtb
  KS=$(stat -c %s "$B/permafrost.kpart"); [ "$KS" -le $((KPART_SECTORS * 512)) ] || { echo "The startup package is too big for this device: $KS bytes"; exit 1; }
  MB=$(( $(du -sm "$R" | cut -f1) * 12 / 10 + 200 )); rm -f "${B:?}/root.ext4"; truncate -s ${MB}M "$B/root.ext4"
  mke2fs -q -t ext4 -L permafrost -d "$R" "$B/root.ext4"
  T=$B/out.img; rm -f "${T:?}"; truncate -s $((ROOT_AT / 2048 + MB + 1))M "$T"
  # Google's own partition tool, so the table is exactly what the boot program expects
  cgpt create "$T"; cgpt boot -p "$T" >/dev/null
  cgpt add -i 1 -b 8192 -s "$KPART_SECTORS" -t kernel -l permafrost_kernel -P 10 -T 5 -S 1 "$T"
  cgpt add -i 2 -b $ROOT_AT -s $((MB * 2048)) -t 0FC63DAF-8483-4772-8E79-3D69D8477DE4 -u "$PU" -l permafrost_root "$T"
  dd if="$B/permafrost.kpart" of="$T" bs=1M seek=4 conv=notrunc status=none; dd if="$B/root.ext4" of="$T" bs=1M seek=$((ROOT_AT / 2048)) conv=notrunc,sparse status=none
  rm -f "${B:?}/root.ext4"; mv "$T" "$OUT"; (cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" | tee "$(basename "$OUT").sha256"); ls -la "$OUT"
  [ "$STATUS" = tested ] || echo "Nobody has reported yet that this starts on $NAME. Please tell us: https://github.com/ecto-david/permafrost/issues"; fi

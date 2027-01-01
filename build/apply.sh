#!/bin/bash
# Put Permafrost's own settings and apps onto a system. Used for new images and for updates, so both end up the same.
#   apply.sh <project folder> <device> <folder with compiled programs> <version> <system root, / for the running one>
set -euo pipefail
HERE=$1; DEV=$2; BIN=$3; VERSION=$4; R=${5%/}; K=$BIN/device-$DEV; D=$HERE/devices/$DEV
in_() { if [ -n "$R" ]; then chroot "$R" "$@"; else "$@"; fi; }
. "$D/device.conf"
cp -r --no-preserve=ownership --remove-destination "$HERE/overlay/." "$R/"
# settings that only belong on a tablet that is Permafrost from top to bottom
if [ "$BOOT" != none ]; then cp -r --no-preserve=ownership --remove-destination "$HERE/overlay-image/." "$R/"; else rm -f "$R/usr/share/applications/frost-install.desktop"; fi
chmod 755 "$R"/usr/lib/permafrost/* "$R/usr/lib/systemd/system-shutdown/permafrost-cover"
install -Dm644 "$D/device.conf" "$R/etc/permafrost/device.conf"; L=$R/etc/permafrost/local.conf
[ -e "$L" ] || printf '# Your own settings for this tablet, such as ROTATE=90 or SCALE=1.5. They win over device.conf, and updates leave this file alone.\n' > "$L"
printf '. /etc/permafrost/local.conf\n' >> "$R/etc/permafrost/device.conf"
if [ -e "$D/60-keyboard.hwdb" ]; then install -Dm644 "$D/60-keyboard.hwdb" "$R/etc/udev/hwdb.d/60-keyboard.hwdb"; in_ systemd-hwdb update; fi
if [ -d "$K/ucm2" ]; then cp -r --no-preserve=ownership "$K/ucm2/." "$R/usr/share/alsa/ucm2/"; fi
chmod 440 "$R/etc/sudoers.d/permafrost"; in_ visudo -cq
install -m755 "$BIN/frost-test" "$BIN/frost-desktop" "$BIN/frost-midid" "$HERE/tools/permafrost-addon" "$HERE/tools/permafrost-check" "$R/usr/bin/"; install -m644 "$BIN/frost-keys.so" "$R/usr/lib/permafrost/frost-keys.so"; install -m755 "$BIN/frost-once" "$R/usr/lib/permafrost/once"
if [ -z "$R" ]; then udevadm control --reload || true; fi
rm -rf "$R/usr/lib/permafrost/py"; cp -r --no-preserve=ownership "$HERE/app/py" "$R/usr/lib/permafrost/py"; in_ python3 -m compileall -q /usr/lib/permafrost/py
in_ systemctl -q --global enable frost-midid.service
in_ systemctl -q enable permafrost-cover.service
mkdir -p "$R/usr/share/permafrost"; install -m644 "$HERE/addons/catalogue.json" "$R/usr/share/permafrost/catalogue.json"; if [ -z "$R" ] && [ -e "$BIN/internal.kpart" ]; then install -m644 "$BIN/internal.kpart" /usr/share/permafrost/internal.kpart; fi
ln -sf ../fonts/opentype/inter/Inter-Medium.otf "$R/usr/share/permafrost/font.ttf"
if in_ sh -c "command -v gtk-update-icon-cache" >/dev/null; then in_ gtk-update-icon-cache -qf /usr/share/icons/hicolor; else rm -f "$R/usr/share/icons/hicolor/icon-theme.cache"; fi
# app list: plain names, matching icons, no clutter (hidden apps still open their files)
A=$R/usr/share/applications; L=$R/usr/local/share/applications; mkdir -p "$L"
{ grep -lsx "X-Permafrost=1" "$L"/*.desktop || true; } | tr '\n' '\0' | xargs -0r rm -f --          # only the ones made here; your own stay
app() { [ -e "$A/$1" ] || return 0; sed -e "/^Name\[/d" -e "0,/^Name=/s/^Name=.*/Name=$2/" -e "/^\[Desktop Entry\]/a X-Permafrost=1" "$A/$1" > "$L/$1"; if [ -n "${3:-}" ]; then sed -i "s/^Icon=.*/Icon=$3/" "$L/$1"; fi; }
app pcmanfm.desktop Files permafrost-files; app foot.desktop Terminal; app org.xfce.mousepad.desktop "Text editor"; app chromium.desktop "Web browser"
app iwgtk.desktop "Wi-Fi settings" permafrost-wifi; app org.pulseaudio.pavucontrol.desktop "Sound settings" permafrost-sound; app xarchiver.desktop "Zip files"
for h in footclient foot-server pcmanfm-desktop-pref org.xfce.mousepad-settings imv imv-dir org.freedesktop.Xwayland gtklock x11-utils xterm; do
  if [ -e "$A/$h.desktop" ]; then sed -e '/^NoDisplay=/d' -e '/^\[Desktop Entry\]/a NoDisplay=true\nX-Permafrost=1' "$A/$h.desktop" > "$L/$h.desktop"; fi
done
# the user's folders; the starting desktop icons are only placed once
in_ install -d -o frost -g frost /home/frost/{Documents,Downloads,Music,Pictures,.config,.config/libfm}
H=$R/home/frost
[ -e "$H/.config/libfm/libfm.conf" ] || printf '[config]\nterminal=foot\n' > "$H/.config/libfm/libfm.conf"
P=$R/var/lib/permafrost; mkdir -p "$P"
if [ -d "$H/Desktop" ]; then [ -e "$P/icons-placed" ] || printf '%s\n' pcmanfm chromium foot org.xfce.mousepad frost-test iwgtk > "$P/icons-placed"; else mkdir "$H/Desktop"; : > "$P/icons-placed"; fi
# each app's icon is placed once, so one the user has removed stays removed
for d in pcmanfm chromium foot org.xfce.mousepad frost-test iwgtk frost-midi-brain permafrost-addons; do
  [ -e "$A/$d.desktop" ] || continue
  grep -qx "$d" "$P/icons-placed" || { ln -sfn "/usr/share/applications/$d.desktop" "$H/Desktop/$d.desktop"; echo "$d" >> "$P/icons-placed"; }
done
"$R/usr/lib/permafrost/addons-changed" "$R"          # the taskbar menu, with the add-ons that are installed
in_ chown -hR frost:frost /home/frost/Desktop /home/frost/.config/libfm
echo "$VERSION" > "$R/etc/permafrost/version"
if [ "$BOOT" != none ]; then printf 'PRETTY_NAME="Permafrost %s"\nNAME="Permafrost"\nVERSION_ID="%s"\nID=permafrost\nID_LIKE=debian\n' "$VERSION" "$VERSION" > "$R/etc/os-release.new"; rm -f "$R/etc/os-release"; mv "$R/etc/os-release.new" "$R/etc/os-release"; fi
# on a running system, show the new taskbar right away. It has to stay in the desktop's own session, or its Power menu would be refused
if [ -z "$R" ] && P=$(pgrep -xo waybar); then
  mapfile -d '' -t E < "/proc/$P/environ"; C=/sys/fs/cgroup$(sed -n 's/^0:://p' "/proc/$P/cgroup"); kill "$P"; sleep 1
  ( echo $BASHPID > "$C/cgroup.procs"; exec runuser -u frost -- env -i "${E[@]}" setsid -f waybar < /dev/null > /dev/null 2>&1 ) || true
fi

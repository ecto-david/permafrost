#!/bin/bash
# build.sh <output folder>: build M-Flasher (MIT), the part that reads and writes the FM-1.
# It is the 0.13.0 release, unchanged, talking to USB directly because tablet kernels often have no "sg" driver.
# Needs: git, a C compiler and Rust (sudo apt install rustup, then: rustup default stable)
set -euo pipefail
OUT=$1; V=v0.13.0; COMMIT=018e3de02f7395f576a5b49f183102e045d09535; SRC=${M_FLASHER_SRC:-${XDG_CACHE_HOME:-$HOME/.cache}/permafrost/m-flasher}
[ -d "$SRC" ] || { mkdir -p "$(dirname "$SRC")"; git clone -q --branch $V --depth 1 https://github.com/tidelands/m-flasher "$SRC"; }
[ "$(git -C "$SRC" rev-parse HEAD)" = $COMMIT ] && [ -z "$(git -C "$SRC" status --porcelain)" ] || { echo "M-Flasher's source in $SRC is not the expected release"; exit 1; }
( cd "$SRC"; cargo build --release --locked --features usb -j "${JOBS:-3}" ); install -m755 "$SRC/target/release/m-flasher" "$OUT/m-flasher"
{ echo "M-Flasher $V, https://github.com/tidelands/m-flasher, commit $COMMIT, built unchanged with its \"usb\" option."; echo; cat "$SRC/LICENSE"; echo; cat "$SRC/data/NOTICE.md"; echo
  echo "It includes libusb (LGPL 2.1 or later, https://libusb.info), whose source comes with the libusb1-sys package, and these Rust packages, each under its own licence (sources at https://crates.io):"
  ( cd "$SRC"; cargo tree --locked --features usb -e normal --prefix none -f '{p}, {l}' | sed 's/ (\*)$//; s/ (proc-macro)//' | grep -v "^m-flasher " | sort -u ); } > "$OUT/m-flasher.txt"

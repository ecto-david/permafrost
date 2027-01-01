#!/bin/bash
# compile.sh <output folder>: compile Permafrost's own programs for this kind of processor
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd); mkdir -p "$1"; O=$(cd "$1" && pwd); T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT
P=$HERE/app/protocols/wlr-foreign-toplevel-management-unstable-v1.xml; C="-O2 -Wall -Wextra"; cd "$HERE/app"
lib() { pkg-config --cflags --libs "$@"; }
wayland-scanner client-header "$P" "$T/toplevel-client.h"; wayland-scanner private-code "$P" "$T/toplevel.c"
cc $C -o "$O/frost-test" frost-test.c $(lib sdl3 sdl3-ttf alsa) -lm -lpthread & A=$!
cc $C -o "$O/frost-desktop" frost-desktop.c $(lib gtk+-3.0 gtk-layer-shell-0 gio-unix-2.0) & B=$!
cc $C -I"$T" -o "$O/frost-once" frost-once.c "$T/toplevel.c" $(lib wayland-client)
cc $C -shared -fPIC -Igtklock -o "$O/frost-keys.so" frost-keys.c $(lib gtk+-3.0 gmodule-export-2.0 gtk-session-lock-0)
g++ -std=c++17 $C -Wno-missing-field-initializers -Wno-misleading-indentation -DLINK_PLATFORM_LINUX=1 -o "$O/frost-midid" frost-midid.cpp -lasound -lpthread -latomic
wait $A; wait $B; strip "$O"/frost-{test,desktop,once,midid} "$O/frost-keys.so"; echo "Compiled Permafrost's programs into $O"

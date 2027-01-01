#!/bin/bash
# build.sh <output folder>: compile Shove.
# Needs: g++ pkg-config libsdl3-dev libsdl3-ttf-dev libasound2-dev ableton-link-dev libasio-dev nlohmann-json3-dev
set -euo pipefail
g++ -std=c++17 -O2 -Wall -Wextra -Wno-missing-field-initializers -Wno-misleading-indentation -DLINK_PLATFORM_LINUX=1 \
  -o "$1/frost-shove" frost-shove.cpp $(pkg-config --cflags --libs sdl3 sdl3-ttf alsa) -lpthread -latomic
strip "$1/frost-shove"; cp -r ableton-live "$1/"

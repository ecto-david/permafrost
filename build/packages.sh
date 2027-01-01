#!/bin/bash
# packages.sh <list> [image]: print the package names in a list, with or without the [image] lines
sed -e 's/#.*//' "$1" | if [ "${2:-}" = image ]; then sed 's/^\[image\]//'; else grep -v '^\[image\]'; fi | tr -s ' \n' '\n\n' | grep .

#!/bin/bash
# Each app must open only once: quick double taps, tapping again while open, and opening again after closing. Runs on the desktop test machine.
A=/usr/share/applications; ok=0; bad=0; t() { if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1: wanted $2, got $3"; fi; }
tap() { sh -c "exec setsid -f $(sed -n 's/^Exec=//p' $A/frost-$1.desktop)" </dev/null >/dev/null 2>&1; }
n() { pgrep -fc "^[^ ]*$1"; }
go() { d=$1; m=$2; tap $d; tap $d; sleep .3; tap $d; sleep ${W:-9}; t "$d: three quick taps open one" 1 "$(n "$m")"; tap $d; sleep 1.5; t "$d: tapping again opens no other" 1 "$(n "$m")"
  pkill -f "^[^ ]*$m"; sleep 1.5; t "$d: closed" 0 "$(n "$m")"; tap $d; sleep ${W:-9}; t "$d: opens again after closing" 1 "$(n "$m")"; }
go midi-brain "python3 .*midi_brain.py"; go ko2 "python3 .*ko2.py"; go fm1 "python3 .*fm1.py"; W=5 go shove "frost-shove"; W=5 go test "frost-test"
W=3 go install "foot --app-id frost-install"
echo "$ok passed, $bad failed"

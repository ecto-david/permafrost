#!/bin/bash
# Copy an update to a tablet over Wi-Fi and install it. The image must have been built with --ssh-key.
#   send-update.sh <update .tar> <tablet address> [private key file]
set -u
[ $# -ge 2 ] || { sed -n '2,3s/^# *//p' "$0"; exit 2; }
O=(-o ConnectTimeout=8 -o StrictHostKeyChecking=accept-new); [ $# -lt 3 ] || O+=(-i "$3" -o IdentitiesOnly=yes)
echo "Copying the update to the tablet..."
ssh "${O[@]}" "frost@$2" 'rm -rf ~/permafrost-update; tar -C ~ -xf - && sync' < "$1" || { echo "STOPPED: could not reach the tablet. Is it awake? Nothing was changed."; exit 1; }
echo; echo "Type the password you chose ON THE TABLET. Nothing shows as you type."
ssh -t "${O[@]}" "frost@$2" 'sudo ~/permafrost-update/install.sh && rm -rf ~/permafrost-update'

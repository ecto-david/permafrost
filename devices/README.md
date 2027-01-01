# Devices

One folder per tablet *family* (on ChromeOS, the "board"). It holds only what cannot be found out automatically.
[docs/DEVICES.md](../docs/DEVICES.md) lists what has been tested, [docs/PORTING.md](../docs/PORTING.md) explains how to add a family.

`device.conf` is plain `NAME=value` lines:

| Setting | Meaning |
|---|---|
| `NAME` | What people call it |
| `STATUS` | `tested`, or `experimental` until somebody reports that it starts |
| `BOOT` | `depthcharge` for ARM ChromeOS tablets, the only kind `build/build.sh` makes images for. `none` otherwise |
| `NURA` | The Nura device whose kernel, drivers and firmware are used |
| `DTBS` | Which device trees go in, as file patterns |
| `UCM` | Sound profiles to take along, as file patterns below `ucm2/` |
| `CMDLINE` | Extra words for the kernel, when this family needs them |
| `START_MODULES` | Drivers to load before the system drive is found, besides USB storage |
| `PACKAGES` | Extra Debian packages only this family needs |
| `KPART_SECTORS` | Size of the start-up partition, in 512-byte sectors |
| `INTERNAL_ROOT` | A fixed ID for the built-in copy's system partition. Make a new one with `uuidgen` |
| `COVER_TURNS_ON` | `yes` if opening the cover should turn a switched-off tablet on |
| `ROTATE` `SCALE` `OUTPUT` `BATTERY` `INTERNAL` | Leave these out. Set one only when `/usr/lib/permafrost/hardware show` guesses wrong |

On a running tablet, put your own settings in `/etc/permafrost/local.conf`. It has the last word, and updates leave it alone.
Keyboard oddities go in an optional `60-keyboard.hwdb`.

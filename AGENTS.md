# Instructions for AI agents

Permafrost is a Debian 13 based system for tablets used as music companions. This file tells you what you need to work on it. People read the same information in `docs/`.

## First find out which job this is

| The person wants to | Read | Work in |
|---|---|---|
| Make an app for their instrument | `docs/MAKING-APPS.md`, then all of `addons/example` | Their own folder, outside this project |
| Run Permafrost on another tablet | `docs/PORTING.md`, `devices/README.md` | `devices/<family>/` |
| Install it | `docs/INSTALL.md` | Nothing. Guide them step by step |
| Change Permafrost itself | `docs/HOW-IT-WORKS.md` | `overlay/`, `app/`, `build/` |

## Map

- `overlay/` is copied to `/` as it is. `overlay-image/` too, but only for images, not for Debian installed by the user
- `app/` own programs. C and C++ are compiled by `build/compile.sh`. `app/py/frostui.py` is the shared kit for Python apps
- `app/frost-midid.cpp` is the MIDI engine: the only thing that sends clock
- `addons/<id>/` one folder per add-on. `addons/catalogue.json` is made by `tools/make-catalogue`; do not edit sums by hand
- `devices/<family>/device.conf` all that is special about a family of tablets. Plain `NAME=value`, read by shell **and** Python: no commands in it
- `build/apply.sh` puts Permafrost onto a system. Images, updates and `install-on-debian.sh` all use it, so a change there affects all three
- `tools/permafrost-addon`, `tools/permafrost-check` end up in `/usr/bin`

## Check your work

Anywhere with Debian or Ubuntu and Python 3. Nothing is installed or changed:

```bash
python3 tests/test_hardware.py
python3 tests/test_addons.py
for f in build/*.sh devices/*.sh tests/*.sh install-on-debian.sh; do bash -n "$f"; done
sh -n tools/permafrost-check
```

On an arm64 Debian 13, where `build/build.sh` ran:

```bash
sudo tests/check-image.sh permafrost-0.5.0-kukui.img      # partitions, signature, no keys, licences
sudo tests/emulate start                  # a pretend tablet with a touch screen; what it writes is thrown away
sudo tests/emulate run "permafrost-check"
sudo tests/emulate shot screen.png        # look at it
sudo tests/emulate tap 0.5 0.5
sudo tests/emulate run "cd /opt/tests; python3 test_midi.py" 90     # test_midi and test_ko2 need the KO II Samples add-on installed
sudo tests/emulate stop
```

The pretend tablet uses Debian's kernel. It proves nothing about a real tablet's drivers, timing, sleep or sound. Say so when you report.

## Rules that keep apps working

1. The window's `app_id` must equal the add-on's `app_id` (by default `permafrost-<id>`). Otherwise it opens twice and has no icon in the taskbar
2. Never send MIDI clock from an app. Ask the engine: `Engine().cmd("play")`
3. Never block the GTK main loop. Slow work goes through `Worker`, and the job must not touch widgets
4. Wrap transfers to a device in `Held(name)`
5. Menu entries of the taskbar go through `/usr/lib/permafrost/open`, or the taskbar freezes until the app closes
6. `/etc/xdg/waybar/config.jsonc` and `menu.xml` are generated. Change `overlay/usr/share/permafrost/taskbar/`
7. Needs GTK **3** (`gi.require_version("Gtk", "3.0")`), not 4
8. Must work at 1200 by 1920 upright and lying down, by touch only

## Rules that keep people's things safe

- **Ask before anything that erases**: writing a stick, `install-internal`, developer mode, unlocking a bootloader, writing firmware or samples to an instrument. Say what is lost and how to get back
- Try new hardware from USB first. Never suggest the built-in drive as a first step
- Work out the exact drive with `lsblk` together with the person before any `dd`. Never assume a name
- Writing to an instrument: back up first, read back, compare
- Firmware: find out what happens to presets **before** suggesting it
- Never ask for a password, and never put one in a command. The person types it
- Before anything is posted in public, remove serial numbers, hardware addresses, network names and e-mail addresses. The output of `permafrost-check` is made for posting; `dmesg` and logs are not

## Do not guess

- SysEx formats, firmware offsets, button combinations and device codenames must come from documentation, source code, or a test on the device. If you do not have them, ask for the manual or propose a test that only reads
- `STATUS=tested` is only for a tablet somebody really used. Something that builds is `experimental`
- If you did not run a check, say that you did not

## Other projects

Kernels, drivers and firmware come from Nura. **Nura does not accept contributions made with the help of an LLM, and does not support Permafrost.** Do not prepare patches, reports or questions for it. Check the rules of any other project before preparing something for it.

## Style

Plain, short English on screens and in documents: say what happens and what to do next. Scripts start with a line that says what they are for. Match the code around you, and add no dependency for something small. Commit messages say what changes for the person using it.

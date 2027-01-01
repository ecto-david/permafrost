# What is different about Permafrost, and how it works

- [What is different](#what-is-different)
- [From power button to desktop](#from-power-button-to-desktop)
- [Steady timing](#steady-timing)
- [The MIDI engine](#the-midi-engine)
- [One app, one window](#one-app-one-window)
- [Getting to know the tablet](#getting-to-know-the-tablet)
- [Where everything is](#where-everything-is)
- [How an image is made](#how-an-image-is-made)
- [Updates](#updates)
- [Security, plainly](#security-plainly)

## What is different

Permafrost is **Debian 13 underneath**: its packages, its security fixes, its enormous choice of software. What is added on top is small, and made for one situation: a tablet lying next to your instruments.

| Most systems | Permafrost |
|---|---|
| Do a bit of everything | Is a companion for making music. What does not serve that is left out or is an add-on |
| Every music app opens MIDI devices by itself, and they get in each other's way | **One engine** owns the clock and knows every device. Apps ask it, and it keeps running when they are closed |
| Timing is as good as it happens to be | Music programs may ask for real-time priority, and a built-in **Timing Test** shows whether it works on your tablet, in numbers |
| Animations, search indexing, update checks, notifications | None of them. Nothing moves or wakes up unless you do something |
| Small targets made for a mouse | Big buttons, one window filling the screen, keys on screen when there is no keyboard |
| Add a program and hope it fits in | Add-ons share one look, open once, and appear in the menu and on the desktop. One folder with one description file makes one |
| Instructions for people only | [AGENTS.md](../AGENTS.md), a tablet check and a pretend tablet, so that an AI agent can help build and test, too |

It is deliberately **not** a complete music studio. Recording and big plug-ins belong on a computer. Permafrost is the clock, the pads and the librarian beside it.

Measured on the Lenovo Duet, a small 2020 tablet:

| | |
|---|---|
| Startup from the built-in drive, after the warning screen | 5 to 6 seconds |
| Memory used just after startup | about 0.5 GB |
| Worst delay of a 1 ms timer, with all cores and the USB stick kept busy for 30 s | 0.56 ms of 64,989 |
| Sound buffer in Timing Test | 8 ms, without dropouts |

These are short measurements on one tablet. They show timer and sound-buffer behaviour, not the whole way from a finger to a speaker. Open Timing Test on yours.

## From power button to desktop

1. The tablet's own start-up program loads Permafrost's start-up package: kernel, device trees, and a small start-up system that can reach the drive.
2. Debian starts with few services. There is no login screen.
3. `permafrost.service` waits for the screen, works out the hardware, and starts the desktop as the user `frost`.
4. **labwc** manages windows. **waybar** is the taskbar. **frost-desktop** shows the background and icons.
5. `frost-midid`, the MIDI engine, runs beside it as a user service.

On the very first start, a window asks for a password, and the system stretches to fill its drive.

## Steady timing

What music needs is not speed but **never being late**. These choices serve that:

- Programs of the user may take real-time priority (up to 90) and keep their memory resident. The kernel's default of stopping such programs when they use too much time stays on, so a broken app cannot lock up the tablet
- PipeWire runs at 48 kHz. Ordinary sound uses relaxed buffers of 1024 samples, and music apps can ask for as little as 64
- Waking from the processor's deepest sleep was the largest source of delay on the Duet. An app may hold it off by keeping `/dev/cpu_dma_latency` open, and should do so only while it plays, because it costs battery. Timing Test does this, and shows whether it is on
- While the clock is running, the tablet does not go to sleep, not even when the cover is closed
- No animations and no background indexing, so there is little that could get in the way
- Swapping goes to compressed memory, not to the drive

## The MIDI engine

`frost-midid` is one small C++ program that runs all the time. It:

- finds every MIDI device and remembers it with its name and settings
- sends clock and start/stop to each, with its own delay (in ms) and speed (half, double...)
- is the leader by default. Computers and apps with Ableton Link join over the network
- warns when a device is also sending a clock of its own
- steps back from one device when an app asks for it, so that a sample transfer is never mixed with clock messages

It never passes notes from one device to another.

Apps talk to it through a local socket, `$XDG_RUNTIME_DIR/frost-midi.sock`, with one JSON object per line. The engine sends its whole state about 12 times a second. [MAKING-APPS.md](MAKING-APPS.md#talking-to-the-midi-engine) lists the messages. Settings are saved in `~/.config/permafrost/midi.json`.

## One app, one window

On a touch screen, people tap twice. Every Permafrost app is started through `/usr/lib/permafrost/once <app id> <command>`, which brings its window to the front if it is already open, and ignores the second tap while it is starting.

## Getting to know the tablet

`/usr/lib/permafrost/hardware` runs before the desktop and finds out:

| What | How |
|---|---|
| The built-in screen | The connected one of type DSI, eDP, LVDS or DPI |
| Which way to turn the picture | How the panel is mounted, from the device tree |
| The size of things | From the screen's resolution and its size in millimetres |
| The battery | The one with a real charge, not a pen or keyboard |
| The built-in drive | Only when there is exactly one candidate. It never guesses about a drive |

See what it found with `/usr/lib/permafrost/hardware show`. If it is wrong, `/etc/permafrost/local.conf` has the last word.

## Where everything is

| In this project | On the tablet | What |
|---|---|---|
| `overlay/` | `/` | All settings and scripts, laid out exactly as they are installed |
| `overlay-image/` | `/` | Extra settings for images only, not for Debian you installed yourself |
| `app/frost-midid.cpp` | `/usr/bin/frost-midid` | MIDI engine |
| `app/frost-desktop.c` | `/usr/bin/frost-desktop` | Background and icons |
| `app/frost-once.c` | `/usr/lib/permafrost/` | Opens an app only once |
| `app/frost-keys.c` | `/usr/lib/permafrost/` | On-screen keys for the lock screen |
| `app/frost-test.c` | `/usr/bin/frost-test` | Timing Test |
| `app/py/` | `/usr/lib/permafrost/py/` | MIDI Brain, Get add-ons, and `frostui`, the kit all Python apps share |
| `addons/<name>/` | `/usr/lib/permafrost/addons/<name>/` | Add-ons. Only there when installed |
| `devices/<family>/` | `/etc/permafrost/device.conf` | What is special about a family of tablets |
| `tools/` | `/usr/bin/` | `permafrost-addon` and `permafrost-check` |
| `build/` | | Makes images and updates |
| `tests/` | | Tests, pretend gear, and a pretend tablet |

The taskbar and its menu are put together from `/usr/share/permafrost/taskbar/` each time an add-on is installed or removed. Change that, not `/etc/xdg/waybar/config.jsonc`.

## How an image is made

`build/build.sh` goes through six steps, and `--steps` repeats only some of them:

1. **kernel**: takes kernel, drivers, device trees and firmware for the family out of a Nura image. Nothing in them is changed
2. **app**: compiles Permafrost's own programs
3. **addons**: packs the add-ons you asked for
4. **base**: a small Debian 13 with the packages in `build/packages.txt`
5. **system**: puts it all together with `build/apply.sh`, and makes the start-up packages
6. **image**: a file that can be written to a USB stick

`build/apply.sh` is the heart of it: images, updates and `install-on-debian.sh` all use it, so all three end up the same.

## Updates

An update package holds the new programs and settings, and only those Debian packages that changed. It leaves files, password, Wi-Fi and settings alone.

To make one you need the system folder of the old version (`/var/tmp/permafrost-build/root` after building it; keep a copy):

```bash
sudo build/make-update.sh kukui /path/to/old/root permafrost-update.tar
```

Put the `.tar` on the tablet, unpack it, and run `sudo ./permafrost-update/install.sh`. If the image was built with `--ssh-key`, `build/send-update.sh` does that over Wi-Fi.

Updates do not replace the kernel.

## Releases

The workflow **Release images** builds all families with `--shareable`, runs `tests/check-image.sh` on each, collects the kernels' source with `build/kernel-source.py`, and prepares a release as a draft. A person reads it and publishes it. Before starting it: raise `VERSION`, and update `CHANGELOG.md` and `docs/release-notes.md`.

`--shareable` removes every firmware file that the linux-firmware collection's own list does not name.

## Security, plainly

- There is no password in an image. The first start asks for one. After that, everything with administrator rights needs it
- The tablet signs in by itself at start, and **locks before every sleep**. Whoever switches it on can use it: do not keep secrets on it
- Remote sign-in (SSH) is off unless you gave a key when building the image. Passwords are never accepted over the network
- ChromeOS tablets run in developer mode, which means the tablet no longer checks that the system is unchanged
- **Add-ons are ordinary software with full rights during installation.** Install only those from people you trust. The catalogue fixes the exact file by its SHA-256 sum, so that it cannot be swapped unnoticed afterwards. That says nothing about what is in it

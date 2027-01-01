# Permafrost

**A light, low-latency Linux system that turns a tablet into a companion for making music.**

Permafrost is for the tablet next to your synths, drum machines and computer. It starts straight into a plain, touch-friendly desktop with no animations, keeps its timing steady while you play, and comes with one music app:

- **MIDI Brain** keeps all your MIDI gear on one clock. Plug devices in over USB, press play, and they start together. Each device can have its own delay, speed and start/stop setting, and computers running Ableton Live or another app with Ableton Link can join over Wi-Fi.

<p>
<img src="docs/images/midi-brain.png" width="260" alt="MIDI Brain: tempo, play and stop at the top, room for the connected devices below">
<img src="docs/images/shove.png" width="260" alt="Shove: a grid of touch pads in C minor, with chords beside it">
<img src="docs/images/get-add-ons.png" width="260" alt="Get add-ons: three add-ons with Install and Remove buttons">
</p>

*MIDI Brain, the Shove add-on, and Get add-ons. The tablet can also lie on its side.*

Everything else is an optional [add-on](docs/ADDONS.md):

| Add-on | What it does | For |
|---|---|---|
| **Shove** | Scales, chords and a step sequencer on touch pads. Plays hardware or Ableton Live | Any MIDI instrument, or Live 12 and later |
| **KO II Samples** | Manages and backs up sounds, offline | Teenage Engineering EP-133 K.O. II |
| **FM-1 Firmware** | Keeps, backs up and switches firmware | M-VAVE FM-1 |

**You can make your own.** An add-on is a small folder with one description file, and [the guide](docs/MAKING-APPS.md) is written for people with and without an AI agent.

## Will it run on my tablet?

| Your device | How | State |
|---|---|---|
| Lenovo Chromebook Duet 10.1 (2020) | [Image on a USB stick](docs/INSTALL.md) | **Tested**, used daily |
| Lenovo 10e, ASUS CM3 and CZ1 tablets, other MT8183 ChromeOS devices | The same image | Should be close. Nobody has reported yet |
| Lenovo Duet 3 and Duet 5, HP X2 11, and other ARM ChromeOS devices with a Snapdragon 7c, MT8186, MT8192 or MT8195 | [Experimental images](docs/DEVICES.md) | The images build. Nobody has started one yet |
| Anything that runs Debian 13, on ARM or Intel/AMD | [Install on top of Debian](docs/INSTALL.md#route-b-on-top-of-debian-13) | Experimental |
| Android tablets | [Only where ordinary Linux already runs](docs/PORTING.md#android-tablets) | Depends on the model |

To find out, run the **tablet check** on it. It changes nothing and tells you which route fits: [how to run it](docs/INSTALL.md#1-check-your-tablet).

There is no image that fits every tablet, for any Linux system. ARM tablets do not tell the system what is inside them, so each family needs its own kernel and device description. Permafrost keeps that part as small as possible: [one short file per family](devices/README.md). Screen, direction, size of things, battery and built-in drive are found out by the system itself.

## Start here

- [Install Permafrost](docs/INSTALL.md)
- [Which devices, and what is known about them](docs/DEVICES.md)
- [It does not work on my tablet yet](docs/PORTING.md): where to look, and what to give an AI agent
- [Add-ons](docs/ADDONS.md): get them, make them, share them
- [What is different about Permafrost, and how it works](docs/HOW-IT-WORKS.md)
- [Make an app for Permafrost](docs/MAKING-APPS.md)
- [AGENTS.md](AGENTS.md): instructions an AI agent can read directly
- [Take part](CONTRIBUTING.md)

## Good to know

- This is a young hobby project, made on one tablet. **Installing to the built-in drive erases it.** Try it from a USB stick first: that leaves the tablet as it is.
- Permafrost was developed with the help of an AI agent (Claude). Some projects do not accept such code. Please do not send parts of Permafrost to a project without checking its rules.
- The kernels, drivers and firmware for ChromeOS devices come unchanged from [Nura](https://nura.eco). Permafrost is not part of Nura. **Please do not ask Nura for help with Permafrost**: [open an issue here](https://github.com/ecto-david/permafrost/issues).
- Names of products and companies belong to their owners. Permafrost is not connected to any of them.

Licence: [GPL-3.0-or-later](LICENSE). Parts by others are listed in [NOTICE.md](NOTICE.md).

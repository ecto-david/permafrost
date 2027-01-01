# Add-ons

Permafrost itself only comes with MIDI Brain. Apps for particular gear are add-ons, so that nobody carries around tools for instruments they do not have.

## Get them

Open **Get add-ons** on the desktop, and tap **Install**. It asks for your password. The app then appears on the desktop and in the Menu. **Remove** takes it off again and keeps the files you made with it.

The same in the terminal:

```bash
permafrost-addon list
```

```bash
permafrost-addon install shove
```

`permafrost-addon remove shove` and `permafrost-addon update` do what they say.

Without internet, or for an add-on that is not in the list: get its `.deb` file, and choose **Add from a file...**

> An add-on gets full rights while it is being installed, like any other Linux software. Install only what comes from somebody you trust.

## The ones so far

### Shove

Play in key on touch pads, build chords, and sequence. Sends to any MIDI instrument, or puts clips into Ableton Live 12 or later. For Live, copy the control script once: [its instructions](../addons/shove/ableton-live/README.md).

### KO II Samples

For the Teenage Engineering EP-133 K.O. II. Lists the sounds on it, adds, removes and renames them, and makes full backups, all offline. Every sound it sends is read back and compared. Built on [epsysex](../NOTICE.md) by Kevin Morrill.

### FM-1 Firmware

For the M-VAVE FM-1. Keeps firmware files, makes backups, and switches firmware, also offline once the files are there. Built on M-Flasher by Julius Vitkauskas. The list of firmware comes from the community's Firmware Hub.

**Switching firmware can change or remove your presets**, depending on the firmware. Make a backup first, and read what its author says.

## Make one

[MAKING-APPS.md](MAKING-APPS.md) is the full guide. In short: copy `addons/example`, change `addon.json` and `app/main.py`, and run:

```bash
permafrost-addon install ./my-addon
```

### What is in the folder

| File | |
|---|---|
| `addon.json` | The description. Needed |
| `icon.svg` | The icon, square. Needed |
| `app/` | Your program and everything it needs |
| `LICENSE` | The licence. Needed if you share it |
| `build.sh` | Only for programs that are compiled. Gets the output folder as its first argument |
| `udev.rules` | Only if ordinary users need access to a USB device that is not MIDI or sound |

### addon.json

| Field | | |
|---|---|---|
| `id` | needed | Small letters, digits and dashes. Never changes |
| `name` | needed | What is shown, up to 40 characters |
| `summary` | needed | One line on what it does |
| `version` | needed | Starts with a digit, such as `1.0` |
| `author` | needed | Your name or nickname. It is public |
| `license` | needed | Such as `GPL-3.0-or-later` or `MIT` |
| `run` | needed | The command, such as `python3 main.py`. File names are found in `app/` |
| `gear` | | Which instrument it is for |
| `homepage` | | Starts with `https://` |
| `depends` | | List of Debian packages, such as `["python3-numpy"]` |
| `app_id` | | What your window calls itself. Without it: `permafrost-<id>` |
| `category` | | Menu category. Without it: music |
| `compiled` | | `true` if there is a `build.sh`. The package then only fits the kind of processor it was built on |

`permafrost-addon check ./my-addon` tells you everything that is wrong, in plain words.

## Share one

1. Put your folder in a public repository of your own.
2. Make the package: `permafrost-addon pack ./my-addon`
3. Attach the `.deb` to a release there. Anyone can already install it with **Add from a file...**
4. To get it into the **Get add-ons** list, [propose it](https://github.com/ecto-david/permafrost/issues/new/choose). An entry is a few lines in `addons/catalogue.json`, made by `tools/make-catalogue`. Your file stays with you; the list only holds its address and its SHA-256 sum.

What is asked of an add-on in the list:

- It says honestly what it does, and what it was tested with
- The source is public, with a licence
- Anything that can lose data on an instrument says so first, and offers a backup where that is possible
- It does not collect anything about its users
- It does not contain firmware, samples or artwork you may not share

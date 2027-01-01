# Make an app for Permafrost

You have an instrument and wish the tablet could do something with it. This guide gets you there, whether you write the code yourself or describe it to an AI agent.

- [What an app is](#what-an-app-is)
- [Your first one](#your-first-one)
- [How it looks and feels](#how-it-looks-and-feels)
- [Talking to the MIDI engine](#talking-to-the-midi-engine)
- [Sending notes and SysEx](#sending-notes-and-sysex)
- [Other languages](#other-languages)
- [Testing](#testing)
- [Working with an AI agent](#working-with-an-ai-agent)
- [Lessons from the first four apps](#lessons-from-the-first-four-apps)

## What an app is

An ordinary Linux program that opens a window. Nothing about it is special to Permafrost, except three small things:

1. It comes as a folder with an `addon.json`, so the system knows its name, icon and command
2. Its window has a fixed name (`app_id`), so that tapping the icon twice brings the same window back
3. It asks the MIDI engine about tempo and devices, rather than making its own clock

**Python with GTK 3** is the easiest: everything is already on the tablet, `frostui` gives you the look and the common parts, and there is nothing to compile.

## Your first one

On the tablet, in the terminal:

```bash
git clone https://github.com/ecto-david/permafrost && cp -r permafrost/addons/example my-addon
```

Without `git`: `sudo apt install git`.

Change `my-addon/addon.json`. At least `id`, `name`, `summary` and `author`:

```json
{
  "id": "my-synth",
  "name": "My Synth",
  "summary": "Patch names for my synth",
  "version": "0.1",
  "author": "you",
  "license": "GPL-3.0-or-later",
  "gear": "The synth you have",
  "run": "python3 main.py"
}
```

In `app/main.py`, change `setup("permafrost-example")` to `setup("permafrost-my-synth")`. It must be `permafrost-` and your `id`.

Run it without installing:

```bash
/usr/lib/permafrost/run python3 $PWD/my-addon/app/main.py
```

Put it on the desktop, and do the same again after each change:

```bash
permafrost-addon install ./my-addon
```

## How it looks and feels

`from frostui import *` gives you GTK, `json`, `os`, `threading`, `time` and these:

| | |
|---|---|
| `setup(app_id)` | The colours and fonts, and the window's name. Call it first |
| `main_window(title)` / `run(win)` | A full-size window / show it and start |
| `box(a, b, v=True, gap=8, expand=(a,))` | Put things next to each other, or below each other with `v=True` |
| `label(text, "title")` | Text. Styles: `title`, `big`, `huge`, `dim`, `good`, `bad`, `warn` |
| `button(text, function, "main")` | Styles: `main` for the one important thing, `danger` for what cannot be undone, `small` |
| `css(widget, "card")` | Give anything a style. Also `bar` and `bg` |
| `scroll(widget)` | Make it scroll |
| `ask(win, title, text, ok="Erase", danger=True)` | A question. `True` if they agreed |
| `tell(win, title, text)` / `ask_text(win, title)` | A message / a line of text |
| `Worker().do(job, done, failed)` | Do something slow without freezing the window |
| `Engine(on_state)` | The line to the MIDI engine |
| `Held(name)` | Keep the engine away from one device during a transfer |

Good habits on a tablet:

- Buttons at least a finger wide. No double taps, no right clicks, nothing that only appears when hovering
- It must work upright and lying down. Use `expand` and `scroll`, not fixed positions
- One main action per screen
- Say what happened in plain words, and what to do next. "The KO II does not answer. Is it switched on?" rather than an error code
- Anything slow goes through `Worker`. The `job` runs away from the window and must not touch it. `done(result)` may

## Talking to the MIDI engine

```python
class App:
    def __init__(self):
        ...
        self.engine = Engine(self.state)

    def state(self, s):            # about 12 times a second; None while the engine is not running
        if s is None: return
        print(s["tempo"], s["playing"], [d["name"] for d in s["devices"] if d["online"]])
```

What you get:

| In the state | |
|---|---|
| `tempo`, `playing`, `beat`, `quantum` | Tempo, whether it is running, the position in beats, beats per bar |
| `peers`, `net_sync` | How many others are joined over Ableton Link, and whether that is on |
| `devices` | Every device it knows, connected or not |
| `warnings` | Texts to show as they are |
| `setup`, `setups` | The chosen setup, and all saved ones |

| For each device | |
|---|---|
| `id` | What to call it in commands |
| `name`, `color` | As the user set them |
| `online`, `in`, `out` | Connected now? Can it send, can it receive? |
| `port` | Its ALSA address, such as `20:0`, when it is connected |
| `clock`, `transport`, `offset`, `rate` | Its settings |
| `model` | What it says it is, if it answers |
| `sending_clock`, `in_bpm` | Whether it sends a clock of its own, and how fast |
| `held` | An app has asked for it alone |

What you can ask for, with `self.engine.cmd(...)`:

| | |
|---|---|
| `cmd("play")` `cmd("stop")` `cmd("continue")` `cmd("toggle")` | Transport |
| `cmd("tempo", bpm=124)` `cmd("tap")` `cmd("nudge", ms=5)` | Tempo |
| `cmd("set", id=d["id"], offset=-3.5)` | Change a device. Also `name`, `color`, `clock`, `transport`, `rate` |
| `cmd("silence")` | All notes off, everywhere |
| `cmd("identify")` | Ask all devices what they are |
| `cmd("save_setup", name="Live set")` `cmd("load_setup", name="Live set")` | Setups |

From any other language: connect to the socket `$XDG_RUNTIME_DIR/frost-midi.sock`, write `{"cmd": "play"}` and a new line, and read one JSON object per line. To see it in the terminal:

```bash
python3 -c 'import socket,os; s=socket.socket(socket.AF_UNIX); s.connect(os.environ["XDG_RUNTIME_DIR"]+"/frost-midi.sock"); print(s.recv(65536).decode().splitlines()[0])'
```

The engine gives you the beat about 12 times a second. That is fine for showing it. To **play** in time, do not wait for those messages: join Ableton Link yourself, or schedule ahead on an ALSA queue. Shove (`addons/shove/frost-shove.cpp`) does the first.

## Sending notes and SysEx

The engine only does clock and transport, so open the device yourself. Linux lets several programs use one MIDI device at the same time.

The quickest way to try something is on the command line (`20:0` is the device's `port`):

```bash
aconnect -l
```

```bash
amidi -l
```

```bash
amidi -p hw:1,0,0 -S 'F0 7E 7F 06 01 F7' -d -t 2
```

The last one asks a device who it is, and shows the answer. In Python, `addons/ko2-samples/app/mido.py` is a small ALSA layer you may copy.

For long transfers (samples, patches, firmware):

```python
def work():
    with Held("EP-133"):           # the engine stays quiet on this device until the block ends
        return transfer()
self.worker.do(work, done=self.finished, failed=self.problem)
```

Transfers that write should: make a backup first, send at the speed the device can take, read back and compare, and say clearly if something differs.

## Other languages

Anything that makes a Wayland window works. Shove and Timing Test are C and C++ with SDL 3, the right choice when touch has to become sound or notes as fast as possible. Set `"compiled": true` and write a `build.sh`:

```sh
set -e
c++ -O2 -o "$1/my-app" my-app.cpp $(pkg-config --cflags --libs sdl3 alsa)
```

List the libraries it needs at run time in `depends`. Your window's `app_id` must be the one in `addon.json`; in SDL: `SDL_SetAppMetadata("My app", "1.0", "permafrost-my-app")`.

For steady timing: one thread for playing with `SCHED_FIFO` priority below 90 and locked memory, which ordinary apps may do here; nothing in it that waits (no files, no memory requests, no window drawing); and never a loop that does not sleep.

## Testing

**Your app's logic**: put what talks to the device in its own file, and write a pretend device. `tests/pretend_ko2.py` plays an EP-133 well enough to test backups without risking a real one.

**Without a tablet**: `tests/emulate` starts a whole Permafrost in a pretend tablet with a touch screen, on any computer that built an image:

```bash
sudo PUT=my-addon.deb tests/emulate start
```

```bash
sudo tests/emulate run "permafrost-addon install /opt/files/my-addon.deb"
```

```bash
sudo tests/emulate shot screen.png
```

`sudo tests/emulate tap 0.5 0.2` touches the screen, and `type` types. That makes it possible for an AI agent to see and use what it made.

**On the real thing**: unplug it in the middle, switch it off, connect two, turn the tablet round, close the cover. Those find the most.

## Working with an AI agent

You do not need to be able to program. You do need to know your instrument, and to say exactly what happens when you try something.

1. Give the agent this project: the folder, or its address. Tell it to read `AGENTS.md` first.
2. Describe **one** useful thing, not everything. "Show the names of the patches, and load one when I tap it."
3. Give it the instrument's MIDI implementation chart, usually the last pages of the manual. It cannot know your device's SysEx, and it may make something up if you do not give it the facts.
4. Ask it to start with something that only reads. Writing comes after a backup works.
5. Try each step on the tablet, and report back precisely: what you tapped, what you expected, what you saw. A photo of the screen helps.

A text to start with:

```text
I want to make a Permafrost add-on for my <instrument>.
Project: https://github.com/ecto-david/permafrost
Read AGENTS.md, docs/MAKING-APPS.md and addons/example first.

What it should do, and nothing more for now: <one thing>
What I have: <the instrument, its firmware version, how it is connected>
Its MIDI documentation: <paste or attach it>

Please:
- Start with a version that only reads from the instrument.
- Put everything that talks to it in its own file, and write a pretend instrument to test with.
- If the documentation does not say something, ask me or show me how to find out. Do not guess message formats.
- Before anything that writes to or erases on the instrument, tell me what can go wrong and make a backup first.
- Check it with "permafrost-addon check", and tell me exactly what you tested and what you could not.
```

## Lessons from the first four apps

- **Name the device by what it says it is, not only by its USB name.** The FM-1 changes its name with its firmware
- **Two of the same device** happen sooner than you think. Keep settings by device, not by name
- **People tap twice, and pull cables out.** Plan for both
- **A transfer that "worked" is not proof.** Reading back found errors that no message had shown
- **Firmware and presets belong together.** Say what happens to presets before installing, not after
- **Offline is normal** on stage. Keep what was downloaded, and say when a list is not fresh

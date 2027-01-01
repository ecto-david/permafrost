# It does not work on my tablet yet

This page is for getting Permafrost onto a tablet that has no image, or where something does not work. It is written for curious people and for the AI agents helping them. You do not need to know how to write a kernel. Most of the work is finding out **who has already done it for your chip**, and connecting the pieces.

- [How hard will it be?](#how-hard-will-it-be)
- [The parts that matter](#the-parts-that-matter)
- [Collect the facts first](#collect-the-facts-first)
- [Where to look](#where-to-look)
- [ARM ChromeOS tablets](#arm-chromeos-tablets)
- [Intel and AMD devices](#intel-and-amd-devices)
- [Android tablets](#android-tablets)
- [It starts, but something is missing](#it-starts-but-something-is-missing)
- [Starting text for an AI agent](#starting-text-for-an-ai-agent)
- [Staying safe](#staying-safe)

## How hard will it be?

| Your tablet | Likely effort |
|---|---|
| ARM ChromeOS, in a family that has an image | Try it from USB. Perhaps a setting or two |
| ARM ChromeOS, other family | One new file, if Nura or Velvet OS supports it |
| Intel or AMD, 64-bit | Debian usually installs. Then Route B |
| Android, listed by Mobian | Install Mobian, then Route B |
| Android, listed by Nura or another mainline Linux project | A project: you need that system's kernel under Debian |
| Android, no mainline Linux at all | Months of expert work, and it may never be possible |
| Android with a locked bootloader that the maker does not unlock | Not possible |

"Mainline" means the ordinary Linux kernel, as opposed to the special, often old kernel an Android tablet ships with. Permafrost needs mainline or close to it, because its graphics, touch and sound rely on current standard drivers.

## The parts that matter

Almost everything in Permafrost is the same on every tablet. Five things are not:

1. **The way in.** A start-up program that agrees to start your system. ARM ChromeOS: developer mode. Intel/AMD: UEFI. Android: an unlocked bootloader.
2. **The kernel**, built with drivers for your chip.
3. **The device tree** (ARM only): a file that tells the kernel which parts are in this exact model and how they are wired. Without the right one, the screen stays black.
4. **Firmware**: small files that Wi-Fi, Bluetooth, graphics and sound chips need loaded into them.
5. **The sound profile** (ALSA UCM): which of a chip's many switches lead to the speakers and the headphone jack.

For an ARM ChromeOS family, [`devices/<family>/device.conf`](../devices/README.md) says where to find 2 to 5. For everything else, Debian provides them and `install-on-debian.sh` adds Permafrost on top.

## Collect the facts first

Guessing costs the most time. Run the [tablet check](INSTALL.md#1-check-your-tablet) and keep its report. Then add what it cannot know:

- The exact model name from the back of the tablet, and its year. Makers reuse names for different hardware
- What you see: black screen, a logo, text, or a restart after some seconds
- What you already tried, and with which file

If some Linux already runs on it, these show what the hardware really is:

```bash
cat /proc/device-tree/compatible | tr '\0' '\n'      # exact board and chip (ARM)
ls /sys/class/drm /sys/class/backlight /sys/class/power_supply
cat /proc/asound/cards
lsmod
sudo dmesg | grep -iE "firmware|fail|error"
lspci -nn; lsusb                                     # from the packages pciutils and usbutils
```

Read through `dmesg` output before posting it in public: it can contain serial numbers and hardware addresses.

## Where to look

| Looking for | Go to |
|---|---|
| Does any Linux run on my model? | [Nura's device list](https://wiki.nura.eco/wiki/Devices): hundreds of tablets and phones, each with a page of what works. [Mobian's devices](https://wiki.debian.org/Mobian/Devices) |
| ARM Chromebooks and ChromeOS tablets | [Nura: Chrome OS devices](https://wiki.nura.eco/wiki/Chrome_OS_devices), [Velvet OS](https://velvet-os.github.io/chromebooks/readme.html) and its [image builder](https://github.com/hexdump0815/imagebuilder), which covers more families than Permafrost |
| Codename of a ChromeOS device | [Google's device list](https://www.chromium.org/chromium-os/developer-information-for-chrome-os-devices/) |
| Intel and AMD Chromebooks | [MrChromebox: supported devices](https://docs.mrchromebox.tech/docs/supported-devices.html) |
| Is there a device tree for my board? | The Linux kernel source, folder `arch/arm64/boot/dts/<chip maker>/`. Search for the codename |
| Firmware files | The `linux-firmware` collection, and Debian's `firmware-*` packages |
| Sound profiles | [alsa-ucm-conf](https://github.com/alsa-project/alsa-ucm-conf) |

Good search words: the **codename** with "mainline", "device tree", "Nura" or "Debian". The codename finds far more than the shop name.

Read each project's rules before you ask there or send them anything. **Nura does not accept work made with the help of an LLM, and does not support Permafrost.**

## ARM ChromeOS tablets

These are the best candidates: the way in is official, and all families start the same way.

**To add a family** that Nura supports:

1. See which Nura device covers it, and whether there is an image: `https://images.nura.eco/bpo/<release>/`
2. Copy the closest folder in `devices/`, for example `devices/corsola`, and change `device.conf`. The [table of settings](../devices/README.md) explains each line. Make a new `INTERNAL_ROOT` with `uuidgen`.
3. Set `STATUS=experimental`.
4. Build it: `sudo build/build.sh --device <family>`, or the "Build an image" workflow after adding the name to its list.
5. Start it from USB. Never begin with the built-in drive.

If step 4 stops with "No device trees match" or "No kernel where it was expected", it prints what it did find. Compare that with `DTBS`.

**If the start-up package is too big**: some older families only accept small ones (32 MB or less). Keep only your model's device trees in `DTBS`. Also make `KPART_SECTORS` match what Nura uses for that device.

**If the image is accepted but the screen stays black**: nearly always the device tree or the screen driver. Check that Nura's own image shows a picture on this model. If that stays black too, the problem is in the kernel, not in Permafrost.

Older 32-bit families (such as veyron) cannot run Permafrost's images, which are 64-bit.

## Intel and AMD devices

1. Get Debian 13 running. Ordinary tablets and PCs start Debian's USB stick after you choose it in the start-up menu. Some need Secure Boot turned off. Cheap tablets with a 32-bit UEFI and a 64-bit processor need Debian's "multi-arch" approach: search for "Debian 32-bit UEFI".
2. Chromebooks first need [MrChromebox's firmware](https://docs.mrchromebox.tech/docs/getting-started.html). Read its page for your exact model, including how to undo it.
3. Use [Route B](INSTALL.md#route-b-on-top-of-debian-13).

Often missing on tablets: Wi-Fi and sound firmware. Turn on Debian's `non-free-firmware` section and install `firmware-linux`, `firmware-iwlwifi`, `firmware-realtek`, `firmware-atheros` or `firmware-sof-signed`, whichever matches your chip.

## Android tablets

Being honest: **most Android tablets cannot run Permafrost today.** An Android tablet needs all of these:

1. **Its bootloader can be unlocked.** The tablet check shows what the tablet says about it. Some makers give out a code, some allow it in the developer options, and many never allow it. Unlocking erases the tablet, and can end the guarantee or stop some banking and streaming apps.
2. **Somebody got the mainline kernel running on exactly this model.** Search the codename (the "Board or device name" in the check's report) in Nura's and Mobian's lists.
3. **Screen, touch and USB work there.** For a music companion, USB host mode matters most: without it, no MIDI gear. Look for "USB OTG" on the model's page.

If all three are true:

- **Listed by Mobian**: install Mobian (it is Debian), make sure it is Debian 13, then use [Route B](INSTALL.md#route-b-on-top-of-debian-13).
- **Listed only by Nura or another project**: the kernel, device tree and firmware exist, but under another system. Somebody has to put them under Debian 13. In short: take a Debian 13 arm64 system (`mmdebstrap`), add that kernel, its modules and firmware, start it the way the other project does (usually `fastboot boot`, which tries it once without writing anything), then run `install-on-debian.sh` in it. `devices/get-kernel.sh` and `build/build.sh` show the same steps for ChromeOS devices.

**What about "generic system images" (GSI, Treble)?** Those are for other versions of Android. They do not help here.

**What about running Linux inside Android** (Termux, proot, Android's own Linux terminal)? It shows some Linux apps, but Android keeps the USB, sound and timing for itself, and steady timing is what Permafrost is for.

If your tablet fails one of the three, a used Lenovo Duet is the surest way to a Permafrost tablet.

## It starts, but something is missing

| Missing | Look at | Usual cause |
|---|---|---|
| Wi-Fi | `dmesg \| grep -i firmware` | A firmware file. Its name is in the message. Find it in linux-firmware and put it in `/usr/lib/firmware/`, in the same subfolder |
| Sound | `aplay -l`, then `alsaucm listcards` | If the card is listed but silent: no sound profile. For an image, add the right pattern to `UCM` |
| Touch | `libinput list-devices` (package `libinput-tools`) | A driver, or a device tree for a different version of your model |
| Touch is turned compared with the picture | `/usr/lib/permafrost/hardware show` | `OUTPUT` is not the built-in screen. Set it in `/etc/permafrost/local.conf` |
| Fast graphics | `glxinfo -B` (package `mesa-utils`) says "llvmpipe" | The graphics driver or its firmware did not load |
| Battery | `grep . /sys/class/power_supply/*/type` | Several batteries are shown. Set `BATTERY` |
| Waking up | `cat /sys/power/mem_sleep`, and `journalctl -b -1` after a restart | Try the other sleep kind that the first command lists |
| USB gear | `lsusb` with the gear plugged in | The port is in the wrong role. Try the cable the other way round, or a powered hub |
| MIDI | `aconnect -l` | If the device is listed here but not in MIDI Brain, [tell us](https://github.com/ecto-david/permafrost/issues) |

What the system worked out about your tablet: `/usr/lib/permafrost/hardware show`. What you can set yourself: [the settings table](../devices/README.md).

No Wi-Fi and no way to install anything? Many phones share their internet over a USB cable. ChromeOS images only look after Wi-Fi, so bring the cable up by hand (`ip link` shows its name):

```bash
sudo systemctl unmask systemd-networkd && printf '[Match]\nName=usb* en*\n[Network]\nDHCP=yes\n' | sudo tee /etc/systemd/network/20-wired.network && sudo systemctl start systemd-networkd
```

## Starting text for an AI agent

Copy this, fill in the top, and paste the tablet check's report at the end.

```text
I want to run Permafrost (https://github.com/ecto-david/permafrost) on my tablet.
Model on the back of it, and year: ...
What I have tried, and exactly what I saw: ...
I have these computers to work with: ...
What may be erased on the tablet: nothing / everything

Before suggesting any command, please:
1. Read AGENTS.md, docs/PORTING.md and devices/README.md in that project.
2. From the report below, name the chip, the codename, and how this tablet starts.
3. Find out who already runs mainline Linux on this exact model, and give me links:
   Nura's device list, Mobian, Velvet OS, and the kernel's device trees.
   Check that each link really says what you claim. Say "I could not find it" rather than guessing.
4. Tell me honestly whether this is an evening, a project, or not possible, and why.
5. Say which steps erase something or cannot be undone, and how I would get back,
   and wait for my yes before each of them.
Start with something that leaves the built-in drive alone, such as a USB stick.

The tablet check's report:
...
```

Facts that save an agent the most wrong turns:

- The **codename** decides everything, not the shop name
- ChromeOS start-up package: a signed kernel partition (`depthcharge`) with the kernel, a small start-up system and **all** the family's device trees in one file. The tablet picks its own
- The system is found by the partition's fixed ID on the kernel's command line (`root=PARTUUID=...`), not by name
- The start-up system (initramfs) only holds what is needed to reach a USB stick. A tablet whose storage needs a module must add it to `/etc/initramfs-tools/modules`
- `rotation` in the device tree's panel entry is how the panel is mounted. The picture is turned the other way to make up for it
- A black screen does not mean it is not running. Look for it on the network, or for a changing keyboard light

## Staying safe

- **Start from USB first** whenever the tablet can.
- Write down the way back before you go forward: a ChromeOS recovery stick, or the maker's original Android files for your exact model and version.
- Never write another model's image to an Android tablet, even if the name is almost the same. That can leave it unable to start at all.
- Do not relock a bootloader while something other than the maker's system is installed.
- Keep the battery above half during any installation.

Got it working? Please [send a report](https://github.com/ecto-david/permafrost/issues/new/choose), so that the next person only has to follow your steps.

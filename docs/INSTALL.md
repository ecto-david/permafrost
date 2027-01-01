# Install Permafrost

There are two routes:

- **[Route A](#route-a-chromeos-tablets): an image on a USB stick**, for ARM ChromeOS tablets. You can try it without changing what is on the tablet.
- **[Route B](#route-b-on-top-of-debian-13): on top of Debian 13**, for everything else that already runs Debian, on ARM or Intel/AMD.

Start with step 1 to find out which one fits.

## 1. Check your tablet

`tools/permafrost-check` only looks. Its report has no names, addresses or serial numbers in it.

**On a ChromeOS tablet** in developer mode (see [A1](#a1-turn-on-developer-mode); if you do not want that yet, compare the board name instead, below): press Ctrl+Alt+T, type `shell`, then:

```bash
curl -L https://raw.githubusercontent.com/ecto-david/permafrost/main/tools/permafrost-check | sh
```

Without developer mode: open `chrome://version` and look at the last word of the "Platform" line, such as `kukui`. Find it in [DEVICES.md](DEVICES.md).

**On a tablet that runs Linux**: the same command.

**On an Android tablet**: turn on USB debugging, connect it to a computer that has `adb`, download this project, and run:

```bash
adb shell sh < tools/permafrost-check
```

The report ends with a verdict. If it says there is no image for your tablet, go to [PORTING.md](PORTING.md).

---

# Route A: ChromeOS tablets

You need:

- The tablet, its charger, and a keyboard (the one in the cover, or any USB keyboard)
- A USB stick of 8 GB or more. **Everything on it will be erased**
- A computer to write the stick

> **Before you start**
> - Turning on developer mode **erases everything stored on the tablet**. Files in Google Drive stay. Copy anything else off first.
> - A tablet that belongs to a school or company may refuse developer mode. Only its administrator can change that.

## A1. Turn on developer mode

1. Turn the tablet off.
2. Start it in recovery mode. On a tablet: hold **Volume Up + Volume Down + Power** for about 10 seconds. On a laptop: hold **Esc + Refresh** and press **Power**.
3. At the recovery screen: on a tablet, press **Volume Up + Volume Down** together. On a laptop, press **Ctrl+D**.
4. Confirm turning off OS verification. On tablets the volume keys choose and Power confirms.
5. The tablet restarts, erases itself and returns to the ChromeOS welcome screen. This takes several minutes.

From now on, every start shows a warning that OS verification is off. That is normal. **Ctrl+D** skips it. On that screen, **never press the key it offers for turning verification back on**: that erases the tablet again.

## A2. Allow starting from USB

1. Get through ChromeOS setup, at least to Wi-Fi. Browsing as a guest is enough.
2. Press **Ctrl+Alt+T**, type `shell` and press Enter. If that is refused, press **Ctrl+Alt+Refresh** (or F2) for a full-screen console and sign in as `chronos`.
3. Allow starting from USB, and systems that Google has not signed:

   ```
   sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0
   ```
4. Check it. This should print `1` and `0`:

   ```
   crossystem dev_boot_usb dev_boot_signed_only
   ```

If it prints something else, the tablet may be managed by an organisation.

## A3. Get the image

If there is an image for your tablet's family on the [releases page](https://github.com/ecto-david/permafrost/releases), download it and go to A4. Otherwise build one. An image can only be built on an ARM computer running Debian 13, but you do not need to own one:

### With GitHub's computers (no ARM computer needed)

1. Sign in to GitHub and press **Fork** at the top of the [project page](https://github.com/ecto-david/permafrost).
2. In your fork, open **Actions** and allow workflows.
3. Choose **Build an image**, press **Run workflow**, pick your device family, and start it.
4. When it is finished, open the run and download the file under **Artifacts**. Unpack the `.zip`.

### On a Mac with Apple silicon

Install [Lima](https://lima-vm.io), which runs Debian in a window-less virtual machine. Then, in the project folder:

```bash
limactl start --name permafrost --mount-only "$PWD:w" build/lima.yaml
```

```bash
limactl shell permafrost sudo build/setup.sh
```

```bash
limactl shell permafrost sudo build/build.sh --device kukui
```

The image appears in the project folder. `limactl delete -f permafrost` removes the virtual machine when you no longer need it.

### On an ARM computer with Debian 13, such as a Raspberry Pi 4 or 5

```bash
sudo build/setup.sh
```

```bash
sudo build/build.sh --device kukui
```

About 8 GB of free space is needed. `build/build.sh --help` shows the options. Useful ones:

- `--addons "shove ko2-samples"` puts add-ons in from the start
- `--ssh-key ~/.ssh/id_ed25519.pub` allows remote sign-in with that key. Without it, remote sign-in is off

## A4. Write the stick

**Everything on the stick is erased.** Use [balenaEtcher](https://etcher.balena.io) on any computer: choose the image (`.img` or `.img.xz`), choose the stick, and start.

On Linux you can also use `dd`. Look very carefully which drive is the stick: the wrong name erases another drive.

```
lsblk -o NAME,SIZE,MODEL,TRAN
sudo dd if=permafrost-0.5.0-kukui.img of=/dev/sdX bs=4M status=progress conv=fsync
```

The computer may say that it cannot read the stick afterwards. That is expected. Do not let it format the stick.

## A5. Start from the stick

1. Turn the tablet off and plug in the stick. If the tablet has only one USB port, use a hub that also charges, or make sure the battery is well charged.
2. Turn it on. At the warning screen press **Ctrl+U**. Without a keyboard: choose the developer options with the volume keys, then "Boot from external disk".
3. The first start takes a little longer, because the system stretches to fill the stick.
4. Permafrost asks for a password. It is used for installing software and for unlocking the screen.
5. Tap **Wi-Fi settings** on the desktop and connect.
6. Set your time zone in the **Terminal**, for example `sudo timedatectl set-timezone Europe/Berlin`. `timedatectl list-timezones` shows all names.

What was on the tablet has not been touched. Starting without the stick brings ChromeOS back.

### Check that everything works

Open **Tablet check** from the Menu's app list. Then try these yourself:

- Does touch follow your finger? If the picture is turned, use **Rotate screen**
- Open **Timing Test**, and tap the pads: is there sound?
- Connect a MIDI device over USB and open **MIDI Brain**: does it show up?
- Close the cover or press Power briefly: does it sleep, and wake up?

**Please [share the report](https://github.com/ecto-david/permafrost/issues/new/choose)**, above all if your tablet is not the Duet, and also if everything works. That is how the device list grows.

## A6. Move it to the built-in drive

Permafrost starts faster from the built-in drive (on the Duet: about 6 seconds instead of 11, after the warning screen).

> **This erases ChromeOS and everything else on the built-in drive.** Use Permafrost from the stick for a while first, and make sure you know [the way back](#back-to-chromeos).

1. Start from the stick, and connect the charger.
2. To see what is on the built-in drive without changing anything:

   ```bash
   sudo /usr/lib/permafrost/install-internal check
   ```
3. Open **Install on this device** from the app list. It shows the drive again and asks you to type `ERASE`.
4. It copies the system with your password, Wi-Fi and files, then compares every file. Wait for **SUCCESS**.
5. Turn the tablet off, take the stick out, and turn it on. **Ctrl+D** skips the warning.

Keep the stick. It still starts with Ctrl+U, and can repair things later.

---

# Route B: on top of Debian 13

For tablets and computers that already run **Debian 13 (trixie)** on arm64 or amd64. Examples: Intel and AMD tablets and laptops, and ARM tablets that [Mobian](https://wiki.debian.org/Mobian/Devices) supports. Your kernel, drivers and network setup stay as they are.

If Debian is not on it yet, install that first: [Debian's installation guide](https://www.debian.org/releases/trixie/installmanual). A small installation without a desktop is enough. Intel and AMD Chromebooks first need [MrChromebox's firmware](https://docs.mrchromebox.tech/docs/getting-started.html).

> This route is experimental. Have a backup of anything you care about.

Get the project:

```bash
git clone https://github.com/ecto-david/permafrost
```

See what would happen. This changes nothing:

```bash
cd permafrost && ./install-on-debian.sh --check
```

Install:

```bash
./install-on-debian.sh
```

It adds a user called `frost`, who is signed in at start and picks a password the first time. Other users and their files stay. Restart to begin.

To get the old desktop back:

```bash
./install-on-debian.sh --undo
```

---

# Afterwards

**Add-ons**: open **Get add-ons** on the desktop, or read [ADDONS.md](ADDONS.md).

**Updates to Debian's own packages** (security fixes): `sudo apt update && sudo apt upgrade` in the terminal. The kernel of a ChromeOS image is not updated this way, because it comes with the image.

**Updates to Permafrost itself**: an update package keeps files, password and settings. [HOW-IT-WORKS.md](HOW-IT-WORKS.md#updates) explains how to make one. On Route B, get the newest project and run `install-on-debian.sh` again.

## Back to ChromeOS

On another computer with Chrome, install the [Chromebook Recovery Utility](https://support.google.com/chromebook/answer/1080595) and make a recovery stick for your exact model. Start the tablet in recovery mode (see A1) and plug the stick in. This erases Permafrost from the built-in drive.

## Troubleshooting

| What happens | What to try |
|---|---|
| Ctrl+U only beeps | Do [A2](#a2-allow-starting-from-usb) again. Developer mode forgets it after a recovery |
| Ctrl+U goes back to the warning screen | The stick was not written properly, or it is an image for another family. Write it again, try another stick or the other USB port |
| The screen stays black after Ctrl+U | Wait two minutes the first time. Then try another image family only if the tablet check named it. Otherwise see [PORTING.md](PORTING.md#it-starts-but-something-is-missing) |
| The picture is turned, or touch is off | **Rotate screen**. To make it permanent, write `ROTATE=90` (or `180`, `270`, `normal`) in `/etc/permafrost/local.conf` and restart |
| Everything is too small or too big | Write `SCALE=1.5` (1 to 3) in `/etc/permafrost/local.conf` and restart |
| No sound | Open **Sound settings** and try each output. Then send the tablet check's report |
| No Wi-Fi | The report's "Missing firmware" part says which file is missing. See [PORTING.md](PORTING.md#it-starts-but-something-is-missing) |
| "Install on this device" cannot tell which drive | It only goes ahead when there is exactly one candidate. Take out SD cards. If you are sure, write `INTERNAL=/dev/...` in `/etc/permafrost/local.conf` |
| Two loud beeps at every start | The warning screen does that after 30 seconds. Ctrl+D skips it. It is part of the tablet's own start-up program, which Permafrost leaves alone. Using sleep instead of switching off avoids it |
| The tablet stays off when I open the cover | That is on purpose: after switching off, only the power button turns it on. `COVER_TURNS_ON=yes` in `/etc/permafrost/local.conf` changes it |
| I forgot my password | Start from a stick, or write the stick again if Permafrost runs from it |

# Devices

**Tested** means somebody has used it and sent a report. **Should work** means the same image already contains this model's device description. **Experimental** means the image builds, and nobody has started it yet.

Run the [tablet check](INSTALL.md#1-check-your-tablet) to find your family, or look at the "Platform" line in `chrome://version`.

## kukui: MediaTek MT8183

| Device | Codename | State |
|---|---|---|
| Lenovo Chromebook Duet 10.1 (IdeaPad Duet) | krane | **Tested**: screen, touch, sound, Wi-Fi, keyboard cover and trackpad, sleep, battery, USB MIDI, built-in drive. On 0.5.0, a clean start and the automatic hardware detection were checked as well. Cameras, Bluetooth audio and the pen have not been tried |
| Lenovo 10e Chromebook Tablet | kodama | Should work |
| ASUS Chromebook Detachable CM3 (CM3000) | kakadu | Should work |
| ASUS Chromebook Detachable CZ1 | katsu | Should work |
| Small laptops with the same chip, such as the Acer 311 (CB311-11H) | jacuzzi family | Should work |

## Experimental families

| Image | Chip | Tablets in this family |
|---|---|---|
| `trogdor` | Snapdragon 7c (SC7180) | Lenovo Duet 3 (wormdingler), Lenovo Duet 5 (homestar), HP Chromebook X2 11 (coachz), Acer Tab 510 (quackingstick) |
| `corsola` | MediaTek MT8186 | ASUS CM30 Detachable (starmie) and others with the Kompanio 520 |
| `asurada` | MediaTek MT8192 | Mostly laptops, such as the Acer 514 (CB514-2H) |
| `cherry` | MediaTek MT8195 | Mostly laptops, such as the Acer Spin 513 (CP513-2H) |

Debian 13 has sound profiles for trogdor, asurada and cherry, and none for corsola. Expect to need [some work on sound](PORTING.md#it-starts-but-something-is-missing) there.

They start the same way as the Duet, and use the kernel [Nura](https://nura.eco) makes for that family. What could differ: sound profiles, the direction of the screen, and the size of the start-up package.

## On top of Debian 13

`install-on-debian.sh` is for any arm64 or amd64 device that already runs Debian 13. Good candidates:

- Intel and AMD tablets and 2-in-1s, such as older Surface models
- Intel Chromebook tablets with [MrChromebox's firmware](https://docs.mrchromebox.tech/docs/supported-devices.html), such as the Google Pixel Slate
- Devices that [Mobian](https://wiki.debian.org/Mobian/Devices) supports, such as the PineTab 2

## What Permafrost needs

- A 64-bit ARM or Intel/AMD processor
- 2 GB of memory or more (it uses about 0.5 GB after starting on the Duet)
- 8 GB of storage
- A touch screen or a mouse. The apps are laid out for about 10 inches
- USB that can connect devices (host mode), for MIDI gear

## Report your device

Please [open a tablet report](https://github.com/ecto-david/permafrost/issues/new/choose) and paste what the tablet check says. "It does not start" is a useful report too.

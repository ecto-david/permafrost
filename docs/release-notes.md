Ready-made images for ARM ChromeOS tablets. They come with MIDI Brain; Shove, KO II Samples and FM-1 Firmware can be added from **Get add-ons**.

## Which file?

| File | For | State |
|---|---|---|
| `permafrost-0.5.0-kukui.img.xz` | Lenovo Chromebook Duet 10.1 (2020). Also Lenovo 10e, ASUS CM3 and CZ1, and other MT8183 devices | **Tested on the Duet.** Nobody has reported on the others yet |
| `permafrost-0.5.0-trogdor-experimental.img.xz` | Snapdragon 7c: Lenovo Duet 3 and Duet 5, HP X2 11, Acer Tab 510 | **Experimental. Nobody has started it yet.** Wi-Fi will not work, see below |
| `permafrost-0.5.0-corsola-experimental.img.xz` | MediaTek MT8186: ASUS CM30 | **Experimental. Nobody has started it yet** |
| `permafrost-0.5.0-asurada-experimental.img.xz` | MediaTek MT8192: Acer 514 (CB514-2H) | **Experimental. Nobody has started it yet** |
| `permafrost-0.5.0-cherry-experimental.img.xz` | MediaTek MT8195: Acer Spin 513 (CP513-2H) | **Experimental. Nobody has started it yet** |

Not sure? The [tablet check](https://github.com/ecto-david/permafrost/blob/main/docs/INSTALL.md#1-check-your-tablet) tells you.

## How to install

Follow the [installation guide](https://github.com/ecto-david/permafrost/blob/main/docs/INSTALL.md) from the start. In short: turn on developer mode (**this erases what is stored on the tablet**), write the file to a USB stick with [balenaEtcher](https://etcher.balena.io) (**this erases the stick**), and start from the stick. Try it from the stick first. Only put an experimental image on the built-in drive after everything you need works.

Please [tell us how it went](https://github.com/ecto-david/permafrost/issues/new/choose), also if it does not start.

## Good to know

- **Snapdragon 7c (trogdor)**: Wi-Fi on these tablets needs files from the modem's maker that come without permission to pass them on, so they are left out. Use a USB network adapter or a phone's USB tethering. An image you [build yourself](https://github.com/ecto-david/permafrost/blob/main/docs/INSTALL.md#a3-get-the-image) contains them, but Wi-Fi has not been tried there either.
- `SHA256SUMS` lists the checksums of all files.
- `kernel-source-….tar` is the source code of the kernels, for developers. You do not need it to install.
- The kernels and firmware were prepared by [Nura](https://nura.eco). Permafrost is not part of Nura, so please do not report problems with Permafrost there.
- Licences: [NOTICE.md](https://github.com/ecto-david/permafrost/blob/main/NOTICE.md), and `/usr/share/doc` on the tablet. There is no warranty.

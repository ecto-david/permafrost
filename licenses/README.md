# Licences that travel with ready-made images

- `linux-firmware/` holds the licence texts and the list of files (`WHENCE`) of the [linux-firmware](https://gitlab.com/kernel-firmware/linux-firmware) collection, version 20261124. The firmware in images comes from it, unchanged. Images carry these texts in `/usr/share/doc/permafrost/`.
- `build/build.sh --shareable` leaves out every firmware file that `WHENCE` does not name, because nothing says it may be passed on.
- The source of the kernels is attached to each release with images. Debian's sources are at [snapshot.debian.org](https://snapshot.debian.org); the exact package versions are in each image, in `/usr/share/doc/permafrost/packages.txt`.

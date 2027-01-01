#!/usr/bin/python3 -I
"""Which firmware files may be passed on? Compares a folder with the list of the linux-firmware collection.

  firmware-check.py <firmware folder> <WHENCE> [--remove]

Prints files the list does not name, and with --remove takes them out. Without it, finding any is an error."""
import os, re, sys
folder, whence = sys.argv[1], sys.argv[2]; remove = "--remove" in sys.argv[3:]
with open(whence, encoding="utf-8", errors="replace") as f: text = f.read()
known = {m.strip().strip('"').replace("\\ ", " ") for m in re.findall(r"^(?:File|RawFile|Link):\s*(.+?)(?:\s*->.*)?$", text, re.M)}
debian = re.compile(r"^regulatory\.db")                               # from Debian's own wireless-regdb package
plain = lambda p: re.sub(r"\.(zst|xz)$", "", p)
left = []; total = 0
for base, dirs, files in os.walk(folder):
    for n in files:
        p = os.path.join(base, n); r = os.path.relpath(p, folder); total += 1
        if debian.match(r) or plain(r) in known: continue
        if os.path.islink(p):                                         # another name for a file that is named
            t = os.readlink(p); own = re.sub(r"^(/usr)?/lib/firmware/", "", t)      # a full path means inside the image, not on this computer
            t = own if own != t else os.path.relpath(os.path.normpath(os.path.join(os.path.dirname(p), t)), folder)
            if plain(t) in known: continue
        left.append(r)
        if remove: os.unlink(p)
for r in sorted(left): print("left out:" if remove else "NOT COVERED:", r)
print(f"{total - len(left)} firmware files may be passed on, {len(left)} may not"); sys.exit(bool(left) and not remove)

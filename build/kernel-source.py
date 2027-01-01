#!/usr/bin/python3 -I
"""Collect the source code of the kernels in images, to publish next to them. The kernel's licence (GPL-2.0) asks for that.

  kernel-source.py <output folder> <kernel.txt> [<kernel.txt> ...]

kernel.txt is in the build folder (device-NAME/kernel.txt) and in every image (/usr/share/doc/permafrost/).
For each kernel it finds Nura's recipe of exactly that version, with its settings and patches, and the original source,
checks them against the recipe's checksums, and puts all of it in one .tar."""
import hashlib, json, os, re, sys, tarfile, tempfile, time, urllib.parse, urllib.request
API = "https://gitlab.nura.eco/api/v4/projects/nura%2Fpmaports/repository"

def get(url, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "permafrost-build"}), timeout=120) as r: return r.read()
        except OSError as e:
            if n == tries - 1: raise SystemExit(f"Could not get {url}: {e}")
            time.sleep(5 * (n + 1))

def field(text, name): return re.search(rf"^{name}=\"?([^\"\n]*)", text, re.M).group(1)

def recipe(package, version):
    """The commit whose recipe makes exactly this version."""
    for folder in ("community", "main", "testing"):
        path = f"device/{folder}/{package}"
        for page in range(1, 6):
            commits = json.loads(get(f"{API}/commits?path={urllib.parse.quote(path)}&ref_name=v26.12&per_page=50&page={page}"))
            for c in commits:
                try: text = get(f"{API}/files/{urllib.parse.quote(path + '/APKBUILD', safe='')}/raw?ref={c['id']}", 1).decode()
                except SystemExit: continue
                if f"{field(text, 'pkgver')}-r{field(text, 'pkgrel')}" == version: return path, c["id"], text
            if len(commits) < 50: break
    raise SystemExit(f"No recipe found for {package} {version}")

def main(out, lists):
    os.makedirs(out, exist_ok=True); wanted = set()
    for l in lists:
        with open(l) as f: blocks = f.read().split("\n\n")
        for b in blocks:
            d = dict(x.split(": ", 1) for x in b.strip().splitlines() if ": " in x)
            if re.match(r"linux-(postmarketos|nura)-", d.get("Package", "")): wanted.add((d["Package"], d["Version"]))
    if not wanted: raise SystemExit("No kernel named in those lists")
    for package, version in sorted(wanted):
        path, commit, text = recipe(package, version); ver = field(text, "pkgver"); kver = re.sub(r"^(\d+\.\d+)\.0$", r"\1", ver)
        sums = dict(reversed(l.split("  ", 1)) for l in re.search(r'sha512sums="\n(.*?)"', text, re.S).group(1).strip().splitlines())
        name = f"kernel-source-{package}-{version}"; seen = set()
        with tempfile.TemporaryDirectory() as t:
            def keep(n, data):
                if n in sums:
                    if hashlib.sha512(data).hexdigest() != sums[n]: raise SystemExit(f"{n}: wrong checksum")
                    seen.add(n)
                with open(os.path.join(t, n), "wb") as f: f.write(data)
            for e in json.loads(get(f"{API}/tree?path={path}&ref={commit}&per_page=100")):
                keep(e["name"], get(f"{API}/files/{urllib.parse.quote(e['path'], safe='')}/raw?ref={commit}"))
            tar = f"linux-{kver}.tar.xz"; keep(tar, get(f"https://cdn.kernel.org/pub/linux/kernel/v{kver.split('.')[0]}.x/{tar}"))
            if set(sums) - seen: raise SystemExit(f"{package}: missing {set(sums) - seen}")
            with open(os.path.join(t, "README.txt"), "w") as f:
                f.write(f"Source of the kernel {package} {version}, as used in Permafrost's images.\n\n{tar} is the original. APKBUILD is Nura's recipe: it says which patches are applied, in which order,\n"
                        f"and how it is built. The config file holds the settings.\nRecipe: https://gitlab.nura.eco/nura/pmaports/-/tree/{commit}/{path}\n")
            with tarfile.open(os.path.join(out, name + ".tar"), "w") as a: a.add(t, name)
        print(f"{name}.tar: recipe {commit[:12]}, {len(seen)} files match their checksums")

if len(sys.argv) < 3: raise SystemExit(__doc__)
main(sys.argv[1], sys.argv[2:])

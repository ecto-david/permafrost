"""The add-on tool: what it accepts, what it refuses, and what ends up in a package. Needs dpkg-deb. Installs nothing.
Run with: python3 tests/test_addons.py"""
import glob, importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE); ok = bad = 0
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_loader("addon", importlib.machinery.SourceFileLoader("addon", REPO + "/tools/permafrost-addon")); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

def check(name, good, info=""):
    global ok, bad
    if good: ok += 1
    else: bad += 1; print("FAIL", name, info)
def refused(name, fn, word):
    try: fn(); check(name, False, "was accepted")
    except A.Problem as e: check(name, word in str(e), str(e))
def copy(**change):
    d = tempfile.mkdtemp() + "/x"; shutil.copytree(REPO + "/addons/example", d); a = json.load(open(d + "/addon.json")); a.update(change)
    json.dump({k: v for k, v in a.items() if v is not None}, open(d + "/addon.json", "w")); return d

for d in sorted(glob.glob(REPO + "/addons/*/")): A.read_folder(d); check(d, os.path.basename(d[:-1]) == json.load(open(d + "addon.json"))["id"], "folder and id differ")
refused("no addon.json", lambda: A.read_folder(tempfile.mkdtemp()), "no addon.json")
for key, value, word in (("id", "Bad Name", '"id"'), ("id", "../../etc", '"id"'), ("name", "Two\nExec=reboot", '"name"'), ("summary", None, "missing"), ("version", "latest", '"version"'), ("version", "1.0\nDepends: x", '"version"'),
                         ("depends", "numpy", "must be a list"), ("depends", ["a b; rm"], "Debian package"), ("colour", "red", "not a known field"), ("homepage", "http://x.example", '"homepage"'), ("compiled", True, "build.sh"), ("author", 3, '"author"')):
    refused(f"{key}={value!r}", lambda: A.read_folder(copy(**{key: value})), word)
for run in ("python3 missing.py", "python3 main.py; reboot", "sh -c 'x' main.py $(id)"): refused(run, lambda: A.pack(copy(run=run), tempfile.mkdtemp()), '"run"')
d = copy(); os.remove(d + "/icon.svg"); refused("no icon", lambda: A.read_folder(d), "icon.svg")
d = copy(); os.symlink("/etc/passwd", d + "/app/secret"); refused("link to outside", lambda: A.read_folder(d), "outside")

out = tempfile.mkdtemp(); d = copy(depends=["python3-numpy", "libasound2t64 (>= 1.2)"]); open(d + "/udev.rules", "w").write("# rule\n"); deb = A.pack(d, out)
field = lambda f: subprocess.check_output(["dpkg-deb", "-f", deb, f], text=True).strip(); t = tempfile.mkdtemp(); subprocess.run(["dpkg-deb", "-x", deb, t], check=True); entry = open(t + "/usr/share/applications/permafrost-example.desktop").read()
check("package name", field("Package") == "permafrost-addon-example"); check("for every processor", field("Architecture") == "all"); check("needs", field("Depends") == "python3-numpy, libasound2t64 (>= 1.2)", field("Depends"))
check("menu entry", "Exec=/usr/lib/permafrost/once permafrost-example /usr/lib/permafrost/run python3 /usr/lib/permafrost/addons/example/main.py\n" in entry and "X-Permafrost-Addon=example" in entry, entry)
check("program can run", os.access(t + "/usr/lib/permafrost/addons/example/main.py", os.X_OK)); check("USB rule", os.path.exists(t + "/usr/lib/udev/rules.d/70-permafrost-addon-example.rules")); check("licence", os.path.exists(t + "/usr/share/doc/permafrost-addon-example/copyright"))
d = copy(compiled=True, run="tool --loud"); shutil.rmtree(d + "/app"); open(d + "/build.sh", "w").write('printf "#!/bin/sh\\n" > "$1/tool"\n'); check("compiled ones are for this processor", A.pack(d, out).endswith("_" + subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip() + ".deb"))
open(d + "/build.sh", "w").write("exit 3\n"); refused("a failed build", lambda: A.pack(d, out), "build.sh failed")
refused("plain http", lambda: A.download("http://example.com/x", 10), "not https")
if os.geteuid() == 0: refused("another package posing as an add-on", lambda: A.install_deb(__file__), "not a Permafrost add-on")

# the taskbar menu, on a pretend system
r = tempfile.mkdtemp(); shutil.copytree(REPO + "/overlay", r, dirs_exist_ok=True); os.makedirs(r + "/home/frost/Desktop"); os.makedirs(r + "/var/lib/permafrost"); os.makedirs(r + "/etc/permafrost", exist_ok=True); open(r + "/etc/permafrost/battery", "w").write("BAT7\n")
go = lambda: subprocess.run([sys.executable, "-I", REPO + "/overlay/usr/lib/permafrost/addons-changed", r], check=True); menu = lambda: open(r + "/etc/xdg/waybar/menu.xml").read(); conf = lambda: json.load(open(r + "/etc/xdg/waybar/config.jsonc")); icon = r + "/home/frost/Desktop/permafrost-example.desktop"
go(); check("menu without add-ons", "addon-" not in menu() and "MIDI Brain" in menu() and "Shove" not in menu()); check("battery", conf()["battery"]["bat"] == "BAT7")
shutil.copy(t + "/usr/share/applications/permafrost-example.desktop", r + "/usr/share/applications/"); go()
check("menu with one", 'id="addon-permafrost-example"' in menu() and conf()["custom/menu"]["menu-actions"]["addon-permafrost-example"].startswith("/usr/lib/permafrost/open /usr/lib/permafrost/once permafrost-example")); check("icon placed", os.path.islink(icon))
os.unlink(icon); go(); check("a removed icon stays removed", not os.path.lexists(icon))
os.unlink(r + "/usr/share/applications/permafrost-example.desktop"); go(); check("gone from the menu", "addon-" not in menu())
shutil.copy(t + "/usr/share/applications/permafrost-example.desktop", r + "/usr/share/applications/"); go(); check("icon is back after installing again", os.path.islink(icon)); os.unlink(r + "/usr/share/applications/permafrost-example.desktop"); go(); check("icon goes with the add-on", not os.path.lexists(icon))
import xml.dom.minidom; xml.dom.minidom.parseString(menu())
print(f"{ok} passed, {bad} failed"); sys.exit(bool(bad))

"""The FM-1 app's connect, back up, install and restore steps against the pretend M-Flasher. Needs a desktop (WAYLAND_DISPLAY). Writes only in a temporary folder."""
import sys, os, time, json, hashlib, tempfile; T = tempfile.mkdtemp(); HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.update(HOME=T, FM1_STATE=T + "/state", FM1_FLASHER=os.path.join(HERE, "pretend_flasher")); sys.path[:0] = [os.environ.get("ADDON", "/usr/lib/permafrost/addons/fm1-firmware"), os.environ.get("PY", "/usr/lib/permafrost/py")]
import fm1; from fm1 import Gtk, GLib
ok = bad = 0; asked, told, YES = [], [], True
def check(n, c, info=""):
    global ok, bad
    if c: ok += 1
    else: bad += 1
    print(("ok   " if c else "FAIL ") + n, "" if c else repr(info)[:400], flush=True)
def fake_ask(w, title, text, **k): asked.append((title, text)); return YES
fm1.ask = fake_ask; fm1.tell = lambda w, title, text: told.append((title, text)); fm1.App.update = lambda self, quiet=False: None
def env(**k):
    for n in ("FM1_CHIP", "FM1_BOOT", "FM1_SAME", "FM1_BREAK"): os.environ.pop(n, None)
    os.environ.update(k)
def pump(a, s=30):
    e = time.time() + s
    while (a.w.busy or Gtk.events_pending()) and time.time() < e: Gtk.main_iteration_do(False); time.sleep(.005)
def state(): return open(T + "/state").read().strip()
def reset(fw="FM-1_015 (stock)"): open(T + "/state", "w").write("running " + fw + "\n"); asked.clear(); told.clear()
def backups(): return sum(f.endswith(".bin") for _, _, fs in os.walk(fm1.BACKUPS) for f in fs)
os.makedirs(fm1.LIB); lib = {}
for i, chip in (("felt", "any"), ("oldie", "old")):
    f = {"id": i, "name": i.title(), "author": "Test", "version": "1", "chip": chip, "kind": "synth", "devices": ["m-vave-fm-1"], "url": "https://example.invalid/x"}; b = i.encode() * 60000; f["sha256"] = hashlib.sha256(b).hexdigest(); p = fm1.path_of(f); open(p, "wb").write(b); lib[os.path.basename(p)] = f
json.dump(lib, open(os.path.join(fm1.LIB, "library.json"), "w")); os.makedirs(os.path.dirname(fm1.LIST), exist_ok=True)
json.dump({"when": time.time(), "list": {"stock": {"source": "https://github.com/x/y/blob/main/z", "sha256": "0" * 64, "size": 1}, "firmwares": list(lib.values())}}, open(fm1.LIST, "w"))
def app(connect=True, **k):
    env(**k); a = fm1.App(); a.win.show_all(); pump(a)
    if connect: a.connect(); pump(a)
    return a
def choose(a, i): [a.list.select_row(r) for r in a.list.get_children() if r.f["id"] == i]; pump(a)

reset(); a = app(); check("connects and reads the FM-1", a.now == "FM-1_015 (stock)" and a.chip == "old" and a.boot == "stock (M-VAVE)", (a.now, a.chip, a.boot, told)); check("  the buttons come on", a.back.get_sensitive() and a.done.get_sensitive()); check("  shows the chip type", "original" in a.sub.get_text(), a.sub.get_text())
a.backup(); pump(a); check("backs up", backups() == 1 and told and told[-1][0] == "Backup finished", told)
choose(a, "felt"); check("install is offered", a.put.get_sensitive()); YES = False; a.install(); pump(a); check("saying no writes nothing", state() == "dl FM-1_015 (stock)" and a.msg.get_text() == "Nothing was written", (state(), a.msg.get_text(), told)); check("  a backup was made first", backups() == 2, backups())
t = asked[-1][1] if asked else ""; check("the question shows the plan and warnings", "150 sectors" in t and "may not load" in t and "Raspberry Pi Pico" in t, t)
YES = True; a.install(); pump(a); check("saying yes installs and restarts", state().startswith("running") and "felt" in state() and a.state.get_text() == "Felt is installed", (state(), a.state.get_text(), told)); check("  and needs connecting again", a.unit is None and not a.put.get_sensitive() and not a.busy_write)
a.win.destroy(); reset(); a = app(FM1_BOOT="m-bootloader 3.1 (FM-1)"); choose(a, "felt"); YES = False; a.install(); pump(a); check("no Pico warning with m-bootloader", asked and "Pico" not in asked[-1][1], asked); a.win.destroy()
for c in ("new", "odd"):
    YES = True; reset(); a = app(FM1_CHIP=c); check(f"chip {c}: read as {'new' if c == 'new' else 'unknown'}", a.chip == ("new" if c == "new" else None), a.chip); n = backups(); choose(a, "oldie"); a.install(); pump(a); check("  refuses firmware for the old chip", told and told[-1][0] == "Not safe for this FM-1" and "oldie" not in state() and backups() == n, (told, state())); a.win.destroy()
reset(); a = app(FM1_SAME="1"); choose(a, "felt"); a.install(); pump(a); check("already the same: says so", a.state.get_text() == "Nothing needed changing" and not asked, (a.state.get_text(), asked, told)); a.win.destroy()
reset(); a = app(FM1_BREAK="1"); choose(a, "felt"); a.install(); pump(a); check("a failed write says how to recover", told and "restore the backup" in told[-1][1] and "Operation timed out" in told[-1][1] and not a.busy_write, told); a.win.destroy()
reset(); a = app(); p = fm1.path_of(lib[os.path.basename(fm1.path_of({"id": "felt", "version": "1"}))]); open(p, "ab").write(b"x"); choose(a, "felt"); a.install(); pump(a); check("a damaged download is refused", told and told[-1][0] == "This download is damaged" and not asked, told); a.finish(); pump(a); check("Finish restarts the FM-1", state().startswith("running") and "ready" in a.state.get_text(), (state(), a.state.get_text())); a.win.destroy()
fm1.FLASHER = "/nonexistent"; a = app(connect=False); check("without the installer part it says so", not a.conn.get_sensitive() and "missing" in a.sub.get_text()); a.win.destroy()
fm1.FLASHER = os.environ["FM1_FLASHER"]
# the .fwsc format, built here the other way round
import binascii; crc = lambda b: binascii.crc_hqx(b, 0).to_bytes(2, "little")
def package(ident="FM-1_4810004", flash=bytes(range(256)) * 80, name=b"flash.bin"):
    e = bytearray(80); e[4:6] = crc(flash); e[8:12] = (144).to_bytes(4, "little"); e[12:16] = len(flash).to_bytes(4, "little"); e[64:64 + len(name)] = name; t = fm1.enc(bytes(e)); size = 144 + len(flash)
    h = bytearray(64); h[2:4] = crc(t); h[4:8] = size.to_bytes(4, "little"); h[8:10] = (1).to_bytes(2, "little"); h[0:2] = crc(bytes(h[2:])); img = fm1.enc(bytes(h)) + t + flash; o = b""; n = 30
    for i in range(n): o += img[i * 47:i * 47 + 47] + bytes([ord(ident[i]) + i + 1 & 255 if i < len(ident) else 0x7D])
    return o + img[n * 47:]
def put(n, b): p = os.path.join(T, n); open(p, "wb").write(b); return p
check("reads what a file is", fm1.read_package(package()) == "FM-1_4810004", fm1.read_package(package()))
NAME = "My  build"; fm1.ask_text = lambda w, t, v="", **k: (asked.append((t, v, k)), NAME)[1]
YES = True; reset(); a = app(); n = len(a.mine); good = package(); a.add_path(put("cool_build.fwsc", good)); pump(a); f = a.sel or {}
check("adds a file that is not on the list", len(a.mine) == n + 1 and f.get("own") and f.get("version") == "4810004" and asked[-1][1] == "cool build", (f, asked, told)); check("  it is chosen, first and can be installed", a.list.get_row_at_index(0).f["id"] == f["id"] and a.list.get_selected_row().f["id"] == f["id"] and a.put.get_sensitive() and not a.get.get_sensitive()); check("  and says nobody checked it", "nobody has checked" in a.note.get_text() and "no longer" not in a.note.get_text(), a.note.get_text())
a.install(); pump(a); check("  and installs like any other", "own-" in state() and state().startswith("running"), (state(), told)); n = len(a.mine); a.add_path(put("again.fwsc", good)); pump(a); check("the same file twice is kept once", len(a.mine) == n)
for what, b, say in (("a text file", b"hello " * 2000, "not a firmware file"), ("an empty file", b"", "not a firmware file"), ("a cut-off file", good[:-500], "damaged"), ("a changed file", good[:9000] + b"\0\0\0" + good[9003:], "damaged"), ("firmware for another device", package("SMK-37 Pro_016"), "SMK-37 Pro"), ("a file with no firmware in it", package(name=b"other.bin"), "not a firmware file")):
    told.clear(); a.add_path(put("bad.fwsc", b)); pump(a); check(f"refuses {what}", told and say in told[-1][1] and len(a.mine) == n, told)
NAME = None; a.add_path(put("new.fwsc", package("FM-1_9"))); check("cancelling the name adds nothing", len(a.mine) == n); NAME = "New"; a.win.destroy(); a = app(connect=False); check("still there after restarting the app", any(r.f.get("own") for r in a.list.get_children())); a.win.destroy()
YES = False; reset(); a = app(FM1_CHIP="new"); choose(a, f["id"]); a.install(); pump(a); check("newer chip: says it cannot tell", asked and "cannot tell whether" in asked[-1][1], asked); a.win.destroy()
c = json.load(open(fm1.LIST)); listed = package("FM-1_777"); c["list"]["firmwares"] += [{**lib[k], "id": i, "name": n, "beta": True, "sha256": h} for k, i, n, h in ((list(lib)[0], "h9", "h9", "1" * 64), (list(lib)[0], "tt", "Tester", hashlib.sha256(listed).hexdigest()))]; json.dump(c, open(fm1.LIST, "w")); a = app(connect=False)
check("says test versions are hidden", a.hint.get_visible() and a.more.get_text() == "2 test versions are hidden", a.more.get_text()); a.find.set_text("h9"); time.sleep(.3); pump(a); time.sleep(.3); pump(a); check("search says a hidden one matches", a.hint.get_visible() and a.more.get_text() == "1 test version also matches", a.more.get_text()); a.reveal.clicked(); pump(a); check("  Show it shows it", a.beta.get_active() and not a.hint.get_visible() and any(r.f["id"] == "h9" and r.get_child_visible() for r in a.list.get_children()))
a.beta.set_active(False); a.find.set_text("felt"); time.sleep(.3); pump(a); time.sleep(.3); pump(a); check("no hint when nothing is hidden", not a.hint.get_visible(), a.more.get_text()); a.add_path(put("x.fwsc", listed)); pump(a); check("a file that is on the list gets its listed details", a.sel["id"] == "tt" and not a.sel.get("own") and a.find.get_text() == "", a.sel); a.win.destroy()
# presets that a firmware file does not contain
mine = lambda n, what="": {"name": n, "own": True, "what": f"From the file {what}. It says it is FM-1_901."}
for n, what, want in (("SHRUB-V2.91", "SHRUB-V2.91.fwsc", True), ("My synth", "shrub_v2.01.fwsc", True), ("Shrub", "x.fwsc", True), ("SHRUB-V1.82", "SHRUB-V1.82.fwsc", False), ("Shrub 2.00", "a.fwsc", False)): check(f"presets: {n}, {what}", ("shrub.audio" in fm1.presets(mine(n, what))[0]) == want, fm1.presets(mine(n, what)))
check("presets: other files get the general advice", "check the maker's page" in fm1.presets(mine("Shrubbery"))[0] and not fm1.presets(mine("Shrubbery"))[1]); check("presets: nothing for official firmware", fm1.presets({"name": "Official firmware", "official": True}) == ("", ""))
g = fm1.presets({"name": "Melodee", "install": "https://keremimo.github.io/melodee/"}); check("presets: a maker's installer page is named", g[1] == "keremimo.github.io/melodee" and g[1] in g[0], g); check("presets: an odd address is left out", fm1.presets({"name": "X", "install": "javascript:alert(1)"})[1] == "")
YES = False; reset(); a = app(); NAME = "SHRUB-V2.91"; a.add_path(put("SHRUB-V2.91.fwsc", package("FM-1_901", bytes(range(255)) * 81))); pump(a); check("Shrub 2: said before installing", "no presets built in" in a.note.get_text() and "nobody has checked" in a.note.get_text(), a.note.get_text()); a.install(); pump(a); check("  and in the question, before writing", asked and "no presets built in" in asked[-1][1] and "What will be written" in asked[-1][1] and state().startswith("dl"), asked)
YES = True; a.install(); pump(a); check("  and after installing, where to get them", "shrub.audio/editor/install" in a.sub.get_text() and "is installed" in a.state.get_text(), a.sub.get_text()); a.win.destroy()
YES = False; reset(); a = app(); choose(a, "tt"); a.install(); pump(a); check("other firmware: general advice in the question", asked and "check the maker's page" in asked[-1][1], asked); a.win.destroy()
print(f"{ok} passed, {bad} failed")

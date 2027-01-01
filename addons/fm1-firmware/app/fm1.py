#!/usr/bin/python3
"""FM-1 Firmware: keep firmware for the M-VAVE FM-1 on this device and switch between them, with or without the internet.
Firmware list: The Firmware Hub, https://thefirmwarehub.com (CC BY 4.0). Files come from each maker's own releases and must match the list's SHA-256.
Reading and writing the FM-1 is done by M-Flasher (MIT, Julius Vitkauskas). Not made or endorsed by M-VAVE."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import binascii, hashlib, re, select, shutil, subprocess, urllib.error, urllib.request
from frostui import *

HOME = os.path.expanduser("~"); LIB = os.path.join(HOME, "FM-1", "Firmware"); BACKUPS = os.path.join(HOME, "FM-1", "Backups"); LIST = os.path.join(HOME, ".config", "permafrost", "fm1-list.json")
FLASHER = os.environ.get("FM1_FLASHER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "m-flasher")); HUB = "https://thefirmwarehub.com"; UA = "fm1-firmware-manager/1.0"; DAY = 86400
KINDS = {"": "Everything", "have": "On this device", "synth": "Synths", "groove": "Grooveboxes", "drums": "Drum machines", "chords": "Chords", "tracker": "Trackers", "other": "Other"}
V16 = {"id": "official", "name": "Official firmware", "author": "M-VAVE", "version": "latest", "what": "M-VAVE's own current firmware. V16 came out in October 2026. M-VAVE publishes no fingerprint for it, so the file is only checked by the installer. V16 replaces the older firmware's sounds, so going back to V15 needs a backup made while V15 was installed.",
       "url": "https://yms-file-store.oss-cn-hongkong.aliyuncs.com/software/firmware/FM-1.fwsc", "sha256": None, "kind": "synth", "chip": "any", "official": True, "site": "https://www.m-vave.com/download"}
def stock(c): return {"id": "official-v15", "name": "Official firmware V15", "author": "M-VAVE", "version": "15", "what": "The previous official firmware. Many custom firmwares expect the FM-1 to have had V15 at some point, and it is the usual way back.",
       "url": c["source"].replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/"), "sha256": c["sha256"], "size": c["size"], "kind": "synth", "chip": "old", "official": True, "site": c["source"]}

def fetch(url, limit, step=None, accept=None):
    q = urllib.request.Request(url, headers={"User-Agent": UA, **({"Accept": accept} if accept else {})})
    with urllib.request.urlopen(q, timeout=20) as r:
        if not r.url.startswith("https://"): raise IOError("The download was sent somewhere unsafe")
        n = int(r.headers.get("Content-Length") or 0); b = bytearray()
        while d := r.read(65536):
            b += d
            if len(b) > limit: raise IOError("That file is far bigger than a firmware should be")
            step and n and step(len(b) / n)
        return bytes(b)
def word(f): return f if isinstance(f, list) else [f]
def path_of(f): return os.path.join(LIB, re.sub(r"[^\w.-]", "_", f"{f['id']}-{f['version'] or 'x'}.fwsc"))

def presets(f):
    """(what to know about presets before installing, where to get them). This app writes only the firmware; some makers add the presets separately."""
    t = f["name"] + (" " + (f.get("what") or "") if f.get("own") else "") # for an added file, its original name is in "what"
    if re.search(r"(?<![a-z])shrub(?![a-z])", t, re.I):
        v = re.search(r"shrub[\s_-]*v?[\s_]*(\d+)\.(\d+)", t, re.I)
        if v and (int(v[1]), int(v[2])) < (2, 1): return "", "" # built in until 2.01
        return "Shrub 2.01 and later have no presets built in, and this app installs only the firmware, so the FM-1 may end up with none. Shrub's own installer adds its 100 factory presets. It needs the internet and Chrome or Edge: shrub.audio/editor/install", "shrub.audio/editor/install"
    u = f.get("install") or ""
    if re.fullmatch(r"https://[\w./#~%-]{4,120}", u): u = u[8:].rstrip("/"); return f"The maker of {f['name']} has an installer page, which may also add presets or sounds. This app installs only the firmware. If anything is missing afterwards, see {u}", u
    return ("" if f.get("official") else "Some firmwares add their presets separately, and this app installs only the firmware. If you need presets, check the maker's page first."), ""

def enc(b, key=0xFFFF): # the file format's own scrambling; undoes itself
    o = bytearray()
    for x in b: o.append(x ^ key & 255); key = key << 1 & 0xFFFF ^ (0x1021 if key & 0x8000 else 0)
    return bytes(o)
def read_package(raw):
    """What a .fwsc file says it is, for example "FM-1_481000400". Raises ValueError if it is not one or is damaged (the same checks M-Flasher makes)."""
    n16 = lambda b, i: int.from_bytes(b[i:i + 2], "little"); n32 = lambda b, i: int.from_bytes(b[i:i + 4], "little"); crc = lambda b: binascii.crc_hqx(b, 0)
    no, broken = ValueError("This is not a firmware file the FM-1 can use. It should be a .fwsc file."), ValueError("This firmware file is damaged or incomplete. Try downloading it again.")
    if len(raw) < 4096: raise no
    head = enc(raw[:47] + raw[48:65])
    if crc(head[2:]) != n16(head, 0): raise no
    size, count = n32(head, 4), n16(head, 8); n = len(raw) - size
    if not 20 <= n <= len(raw) // 48: raise broken
    ident = ""
    for i in range(n):
        if (m := raw[i * 48 + 47]) == 0x7D: break
        ident += chr((m - i - 1) & 255)
    image = b"".join(raw[i * 48:i * 48 + 47] for i in range(n)) + raw[n * 48:]; table = image[64:64 + 80 * count]
    if len(table) != 80 * count or crc(table) != n16(head, 2): raise broken
    flash = False
    for i in range(count):
        e = enc(table[i * 80:i * 80 + 80]); kind, off, ln = n16(e, 0), n32(e, 8), n32(e, 12); data = image[off:off + ln]
        if off + ln > len(image): raise broken
        main = kind == 0 and e[64:].split(b"\0")[0] == b"flash.bin"
        if (main or kind == 101) and crc(data) != n16(e, 4): raise broken
        flash = flash or main
    if not flash or not ident.isprintable() or not ident: raise no
    return ident

class Flasher:
    """Runs M-Flasher and stops at its own question, so nothing is written before the person has seen the plan"""
    def run(self, *a, on=None, confirm=None, limit=600):
        p = subprocess.Popen([FLASHER, *a], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, "RUST_BACKTRACE": "0"}); out = b""; end = time.time() + limit
        while True:
            if select.select([p.stdout], [], [], .5)[0]:
                d = os.read(p.stdout.fileno(), 4096)
                if not d: break
                out += d; on and on(re.split(r"[\r\n]", out.decode(errors="replace").rstrip())[-1])
                if out.rstrip().endswith(b'Type "yes" to write:'):
                    yes = bool(confirm and confirm(out.decode(errors="replace"))); p.stdin.write(b"yes\n" if yes else b"no\n"); p.stdin.flush(); out += b"\n"; end = time.time() + limit
                    if yes: on and on("Writing. Do not unplug.")
            elif time.time() > end: # never kill it part way through a write: just stop waiting
                raise TimeoutError("The FM-1 stopped answering. Leave it plugged in for a minute, then try Connect again.")
        t = out.decode(errors="replace")
        if p.wait(): raise RuntimeError(re.sub(r"^(error|refused):?\s*", "", [l for l in t.replace("\r", "\n").splitlines() if l.strip()][-1] if t.strip() else "The installer failed", flags=re.I))
        return t

class App:
    def __init__(self):
        self.w, self.f, self.unit, self.chip, self.sel, self.now = Worker(), Flasher(), None, None, None, ""; self.cat, self.when = [], 0; win = self.win = main_window("FM-1 Firmware"); os.makedirs(LIB, exist_ok=True); os.makedirs(BACKUPS, exist_ok=True)
        self.state = label("FM-1 not connected", "title"); self.sub = label("Plug the FM-1 straight into the USB port, not through a hub", "dim", wrap=True); self.conn = button("Connect", self.connect, "main"); self.back = button("Back up now", self.backup); self.rest = button("Restore a backup...", self.restore); self.done = button("Finish and restart FM-1", self.finish)
        info = box(self.state, self.sub, v=True, gap=2); top = css(box(info, self.conn, self.back, self.rest, self.done, gap=10, expand=(info,)), "bar")
        self.find = Gtk.SearchEntry(placeholder_text="Search firmware"); self.find.connect("search-changed", lambda *_: self.refilter()); self.kind = Gtk.ComboBoxText(); [self.kind.append(k or "all", t) for k, t in KINDS.items()]; self.kind.set_active(0); self.kind.connect("changed", lambda *_: self.refilter())
        self.beta = Gtk.CheckButton(label="Show test versions"); self.beta.connect("toggled", lambda *_: self.refilter()); self.upd = button("Update list", self.update); self.imp = button("Add a file...", self.add_file, tip="Add a .fwsc firmware file that is not on the list")
        bar = box(self.find, self.kind, self.beta, self.upd, self.imp, expand=(self.find,)); bar.set_border_width(12); self.list = Gtk.ListBox(); self.list.connect("row-selected", self.pick); self.list.set_filter_func(self.keep); sc = scroll(self.list); e = label("Nothing matches.", "dim", x=.5); e.set_margin_top(24); e.show(); self.list.set_placeholder(e)
        self.more = label("", wrap=True); self.reveal = button("Show them", lambda: self.beta.set_active(True), "small"); self.hint = css(box(self.more, self.reveal, expand=(self.more,)), "bar"); self.hint.show_all(); self.hint.set_no_show_all(True); self.hint.hide(); ls = box(self.hint, sc, v=True, gap=0, expand=(sc,)); ls.set_size_request(480, -1)
        self.t = label("", "big", wrap=True); self.by = label("", "dim", wrap=True); self.txt = label("Choose a firmware on the left.", wrap=True); self.note = label("", "warn", wrap=True); self.note.set_no_show_all(True); self.link = Gtk.LinkButton(uri=HUB, label=""); self.link.set_halign(Gtk.Align.START); self.link.set_no_show_all(True)
        self.get = button("Download", self.download); self.put = button("Install on FM-1", self.install, "main"); self.rm = button("Remove download", self.remove); d = box(self.t, self.by, self.txt, self.note, box(self.get, self.put, self.rm), self.link, v=True, gap=12); d.set_border_width(16); ds = scroll(d)
        self.msg = label("", "dim"); self.msg.set_ellipsize(Pango.EllipsizeMode.END); self.prog = Gtk.ProgressBar(); self.prog.set_valign(Gtk.Align.CENTER); self.prog.set_size_request(240, -1); self.credit = label("Firmware list: The Firmware Hub, https://thefirmwarehub.com (CC BY 4.0)", "dim")
        foot = css(box(self.msg, self.prog, self.credit, gap=14, expand=(self.msg,)), "bar"); mid = box(ls, ds, gap=0, expand=(ds,)); win.add(box(top, bar, mid, foot, v=True, gap=0, expand=(mid,))); win.connect("delete-event", lambda *_: self.writing())
        self.busy_write = False; self.load(); self.sense(); GLib.idle_add(lambda: (time.time() - self.when > DAY and self.update(quiet=True), False)[1])
    def writing(self):
        if self.busy_write: tell(self.win, "The FM-1 is being written", "Wait until it finishes. Stopping now could leave the FM-1 unable to start."); return True
        return False
    # --- the list
    def load(self):
        try: j = json.load(open(LIST)); self.when = j["when"]; c = j["list"]; self.cat = [stock(c["stock"]), dict(V16)] + [x for x in c["firmwares"] if "m-vave-fm-1" in x.get("devices", [])]
        except (OSError, ValueError, KeyError): self.cat = [dict(V16)]
        try: self.mine = json.load(open(os.path.join(LIB, "library.json")))
        except (OSError, ValueError): self.mine = {}
        self.mine = {p: f for p, f in self.mine.items() if os.path.exists(os.path.join(LIB, p))}; listed = {os.path.basename(path_of(f)) for f in self.cat}; ids = {f["id"] for f in self.cat}
        old = [f if f.get("own") else {**f, "older": True, "gone": f["id"] not in ids} for p, f in self.mine.items() if p not in listed]; keep = self.sel and os.path.basename(path_of(self.sel)); [r.destroy() for r in self.list.get_children()]
        rank = lambda f: (not f.get("official"), -(f.get("installs") or 0), f["name"].lower())
        for f in [f for f in old if f.get("own")] + sorted(self.cat, key=rank) + [f for f in old if not f.get("own")]:
            have = os.path.basename(path_of(f)) in self.mine; n = label(f["name"] + ("  (older version)" if f.get("older") and not f.get("gone") else ""), "title"); n.set_ellipsize(Pango.EllipsizeMode.END); s = label(f"{f['author']}, version {f['version'] or 'unknown'}" + (", test version" if f.get("beta") else ""), "dim"); s.set_ellipsize(Pango.EllipsizeMode.END)
            ns = box(n, s, v=True, gap=2); h = box(ns, label("On this device" if have else "", "good"), gap=8, expand=(ns,)); h.set_border_width(9); r = Gtk.ListBoxRow(); r.f, r.have = f, have; r.hay = f"{f['name']} {f['author']} {f.get('what') or ''}".lower(); r.add(h); self.list.add(r)
            if keep and os.path.basename(path_of(f)) == keep: self.list.select_row(r)
        self.list.show_all(); self.upd.set_tooltip_text(time.strftime("Last updated %d %B, %H:%M", time.localtime(self.when)) if self.when else "Never updated"); self.refilter()
    def refilter(self): # and say so when test versions that fit the search are being left out
        self.list.invalidate_filter(); n = 0 if self.beta.get_active() else sum(not self.keep(r) and self.keep(r, True) for r in self.list.get_children()); every = not self.find.get_text().strip() and self.kind.get_active_id() in ("all", None)
        self.more.set_text(f"{n} test version{'s are' if n > 1 else ' is'} hidden" if every else f"{n} test version{'s' if n > 1 else ''} also match{'' if n > 1 else 'es'}"); self.reveal.set_label("Show them" if n > 1 else "Show it"); self.hint.set_visible(n > 0)
    def keep(self, r, beta=False):
        k = self.kind.get_active_id(); f = r.f
        if k == "have" and not r.have or k not in ("all", "have", None) and k not in word(f.get("kind")): return False
        return (r.have or beta or not f.get("beta") or self.beta.get_active()) and all(x in r.hay for x in self.find.get_text().lower().split())
    def update(self, quiet=False):
        if self.when and time.time() - self.when < DAY: return tell(self.win, "The list is up to date", "It is updated at most once a day, as its makers ask.")
        def get():
            b = fetch(HUB + "/catalog.json", 40_000_000, self.frac); c = json.loads(b)
            if len(c["firmwares"]) < 5: raise ValueError("The list arrived incomplete")
            os.makedirs(os.path.dirname(LIST), exist_ok=True); json.dump({"when": time.time(), "list": {k: c[k] for k in ("license", "updated", "firmwares", "stock")}}, open(LIST + ".new", "w")); os.replace(LIST + ".new", LIST)
        self.job("Updating the list...", get, lambda _: self.load(), quiet="Offline. Showing what is saved on this device." if quiet else None)
    def pick(self, lb, r):
        self.sel = f = r.f if r else None
        if not f: return
        self.t.set_text(f["name"]); lic = f.get("lic"); self.by.set_text(f"{f['author'] if f.get('own') else 'By ' + f['author']}. Version {f['version'] or 'unknown'}" + (f", {f['date']}" if f.get("date") else "") + (f". Licence {lic}" if lic else "") + "."); self.txt.set_text(f.get("what") or "")
        n = [f["notice"]] if f.get("notice") else []
        if f.get("beta"): n.append("This is a test version.")
        if f.get("own"): n.append("You added this file yourself. The app checked that it is complete and made for the FM-1, but nobody has checked what it does. Only install it if you trust where it came from.")
        if f.get("gone"): n.append("This firmware is no longer on the list, which can mean a problem was found. It cannot be installed from here.")
        if (p := presets(f))[1] or f.get("own"): p[0] and n.append(p[0])
        if f.get("chip") == "old" and not f.get("official"): n.append("Not for FM-1s with the newer memory chip (sold from about autumn 2026). It is checked before installing.")
        if not self.url(f) and not f.get("own"): n.append("Its maker does not offer a file this app can download and check. Use the maker's page.")
        self.note.set_text("\n".join(n)); self.note.set_visible(bool(n)); u = f.get("source") or f.get("site") or (f"https://github.com/{f['repo']}" if f.get("repo") else None); self.link.set_visible(bool(u)); u and (self.link.set_uri(u), self.link.set_label("Maker's page")); self.sense()
    # --- downloads
    def url(self, f):
        if f.get("url"): return f["url"]
        if f.get("asset") and f.get("repo") and f.get("sha256") and not f.get("linkOnly") and not f.get("externalInstall"): return f"https://api.github.com/repos/{f['repo']}/releases/assets/{f['asset'].split()[0]}"
    def download(self):
        f = dict(self.sel); p = path_of(f)
        def get():
            b = fetch(self.url(f), 4_000_000, self.frac, None if f.get("url") else "application/octet-stream"); h = hashlib.sha256(b).hexdigest()
            if f["sha256"] and h != f["sha256"]: raise IOError("The file does not match its published fingerprint, so it was thrown away. The maker may have just changed it. Update the list tomorrow and try again.")
            if len(b) < 100_000: raise IOError("That is too small to be a firmware, so it was thrown away.")
            if not f["sha256"] and f["id"] == "official": f["version"] = "from " + time.strftime("%Y-%m-%d")
            f["sha256"] = h; q = path_of(f); open(q + ".part", "wb").write(b); os.replace(q + ".part", q); self.mine[os.path.basename(q)] = {k: v for k, v in f.items() if k not in ("fmhub", "provenance")}; self.save()
        self.job(f"Downloading {f['name']}...", get, lambda _: (self.load(), self.msg.set_text(f"{f['name']} is on this device and works offline")))
    def add_file(self):
        d = Gtk.FileChooserDialog(title="Add a firmware file", transient_for=self.win, action=Gtk.FileChooserAction.OPEN); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Add", Gtk.ResponseType.OK); d.set_current_folder(os.path.join(HOME, "Downloads")); x = Gtk.FileFilter(); x.set_name("FM-1 firmware (.fwsc)"); x.add_pattern("*.fwsc"); x.add_pattern("*.FWSC"); d.add_filter(x); r, p = d.run(), d.get_filename(); d.destroy()
        if r == Gtk.ResponseType.OK and p: self.add_path(p)
    def add_path(self, p):
        no = lambda t: tell(self.win, "This file was not added", t)
        try:
            if os.path.getsize(p) > 4_000_000: return no("It is far bigger than a firmware should be.")
            b = open(p, "rb").read(); ident = read_package(b)
        except ValueError as e: return no(str(e))
        except OSError as e: return no(f"It could not be read: {e.strerror}.")
        model, _, ver = ident.rpartition("_")
        if model not in ("FM-1", "MiniFM"): return no(f"It is made for the {model or ident}, not the FM-1.")
        h = hashlib.sha256(b).hexdigest(); f = next((f for f in self.mine.values() if f["sha256"] == h), None)
        if not f:
            f = next((dict(f) for f in self.cat if f.get("sha256") == h), None) # a file from the list, downloaded some other way
            if not f:
                n = ask_text(self.win, "Name this firmware", re.sub(r"[_\s]+", " ", os.path.splitext(os.path.basename(p))[0]).strip()[:60], ok="Add", hint=f"The file says it is {ident}.")
                if not n: return
                f = {"id": "own-" + h[:12], "name": n[:60], "author": "Added by you", "version": ver[:20], "date": time.strftime("%Y-%m-%d"), "what": f"From the file {os.path.basename(p)}. It says it is {ident}.", "sha256": h, "size": len(b), "kind": "other", "chip": "unknown", "own": True}
            try: q = path_of(f); open(q + ".part", "wb").write(b); os.replace(q + ".part", q)
            except OSError as e: return no(f"It could not be saved: {e.strerror}.")
            self.mine[os.path.basename(q)] = {k: v for k, v in f.items() if k not in ("fmhub", "provenance")}; self.save()
        self.find.set_text(""); self.kind.set_active(0); self.sel = f; self.load(); r = self.list.get_selected_row(); r and GLib.idle_add(lambda: (r.grab_focus(), False)[1]); self.msg.set_text(f"{f['name']} is on this device and works offline")
    def save(self): j = os.path.join(LIB, "library.json"); json.dump(self.mine, open(j + ".new", "w")); os.replace(j + ".new", j)
    def remove(self):
        f = self.sel; p = os.path.basename(path_of(f))
        if ask(self.win, "Remove this download?", f"{f['name']} {f['version']} will be deleted from this device. " + ("To use it again you need the original file." if f.get("own") else "You can download it again later if it is still offered.") + " This does not change the FM-1.", ok="Remove", danger=True): os.remove(os.path.join(LIB, p)); self.mine.pop(p, None); self.save(); self.load(); self.sense()
    # --- the FM-1
    def connect(self):
        def go():
            t = self.f.run("find", limit=20); rows = [l.split("\t") for l in t.splitlines() if "\t" in l]
            if not any(r[0] not in ("midi", "midi?") for r in rows):
                if any(r[0] == "midi" for r in rows): self.say("Switching the FM-1 to its install mode..."); self.f.run("download-mode", on=self.say, limit=60)
                elif m := [r for r in rows if r[0] == "midi?"]:
                    names = [r[1].split(" (not recog")[0] for r in m]; n = self.on_screen(lambda: self.choose(names))
                    if not n: return None
                    self.brain("fm1_is", id=n); self.say("Switching the FM-1 to its install mode..."); self.f.run("download-mode", "--port", n, on=self.say, limit=60)
                else: raise RuntimeError("No FM-1 found. Turn it on and plug it straight into the USB port with a data cable. If its screen stays black, hold OCT- and OCT+ for 5 seconds, or see the recovery guide on M-Flasher's page.")
                for _ in range(40):
                    if any(l.split("\t")[0] not in ("midi", "midi?") for l in self.f.run("find", limit=20).splitlines() if "\t" in l): break
                    time.sleep(.5)
            return self.f.run("info", "--backup-dir", BACKUPS, on=self.say, limit=180)
        def ok(t):
            if not t: return
            info = {k.strip(): v for k, v in re.findall(r"^  ([a-z][a-z ]{10}) (.+)$", t, re.M)}; self.unit = t; m = re.search(r"flash chip 0x\w+ \((new|old)\)", t); self.chip = m and m[1]
            self.now = info.get("firmware", "unknown"); self.boot = info.get("bootloader", "unknown"); self.state.set_text("FM-1 connected"); self.sub.set_text(f"Installed: {self.now}" + (f". Memory chip: {'newer' if self.chip == 'new' else 'original'} type" if self.chip else "")); self.sense()
        self.job("Looking for the FM-1...", go, ok, flash=True)
    def brain(self, cmd, **k): # tell the MIDI engine which device is the FM-1, so MIDI Brain keeps its settings when the firmware changes its name
        e = Engine(); e.cmd(cmd, **k); e.s and e.s.close()
    def choose(self, names): return names[0] if len(names) == 1 and ask(self.win, "Is this the FM-1?", f"“{names[0]}” is connected but not recognised, which is normal for some firmwares. Continue only if it is your FM-1.", ok="Yes, it is the FM-1") else self.pick_name(names) if len(names) > 1 else None
    def pick_name(self, names):
        d = Gtk.Dialog(title="Which one is the FM-1?", transient_for=self.win, modal=True); c = Gtk.ComboBoxText(); [c.append_text(n) for n in names]; c.set_active(0); a = d.get_content_area(); a.set_border_width(18); a.set_spacing(12); a.add(label("Which one is the FM-1?", "title")); a.add(c); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Use this one", Gtk.ResponseType.OK); d.show_all(); r, n = d.run(), c.get_active_text(); d.destroy(); return n if r == Gtk.ResponseType.OK else None
    def on_screen(self, fn): # ask something from the background and wait for the answer
        q = queue.Queue(); GLib.idle_add(lambda: (q.put(fn()), False)[1]); return q.get()
    def confirm(self, title, extra=""):
        def c(t):
            plan = t[t.rfind("\n\n") + 1:].replace('Type "yes" to write:', "").strip(); warn = [l[9:] for l in t.splitlines() if l.startswith("WARNING: ")]
            ok = self.on_screen(lambda: ask(self.win, title, extra + ("\n\nPlease note:\n" + "\n".join("• " + w for w in warn) if warn else "") + "\n\nWhat will be written:\n" + "\n".join(l for l in plan.splitlines() if not l.startswith("WARNING: "))[:3000] + "\n\nA full backup has been saved. Do not unplug or turn off the FM-1 until it says it is finished.", ok="Write to FM-1", danger=True)); self.busy_write = ok; self.agreed = ok; ok and self.brain("fm1_next"); return ok
        return c
    def install(self):
        f = self.sel; p = path_of(f)
        if hashlib.sha256(open(p, "rb").read()).hexdigest() != self.mine[os.path.basename(p)]["sha256"]: return tell(self.win, "This download is damaged", "Remove it and download it again. Nothing was changed on the FM-1.")
        if self.chip != "old" and f.get("chip") == "old" and not (f.get("official") and self.chip is None): return tell(self.win, "Not safe for this FM-1", f"{f['name']} does not support the newer memory chip in this FM-1, or the chip could not be identified. Installing it could lose your sounds and block later installs. Nothing was changed.")
        self.agreed = False; pre, page = presets(f)
        def go(): self.keep_backup(); return self.f.run("firmware", p, "--backup-dir", BACKUPS, "--restart", on=self.say, confirm=self.confirm(f"Install {f['name']}?", f"This replaces {self.now}. Sounds and projects saved on the FM-1 usually do not carry over. Restoring the backup brings both back." + ("\n\n" + pre if pre else "") + ("\n\nThis FM-1 has the newer memory chip, and the app cannot tell whether this file supports it. If it does not, you could lose your sounds and be unable to install anything else from the FM-1 itself. Ask its maker first." if f.get("chip") == "unknown" and self.chip != "old" else "") + self.risk()))
        self.job(f"Preparing {f['name']}...", go, lambda t: self.after(f"{f['name']} is installed", "The FM-1 has restarted." + (f" No presets? See {page}" if page else ""), t), flash=True)
    def risk(self): return "" if "m-bootloader" in self.boot.lower() else "\n\nThis FM-1 has its original bootloader. If a firmware does not start at all, the FM-1 may not be reachable from its own keys, and getting it back can then need a small extra device (a Raspberry Pi Pico). Firmware on this list is meant for the FM-1, so this is unlikely, but it is possible."
    def keep_backup(self): self.say("Backing up the FM-1..."); d = os.path.join(BACKUPS, time.strftime("%Y-%m-%d %H.%M.%S ") + re.sub(r"[^\w.-]+", "-", self.now)[:40]); os.makedirs(d); self.f.run("backup", d, "--backup-dir", BACKUPS, on=self.say, limit=180); self.check(d); return d
    def check(self, d):
        b = [x for x in os.listdir(d) if x.endswith(".bin")]
        if not b or os.path.getsize(os.path.join(d, b[0])) != 1048576: raise IOError("The backup did not save completely, so nothing was written to the FM-1.")
    def backup(self): self.job("Backing up the FM-1...", self.keep_backup, lambda d: tell(self.win, "Backup finished", f"The firmware, sounds and projects on the FM-1 are saved in:\n{d}"), flash=True)
    def restore(self):
        d = Gtk.FileChooserDialog(title="Restore a backup", transient_for=self.win, action=Gtk.FileChooserAction.OPEN); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK); d.set_current_folder(BACKUPS); x = Gtk.FileFilter(); x.set_name("FM-1 backups"); x.add_pattern("*.bin"); d.add_filter(x); r, p = d.run(), d.get_filename(); d.destroy(); self.agreed = False
        if r == Gtk.ResponseType.OK and p: self.job("Preparing the backup...", lambda: (self.keep_backup(), self.f.run("restore", p, "--keep-bootloader", "--backup-dir", BACKUPS, "--restart", on=self.say, confirm=self.confirm("Restore this backup?", f"The FM-1 goes back to exactly how it was in “{os.path.basename(os.path.dirname(p))}”: its firmware, sounds and projects.")))[1], lambda t: self.after("The backup is restored", "The FM-1 has restarted.", t), flash=True)
    def finish(self): self.job("Restarting the FM-1...", lambda: self.f.run("restart", on=self.say, limit=90), lambda _: self.after("The FM-1 is ready to play", "You can unplug it."), flash=True)
    def after(self, title, text, t=None): # t is what the installer said, for anything that writes
        self.busy_write = False
        if t is not None and "Nothing written." in t: self.msg.set_text("Nothing was written"); return
        if t is not None and not self.agreed: title, text = "Nothing needed changing", "The FM-1 already had exactly this, so nothing was written. It has restarted."
        self.unit = None; self.state.set_text(title); self.sub.set_text(text); self.sense()
    # --- plumbing
    def say(self, t):
        if t.startswith('Type "yes"'): t = "Waiting for you"
        GLib.idle_add(lambda: (self.msg.set_text(t.strip()), self.prog.pulse() if not (m := re.search(r"(\d+)%", t)) else self.prog.set_fraction(int(m[1]) / 100), False)[2])
    def frac(self, x): GLib.idle_add(lambda: (self.prog.set_fraction(min(1, x)), False)[1])
    def job(self, text, fn, done=None, quiet=None, flash=False):
        self.msg.set_text(text)
        def work():
            if not flash: return fn()
            with Held("FM-1"):
                try: return fn()
                finally: self.busy_write and self.brain("fm1_next", on=False) # finished or failed: whatever is plugged in from now on is not the FM-1
        def ok(r): self.msg.set_text(""); self.prog.set_fraction(0); done and done(r); self.sense()
        def bad(e):
            was, self.busy_write = self.busy_write, False; self.prog.set_fraction(0); self.sense()
            if quiet: return self.msg.set_text(quiet)
            self.msg.set_text("Stopped"); offline = isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError)
            tell(self.win, "That did not work", "This needs the internet, and this tablet is offline. Firmware already on this device still works." if offline else str(e) + ("\n\nThe FM-1 was being written. Leave it plugged in and turned on, press Connect, then restore the backup that was just made." if was else ""))
        self.w.do(work, ok, bad); self.sense()
    def sense(self):
        free = not self.w.busy or True; tool = os.access(FLASHER, os.X_OK); f = self.sel; have = bool(f) and os.path.basename(path_of(f)) in self.mine; b = self.w.busy > 0
        self.conn.set_sensitive(tool and not b); self.imp.set_sensitive(not b); [x.set_sensitive(bool(self.unit) and not b) for x in (self.back, self.rest, self.done)]; self.get.set_sensitive(bool(f) and not have and not b and not f.get("older") and bool(self.url(f))); self.put.set_sensitive(have and bool(self.unit) and not b and not f.get("gone")); self.rm.set_sensitive(have and not b)
        self.put.set_tooltip_text(None if self.unit else "Connect the FM-1 first")
        if not tool: self.sub.set_text("The installer part is missing, so firmware can be downloaded but not installed yet")

if __name__ == "__main__": setup("frost-fm1"); run(App().win)

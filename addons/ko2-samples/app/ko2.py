#!/usr/bin/python3
"""KO II Samples: manage the sounds on a Teenage Engineering EP-133 K.O. II, without the internet.
Talks to the KO II with the EP SysEx project's library (epsysex, MIT, Kevin Morrill). Not made or endorsed by Teenage Engineering."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctypes as C, ctypes.util, io, re, subprocess, tempfile, wave, zipfile
import numpy as np
from frostui import *
from epsysex.fileclient import FileClient
from epsysex.sysex import DebugFrameError, StatusRejectionError

RATE, SLOTS = 46875, 999
RATES = ((46875, "Best quality (46.9 kHz)"), (32000, "Smaller (32 kHz)"), (26250, "Smaller still (26 kHz)"), (11025, "Tiny and gritty (11 kHz)"))
HOME = os.path.expanduser("~"); BACKUPS = os.path.join(HOME, "KO II Backups")

# ---------- sound files ----------
class _Info(C.Structure): _fields_ = [("frames", C.c_int64), ("rate", C.c_int), ("channels", C.c_int), ("format", C.c_int), ("sections", C.c_int), ("seekable", C.c_int)]
def load_audio(path):
    """Any WAV, AIFF, FLAC, OGG or MP3 as (samples x channels, rate)."""
    s = C.CDLL(ctypes.util.find_library("sndfile") or "libsndfile.so.1"); s.sf_open.restype = C.c_void_p; s.sf_open.argtypes = [C.c_char_p, C.c_int, C.POINTER(_Info)]; s.sf_strerror.restype = C.c_char_p; s.sf_strerror.argtypes = [C.c_void_p]
    s.sf_readf_float.restype = C.c_int64; s.sf_readf_float.argtypes = [C.c_void_p, C.c_void_p, C.c_int64]; s.sf_close.argtypes = [C.c_void_p]
    i = _Info(); f = s.sf_open(os.fsencode(path), 0x10, C.byref(i))
    if not f: raise ValueError(f"{os.path.basename(path)}: not a sound file this app can read")
    try:
        if i.frames > i.rate * 1200: raise ValueError(f"{os.path.basename(path)} is longer than 20 minutes")
        a = np.zeros((max(i.frames, 0), i.channels), np.float32); n = s.sf_readf_float(f, a.ctypes.data, i.frames)
    finally: s.sf_close(f)
    if n <= 0: raise ValueError(f"{os.path.basename(path)} is empty")
    return a[:n], i.rate
def resample(a, src, dst):
    if src == dst or not len(a): return a
    pad = 512; x = np.pad(a, ((pad, pad), (0, 0))); n = len(x); m = int(round(n * dst / src)); f = np.fft.rfft(x, axis=0); k = m // 2 + 1; g = np.zeros((k, a.shape[1]), complex); c = min(k, len(f)); g[:c] = f[:c]
    if dst < src: w = max(1, c // 50); g[c - w:c] *= np.linspace(1, 0, w)[:, None] # soft edge, less ringing
    y = np.fft.irfft(g, m, axis=0) * (m / n); p = int(round(pad * dst / src)); return y[p:p + int(round(len(a) * dst / src))].astype(np.float32)
def prepare(a, src, dst=RATE, mono=True, normal=False, start=0.0, end=1.0):
    a = a[int(len(a) * start):max(int(len(a) * start) + 1, int(len(a) * end))]
    a = a[:, :2] if a.shape[1] > 2 else a
    if mono and a.shape[1] > 1: a = a.mean(axis=1, keepdims=True)
    a = resample(a, src, dst); p = float(np.abs(a).max()) if len(a) else 0
    if p > 0 and (normal or p > 1): a = a * (.985 / p)
    return (np.clip(a, -1, 1) * 32767).round().astype("<i2").tobytes(), a.shape[1]
def wav_bytes(pcm, rate, ch):
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(ch); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm); w.close(); return b.getvalue()
def safe(n): return re.sub(r"[^\w .()+-]", "_", n).strip(" .") or "sound"
def clean(n): return (n.encode("ascii", "ignore").decode().strip() or "sound")[:20]
def size(n): return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} KB"

# ---------- the KO II ----------
class Ko2:
    def __init__(self): self.c = FileClient(port_hint=os.environ.get("KO2_PORT") or None, lock_owner="permafrost")
    def fresh(self): self.c.input_name = self.c.output_name = None; return self.c
    def sounds(self):
        out = {}
        for n in self.fresh().list_sounds(): out[int(n["id"])] = {"slot": int(n["id"]), "size": int(n["size"]), "name": re.sub(r"\.(pcm|wav)$", "", n["name"], flags=re.I), "rate": RATE, "ch": 1, "known": False}
        return out
    def details(self, s): # name, rate and channels live in a second place on the KO II
        m = self.c.get_sample_metadata(s["slot"]); s.update(name=str(m.get("name") or s["name"]), rate=int(m.get("samplerate") or RATE), ch=int(m.get("channels") or 1), meta=m, known=True); return s
    def read(self, slot): return self.c.read_sound(slot)[0]
    def write(self, slot, pcm, name, rate, ch, extra=None):
        self.c.upload_sound(slot, pcm, name=clean(name), samplerate=rate, channels=ch, extra_metadata=extra)
        if self.c.stat_sound(slot)["byteSize"] != len(pcm) or self.c.read_sound(slot)[0] != pcm: raise IOError(f"Slot {slot} did not read back the same. Send it again.")
    def projects(self): return sorted((n["id"] - 3000) // 1000 + 1 for n in self.c.list_nodes(2000) if n["id"] >= 3000)

KEEP = ("sample.start", "sample.end", "sound.loopstart", "sound.loopend", "sound.amplitude", "sound.playmode", "sound.pan", "sound.pitch", "sound.rootnote", "time.mode", "sound.bpm", "sound.bars", "envelope.attack", "envelope.release")
def keep(m):
    """The parts of a sound's settings worth carrying along, in the form the KO II accepts back"""
    e = {k: m[k] for k in KEEP if k in m}
    for k in ("sound.playmode", "time.mode"):
        if k in e and not isinstance(e[k], str): e.pop(k)
    if "envelope.release" not in e: e.pop("sound.playmode", None)
    return e
def backup(k, path, step):
    """Everything, as a .pak: the same layout the maker's own backups use"""
    s = k.sounds(); pj = k.projects(); total = len(s) + len(pj); tmp = path + ".part"; n = 0; index = {}
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in pj: step(n / total, f"Project {p}"); z.writestr(zipfile.ZipInfo(f"/projects/P{p:02d}.tar"), k.c.read_project_archive(p)[0]); n += 1
        for i in sorted(s):
            d = k.details(s[i]); step(n / total, f"{i:03d} {d['name']}"); pcm = k.read(i)
            if len(pcm) != d["size"]: raise IOError(f"Slot {i} did not read completely")
            z.writestr(zipfile.ZipInfo(f"/sounds/{i:03d} {safe(d['name'])}.wav"), wav_bytes(pcm, d["rate"], d["ch"])); index[str(i)] = {"name": d["name"], "rate": d["rate"], "ch": d["ch"], "extra": keep(d["meta"])}; n += 1
        t = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        z.writestr(zipfile.ZipInfo("/meta.json"), json.dumps({"info": "teenage engineering - pak file", "pak_version": 1, "pak_type": "user", "pak_release": "1.2.0", "device_name": "EP-133", "device_sku": "TE032AS001", "device_version": "2.5.1", "generated_at": t, "author": "Permafrost KO II Samples", "base_sku": "TE032AS001"}))
        z.writestr(zipfile.ZipInfo("/permafrost.json"), json.dumps(index))
    with zipfile.ZipFile(tmp) as z:
        if z.testzip(): raise IOError("The backup file did not save properly")
    os.replace(tmp, path); return len(s), len(pj)
def read_pak(path):
    snd, prj, idx = {}, {}, {}
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            b = n.lstrip("/")
            if m := re.fullmatch(r"projects/P(\d\d)\.tar", b): prj[int(m[1])] = n
            elif m := re.fullmatch(r"sounds/(\d{3}) (.+)\.wav", b, re.I): snd[int(m[1])] = (n, m[2])
            elif b == "permafrost.json": idx = json.loads(z.read(n))
    if not snd and not prj: raise ValueError("There are no KO II sounds or projects in that file")
    return snd, prj, idx
def restore(k, path, projects, step):
    snd, prj, idx = read_pak(path); have = k.sounds(); total = len(snd) + (len(prj) if projects else 0); n = skipped = 0
    with zipfile.ZipFile(path) as z:
        for i, (entry, name) in sorted(snd.items()):
            step(n / total, f"{i:03d} {name}"); n += 1
            with wave.open(io.BytesIO(z.read(entry))) as w: pcm, r, ch, wd = w.readframes(w.getnframes()), w.getframerate(), w.getnchannels(), w.getsampwidth()
            if wd != 2: raise ValueError(f"Slot {i} in the backup is not 16-bit")
            x = idx.get(str(i), {})
            if i in have and have[i]["size"] == len(pcm) and k.read(i) == pcm: skipped += 1; continue
            k.write(i, pcm, x.get("name", name), r, ch, x.get("extra"))
        if projects:
            for p, entry in sorted(prj.items()):
                step(n / total, f"Project {p}"); n += 1; t = z.read(entry); k.c.write_project_archive(p, t); b = k.c.read_project_archive(p)[0]
                if b != t: raise IOError(f"Project {p} did not read back the same. Stop using it and restore again.")
                k.c.reload_project(p)
    return len(snd), skipped, len(prj) if projects else 0

# ---------- the window ----------
class Trim(Gtk.Dialog):
    """Look at a sound before sending it: trim, level, size"""
    def __init__(self, app, path, slot):
        super().__init__(title="Add sound", transient_for=app.win, modal=True); self.set_default_size(900, -1); self.a, self.r = load_audio(path); self.s, self.e, self.grab = 0.0, 1.0, None; c = self.get_content_area(); c.set_border_width(16); c.set_spacing(12)
        self.name = Gtk.Entry(text=clean(os.path.splitext(os.path.basename(path))[0])); self.name.set_max_length(20); self.slot = Gtk.SpinButton.new_with_range(1, SLOTS, 1); self.slot.set_value(slot)
        self.view = Gtk.DrawingArea(); self.view.set_size_request(860, 190); self.view.connect("draw", self.draw); self.drag = Gtk.GestureDrag.new(self.view); self.drag.connect("drag-begin", self.press); self.drag.connect("drag-update", lambda g, dx, dy: self.move(self.x0 + dx))
        self.mono = Gtk.CheckButton(label="Mono (half the space)"); self.mono.set_active(True); self.mono.set_sensitive(self.a.shape[1] > 1); self.norm = Gtk.CheckButton(label="Make as loud as possible"); self.rate = Gtk.ComboBoxText(); [self.rate.append(str(r), t) for r, t in RATES]; self.rate.set_active(0); self.info = label("", "dim")
        for w, sig in ((self.mono, "toggled"), (self.rate, "changed")): w.connect(sig, lambda *_: self.count())
        c.add(box(label("Name"), self.name, label("Slot"), self.slot, expand=(self.name,))); c.add(self.view); c.add(label("Drag near either end to trim.", "dim")); c.add(box(self.rate, self.mono, self.norm, gap=16)); c.add(box(button("Listen", self.listen), self.info, gap=14))
        self.add_button("Cancel", Gtk.ResponseType.CANCEL); css(self.add_button("Send to KO II", Gtk.ResponseType.OK), "main"); m = np.abs(self.a).max(axis=1); n = 860; e = np.linspace(0, len(m), n + 1).astype(int); self.peaks = [float(m[x:max(x + 1, y)].max()) if x < len(m) else 0 for x, y in zip(e, e[1:])]; self.count(); self.show_all()
    def opts(self): return dict(dst=int(self.rate.get_active_id()), mono=self.mono.get_active(), normal=self.norm.get_active(), start=self.s, end=self.e)
    def count(self): t = len(self.a) / self.r * (self.e - self.s); n = t * int(self.rate.get_active_id()) * 2 * (1 if self.mono.get_active() or self.a.shape[1] == 1 else 2); self.info.set_text(f"{t:.2f} seconds, {size(n)}"); self.view.queue_draw()
    def draw(self, w, c):
        W, H = w.get_allocated_width(), w.get_allocated_height(); c.set_source_rgb(.05, .08, .11); c.paint(); c.set_line_width(max(1, W / len(self.peaks)))
        for i, p in enumerate(self.peaks): x = (i + .5) / len(self.peaks); c.set_source_rgb(*((.56, .86, .94) if self.s <= x <= self.e else (.2, .3, .37))); c.move_to(x * W, H / 2 - p * H * .47 - .5); c.line_to(x * W, H / 2 + p * H * .47 + .5); c.stroke()
        c.set_source_rgb(1, 1, 1)
        for x in (self.s, self.e): c.rectangle(min(W - 3, x * W - 1), 0, 3, H); c.fill()
    def press(self, g, x, y): self.x0 = x; x /= self.view.get_allocated_width(); self.grab = "s" if abs(x - self.s) <= abs(x - self.e) else "e"; self.move(self.x0)
    def move(self, px):
        x = min(1, max(0, px / self.view.get_allocated_width()))
        if self.grab == "s": self.s = min(x, self.e - .002)
        else: self.e = max(x, self.s + .002)
        self.count()
    def listen(self): o = self.opts(); pcm, ch = prepare(self.a, self.r, **o); play_here(pcm, o["dst"], ch)

_player = None
def play_here(pcm, rate, ch):
    global _player
    if _player and _player.poll() is None: _player.terminate()
    f = os.path.join(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir()), "ko2-listen.wav"); open(f, "wb").write(wav_bytes(pcm, rate, ch)); _player = subprocess.Popen(["pw-play", f], stderr=subprocess.DEVNULL)

class App:
    def __init__(self):
        self.k, self.w, self.snd, self.cap, self.gen = Ko2(), Worker(), {}, 128e6, 0; win = self.win = main_window("KO II Samples"); self.connected = False
        self.head = label("Looking for the KO II...", "title"); self.meter = Gtk.ProgressBar(); self.meter.set_valign(Gtk.Align.CENTER); self.meter.set_size_request(200, -1); self.used = label("", "dim")
        self.find = Gtk.SearchEntry(placeholder_text="Search"); self.find.connect("search-changed", lambda *_: self.filt.refilter()); self.refresh_b = button("Refresh", self.refresh)
        self.all = Gtk.CheckButton(label="Show empty slots"); self.all.connect("toggled", lambda *_: self.fill())
        top = css(box(self.head, self.used, self.meter, self.find, self.all, self.refresh_b, gap=14, expand=(self.find,)), "bar")
        self.store = Gtk.ListStore(int, str, str, str, str); self.filt = self.store.filter_new(); self.filt.set_visible_func(lambda m, i, _: self.find.get_text().lower() in f"{m[i][0]:03d} {m[i][1]}".lower())
        self.tree = Gtk.TreeView(model=self.filt); self.tree.set_enable_search(False); self.tree.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE); self.tree.connect("row-activated", lambda *_: self.listen_ko())
        for i, (t, wd) in enumerate((("Slot", 70), ("Name", 330), ("Length", 90), ("Size", 90), ("Quality", 150))):
            r = Gtk.CellRendererText(ypad=9, xpad=8); col = Gtk.TreeViewColumn(t, r); col.set_min_width(wd); col.set_expand(i == 1)
            if i: col.add_attribute(r, "text", i)
            else: col.set_cell_data_func(r, lambda c, r, m, it, _: r.set_property("text", f"{m[it][0]:03d}"))
            self.tree.append_column(col)
        self.tree.get_selection().connect("changed", lambda *_: self.sense()); self.tree.enable_model_drag_dest([Gtk.TargetEntry.new("text/uri-list", 0, 0)], Gdk.DragAction.COPY); self.tree.connect("drag-data-received", self.dropped)
        self.b = {k: button(t, f, *c) for k, t, f, c in (("add", "Add sounds...", self.add, ("main",)), ("ko", "Play on KO II", self.listen_ko, ()), ("here", "Play on this device", self.listen_here, ()), ("save", "Save to this device", self.save, ()), ("name", "Rename", self.rename, ()), ("move", "Move to slot...", self.move, ()), ("del", "Delete", self.delete, ("danger",)), ("back", "Back up everything", self.backup, ()), ("rest", "Restore a backup...", self.restore, ()))}
        side = css(box(self.b["add"], self.b["ko"], self.b["here"], self.b["save"], self.b["name"], self.b["move"], self.b["del"], Gtk.Separator(), self.b["back"], self.b["rest"], v=True, gap=8), "bar"); side.set_size_request(220, -1)
        self.prog = Gtk.ProgressBar(); self.prog.set_valign(Gtk.Align.CENTER); self.msg = label("", "dim"); foot = css(box(self.msg, self.prog, gap=14, expand=(self.msg,)), "bar"); self.prog.set_size_request(260, -1); s = scroll(self.tree); mid = box(s, side, gap=0, expand=(s,)); win.add(box(top, mid, foot, v=True, gap=0, expand=(mid,)))
        win.connect("delete-event", self.closing); self.sense(); self.refresh(); GLib.timeout_add(3000, self.look)
    # --- plumbing
    def closing(self, *_): return bool(self.w.busy) and self.connected and not ask(self.win, "Still working", "The KO II is still being read or written. Closing now can leave a sound half sent.", ok="Close anyway", danger=True)
    def step(self, f, t): GLib.idle_add(lambda: (self.prog.set_fraction(min(1, f)), self.msg.set_text(t), False)[2])
    def job(self, text, fn, done=None):
        self.msg.set_text(text); self.prog.set_fraction(0); self.gen += 1
        def work():
            with Held("EP-133"): return fn()
        def ok(r): self.msg.set_text(""); self.prog.set_fraction(0); done and done(r); self.sense()
        def bad(e): self.prog.set_fraction(0); self.sense(); self.failed(e)
        self.w.do(work, ok, bad); self.sense()
    def failed(self, e):
        if isinstance(e, DebugFrameError): t = "The KO II reported an internal error. Turn it off and on again before doing anything else. If a project looks wrong afterwards, restore your last backup."
        elif isinstance(e, StatusRejectionError): t = f"The KO II refused that and nothing was changed: {e}"
        else: t = str(e)
        if "no MIDI" in t or "not connected" in t: self.connected = False; self.snd = {}; self.fill(); self.head.set_text("KO II not connected"); self.used.set_text("Plug it in by USB and turn it on"); self.msg.set_text(""); self.sense(); return
        self.msg.set_text("Stopped"); tell(self.win, "That did not work", t)
    def look(self):
        if not self.w.busy:
            import mido
            try: there = any(h.lower() in n.lower() for n in mido.get_input_names() for h in self.k.c._hints())
            except OSError: there = False
            if there and not self.connected: self.refresh()
            elif not there and self.connected: self.failed(OSError("not connected"))
        return True
    def refresh(self):
        def got(s): self.connected = True; self.snd = s; self.head.set_text("KO II"); self.fill(); self.learn(self.gen)
        self.job("Reading the KO II...", self.k.sounds, got)
    def learn(self, gen): # fill in names a few at a time, giving way to anything the user does
        todo = [s for s in self.snd.values() if not s["known"]][:12]
        if not todo or gen != self.gen: return
        def work():
            with Held("EP-133"): return [self.k.details(s) for s in todo]
        def ok(_): [self.show(s) for s in todo]; self.learn(gen)
        self.w.do(work, ok, lambda e: None if gen != self.gen else self.failed(e))
    def row(self, s): t = s["size"] / 2 / s["ch"] / s["rate"]; return [s["slot"], s["name"], f"{t:.2f} s" if s["known"] else "", size(s["size"]), f"{s['rate'] / 1000:.1f} kHz {'stereo' if s['ch'] == 2 else 'mono'}" if s["known"] else ""]
    def show(self, s):
        for r in self.store:
            if r[0] == s["slot"]:
                for i, v in enumerate(self.row(s)): r[i] = v
                return
    def fill(self):
        self.store.clear(); every = self.all.get_active() and self.connected
        for i in range(1, SLOTS + 1) if every else sorted(self.snd): self.store.append(self.row(self.snd[i]) if i in self.snd else [i, "", "", "", ""])
        n = sum(s["size"] for s in self.snd.values()); self.meter.set_fraction(min(1, n / self.cap)); self.meter.set_visible(self.connected)
        if self.connected: self.used.set_text(f"{len(self.snd)} sounds, {size(n)} used")
    def picked(self): m, p = self.tree.get_selection().get_selected_rows(); return [m[x][0] for x in p]
    def sense(self):
        free = self.connected and self.b["add"] is not None; p = [x for x in self.picked() if x in self.snd]
        for k, on in dict(add=True, ko=len(p) == 1, here=len(p) == 1, save=p, name=len(p) == 1, move=len(p) == 1, back=True, rest=True).items(): self.b[k].set_sensitive(bool(free and on))
        self.b["del"].set_sensitive(bool(free and p))
    def next_free(self, start=1): return next((i for i in [*range(start, SLOTS + 1), *range(1, start)] if i not in self.snd), None)
    # --- actions
    def add(self):
        d = Gtk.FileChooserDialog(title="Add sounds", transient_for=self.win, action=Gtk.FileChooserAction.OPEN); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Add", Gtk.ResponseType.OK); d.set_select_multiple(True); d.set_current_folder(os.path.join(HOME, "Music")); f = Gtk.FileFilter(); f.set_name("Sounds"); [f.add_pattern(p) for e in ("wav", "aif", "aiff", "flac", "ogg", "mp3") for p in ("*." + e, "*." + e.upper())]; d.add_filter(f)
        r, files = d.run(), d.get_filenames(); d.destroy()
        if r == Gtk.ResponseType.OK: self.add_files(files)
    def dropped(self, w, ctx, x, y, data, info, t): self.connected and self.add_files([Gio.File.new_for_uri(u).get_path() for u in data.get_uris()]); ctx.finish(True, False, t)
    def add_files(self, files):
        files = [f for f in files if f]; sel = self.picked(); slot = self.next_free(sel[0] if sel else 1)
        if not files or slot is None: return
        if len(files) == 1:
            try: d = Trim(self, files[0], slot)
            except (ValueError, OSError) as e: return tell(self.win, "That did not open", str(e))
            r = d.run(); o, n, slot, a, rate = d.opts(), d.name.get_text(), d.slot.get_value_as_int(), d.a, d.r; d.destroy()
            if r != Gtk.ResponseType.OK: return
            if slot in self.snd and not ask(self.win, "Replace this sound?", f"Slot {slot} already has “{self.snd[slot]['name']}”. Every project that uses slot {slot} will play the new sound instead.", ok="Replace", danger=True): return
            def one(): pcm, ch = prepare(a, rate, **o); self.k.write(slot, pcm, n, o["dst"], ch)
            return self.job(f"Sending {n} to slot {slot}...", one, lambda _: self.refresh())
        slots = []; s = slot
        while len(slots) < len(files) and s is not None:
            if s not in self.snd and s not in slots: slots.append(s)
            s = s + 1 if s < SLOTS else None
        if len(slots) < len(files): return tell(self.win, "Not enough empty slots", f"There are {len(slots)} empty slots from {slot} on, and {len(files)} sounds.")
        if not ask(self.win, f"Add {len(files)} sounds?", f"They go into empty slots from {slots[0]} to {slots[-1]}, in mono at the best quality. Nothing is replaced.", ok="Add"): return
        def many():
            bad = []
            for i, (f, s) in enumerate(zip(files, slots)):
                n = os.path.splitext(os.path.basename(f))[0]; self.step(i / len(files), f"Sending {n}")
                try: a, r = load_audio(f)
                except ValueError as e: bad.append(str(e)); continue
                pcm, ch = prepare(a, r); self.k.write(s, pcm, n, RATE, ch)
            return bad
        self.job("Sending...", many, lambda bad: (self.refresh(), bad and tell(self.win, "Some files were skipped", "\n".join(bad))))
    def one(self): p = [x for x in self.picked() if x in self.snd]; return self.snd[p[0]] if p else None
    def listen_ko(self): s = self.one(); s and self.job("", lambda: self.k.c.audition_sound(s["slot"]))
    def listen_here(self):
        s = self.one()
        def get(): s["known"] or self.k.details(s); return self.k.read(s["slot"])
        s and self.job(f"Fetching {s['name']}...", get, lambda pcm: play_here(pcm, s["rate"], s["ch"]))
    def save(self):
        p = [self.snd[x] for x in self.picked() if x in self.snd]; d = os.path.join(HOME, "Music", "KO II"); os.makedirs(d, exist_ok=True)
        def get():
            for i, s in enumerate(p):
                self.step(i / len(p), f"Saving {s['name']}"); s["known"] or self.k.details(s); base = f"{s['slot']:03d} {safe(s['name'])}"; f, n = os.path.join(d, base + ".wav"), 2
                while os.path.exists(f): f = os.path.join(d, f"{base} ({n}).wav"); n += 1
                b = wav_bytes(self.k.read(s["slot"]), s["rate"], s["ch"]); open(f, "wb").write(b)
        self.job("Saving...", get, lambda _: self.msg.set_text(f"Saved {len(p)} to Music, KO II"))
    def rename(self):
        s = self.one(); n = ask_text(self.win, f"Rename slot {s['slot']}", s["name"], hint="Up to 20 letters.")
        if n: self.job("Renaming...", lambda: (self.k.c.set_sample_metadata(s["slot"], {"name": clean(n)}), self.k.details(s)), lambda _: self.show(s))
    def move(self):
        s = self.one(); t = ask_text(self.win, f"Move “{s['name']}” to slot", str(self.next_free() or ""), ok="Move", hint="Projects that use the old slot will lose this sound.")
        if not t: return
        if not t.isdigit() or not 1 <= int(t) <= SLOTS: return tell(self.win, "Pick a slot from 1 to 999", "Nothing was changed.")
        to = int(t)
        if to in self.snd: return tell(self.win, f"Slot {to} is in use", f"It has “{self.snd[to]['name']}”. Choose an empty slot. Nothing was changed.")
        def go(): d = self.k.details(s); self.k.write(to, self.k.read(s["slot"]), d["name"], d["rate"], d["ch"], keep(d["meta"])); self.k.c.delete_sound(s["slot"]) # only removed once the copy is proven good
        self.job("Moving...", go, lambda _: self.refresh())
    def delete(self):
        p = [self.snd[x] for x in self.picked() if x in self.snd]; names = ", ".join(f"{s['slot']:03d} {s['name']}" for s in p[:8]) + (f" and {len(p) - 8} more" if len(p) > 8 else "")
        if ask(self.win, f"Delete {len(p)} sound{'s' * (len(p) > 1)}?", f"{names}\n\nThis cannot be undone, and any project that uses them will go silent there. Save them to this device or back up first if you might want them again.", ok="Delete", danger=True):
            self.job("Deleting...", lambda: [(self.step(i / len(p), s["name"]), self.k.c.delete_sound(s["slot"])) for i, s in enumerate(p)], lambda _: self.refresh())
    def backup(self):
        os.makedirs(BACKUPS, exist_ok=True); f = os.path.join(BACKUPS, time.strftime("KO II %Y-%m-%d %H.%M.%S.pak"))
        self.job("Backing up...", lambda: backup(self.k, f, self.step), lambda r: (self.msg.set_text(f"Backed up {r[0]} sounds and {r[1]} projects"), tell(self.win, "Backup finished", f"{r[0]} sounds and {r[1]} projects are saved in:\n{f}")))
    def restore(self):
        d = Gtk.FileChooserDialog(title="Restore a backup", transient_for=self.win, action=Gtk.FileChooserAction.OPEN); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK); os.path.isdir(BACKUPS) and d.set_current_folder(BACKUPS); r, f = d.run(), d.get_filename(); d.destroy()
        if r != Gtk.ResponseType.OK or not f: return
        try: s, p, _ = read_pak(f)
        except (ValueError, OSError, zipfile.BadZipFile) as e: return tell(self.win, "That is not a KO II backup", str(e))
        clash = len([x for x in s if x in self.snd]); pj = False
        if p: pj = ask(self.win, "Bring back projects too?", f"This backup has {len(p)} projects. Restoring them replaces the projects with the same numbers on the KO II.", ok="Projects too", cancel="Only sounds")
        if ask(self.win, "Restore this backup?", f"{len(s)} sounds go back to their slots. {clash} of those slots are in use now and will be replaced where the sound is different. Sounds in other slots stay." + (f"\n\n{len(p)} projects will be replaced." if pj else "") + "\n\nKeep the KO II plugged in and turned on until it finishes.", ok="Restore", danger=True):
            self.job("Restoring...", lambda: restore(self.k, f, pj, self.step), lambda r: (self.refresh(), tell(self.win, "Restore finished", f"{r[0]} sounds checked, {r[1]} were already the same, {r[2]} projects restored.")))

if __name__ == "__main__": setup("frost-ko2"); run(App().win)

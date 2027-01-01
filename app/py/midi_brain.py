#!/usr/bin/python3
"""MIDI Brain: one clock for everything, and what each device is doing."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frostui import *

class Card(Gtk.Box):
    def __init__(self, app, id):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8); css(self, "card"); self.app, self.id, self.lock = app, id, False; self.set_size_request(380, -1); self.d = {}
        self.dot = Gtk.DrawingArea(); self.dot.set_size_request(16, 16); self.dot.set_valign(Gtk.Align.CENTER); self.dot.connect("draw", self.draw)
        self.name = button("", self.rename, "small"); self.name.get_child().set_ellipsize(Pango.EllipsizeMode.END); self.name.get_child().set_xalign(0); css(self.name, "title")
        self.status = label("", "dim"); self.more = label("", "dim", wrap=True); self.more.set_max_width_chars(44)
        self.clock = Gtk.ToggleButton(label="Send clock"); self.trans = Gtk.ToggleButton(label="Start and stop"); self.rates = {}
        self.clock.connect("toggled", lambda b: self.set(clock=b.get_active())); self.trans.connect("toggled", lambda b: self.set(transport=b.get_active()))
        r = box(gap=4); r.pack_start(label("Speed", "dim"), False, False, 4)
        for v, t in ((.5, "½"), (1, "1×"), (2, "2×")):
            b = css(Gtk.ToggleButton(label=t), "small"); b.connect("toggled", self.rate, v); self.rates[v] = b; r.pack_start(b, False, False, 0)
        self.off = label("0 ms", x=.5); self.off.set_width_chars(8)
        o = box(label("Timing", "dim"), button("−", lambda: self.shift(-1), "small"), self.off, button("+", lambda: self.shift(1), "small"), gap=4)
        self.forget = button("Forget", lambda: app.e.cmd("forget", id=id), "small")
        top = box(self.dot, self.name, self.forget, expand=(self.name,)); self.ctl = box(box(self.clock, self.trans, expand=(self.clock, self.trans)), box(r, o, gap=14), v=True, gap=8)
        for w in (top, self.status, self.ctl, self.more): self.pack_start(w, False, False, 0)
    def draw(self, w, c):
        d = self.d; col = Gdk.RGBA(); col.parse(d.get("color") or "#8fdcf0"); on = d.get("online"); a = d.get("ago_ms"); hot = on and a is not None and a < 180
        c.arc(8, 8, 7 if hot else 5.5, 0, 6.3); c.set_source_rgba(col.red, col.green, col.blue, 1 if on else .25); c.fill()
    def set(self, **k):
        if not self.lock: self.app.e.cmd("set", id=self.id, **k)
    def rate(self, b, v):
        if self.lock: return
        if b.get_active(): self.set(rate=v)
        else: self.lock = True; b.set_active(True); self.lock = False
    def shift(self, by): self.set(offset=(self.d.get("offset") or 0) + by)
    def rename(self):
        n = ask_text(self.app.win, "Name this device", self.d.get("name", ""), hint=f"Connected as: {self.id}")
        if n: self.set(name=n)
    def update(self, d, playing):
        self.d, self.lock = d, True; self.name.set_label(d["name"]); self.clock.set_active(d["clock"]); self.trans.set_active(d["transport"])
        for v, b in self.rates.items(): b.set_active(v == d["rate"])
        self.off.set_text(f"{d['offset']:+.0f} ms" if d["offset"] else "0 ms"); self.lock = False; self.dot.queue_draw()
        on = d["online"]; self.ctl.set_sensitive(on and d["out"]); self.forget.set_visible(not on); chosen = d["clock"] or d["transport"]
        if not on: s = "Not connected"
        elif d["held"]: s = "Connected, in use by another app"
        elif not d["out"]: s = "Connected, sends only"
        elif not chosen: s = "Connected, not synced"
        elif playing and d["transport"]: s = "Playing in sync" if d["started"] else "Joins on the next bar"
        else: s = "Connected, sending clock" if d["clock"] else "Connected, start and stop only"
        self.status.set_text(s); m = [d["model"]] if d["model"] else []
        if d.get("sending_clock"): m.append(f"Sends its own clock: {d['in_bpm']:.1f} BPM, steady to {d['in_jitter_ms']:.1f} ms")
        if on: a = d["ago_ms"]; m.append("Nothing received yet" if a is None else "Active now" if a < 1500 else f"Last heard {a // 1000} s ago" if a < 120000 else f"Last heard {a // 60000} min ago")
        if d["notes"]: m.append(f"{d['notes']} notes played")
        self.more.set_text(" · ".join(m)); self.more.set_visible(bool(m))

class App:
    def __init__(self):
        self.st, self.cards, self.names, self.lock = None, {}, None, False; w = self.win = main_window("MIDI Brain")
        self.tempo = css(Gtk.Button(label="120.0"), "huge"); self.tempo.connect("clicked", lambda *_: self.type_tempo()); self.tempo.set_tooltip_text("Type a tempo")
        def step(n): return lambda: self.st and self.e.cmd("tempo", bpm=round(self.st["tempo"] + n, 2))
        t = box(box(button("−1", step(-1)), button("+1", step(1)), v=True, gap=6), self.tempo, box(button("−0.1", step(-.1)), button("+0.1", step(.1)), v=True, gap=6), box(button("Tap", lambda: self.e.cmd("tap"), tip="Tap four times or more"), box(button("◀", lambda: self.e.cmd("nudge", ms=-5), tip="Nudge earlier"), button("▶", lambda: self.e.cmd("nudge", ms=5), tip="Nudge later"), gap=6), v=True, gap=6), gap=8)
        self.pos = label("1.1", "huge", x=.5); self.pos.set_width_chars(6); self.beats = Gtk.DrawingArea(); self.beats.set_size_request(200, 18); self.beats.connect("draw", self.draw_beats)
        self.play = button("Play", lambda: self.e.cmd("play"), "main", "big"); self.stop = button("Stop", lambda: self.e.cmd("stop"), "big"); self.cont = button("Continue", lambda: self.e.cmd("continue"), tip="Carry on from the bar where it stopped")
        for b in (self.play, self.stop): b.set_size_request(120, 72)
        mid = box(self.pos, self.beats, v=True, gap=2); css(top := box(t, mid, box(self.play, self.stop, self.cont, gap=8), gap=24, expand=(mid,)), "bar")
        self.setup = Gtk.ComboBoxText(); self.setup.connect("changed", self.pick); self.link = label("", "dim"); self.late = label("", "dim")
        self.qb = Gtk.ComboBoxText(); [self.qb.append(str(n), f"{n} beats per bar") for n in (2, 3, 4, 5, 6, 7, 8)]; self.qb.connect("changed", lambda c: self.lock or self.e.cmd("quantum", beats=int(c.get_active_id())))
        self.net = Gtk.CheckButton(label="Share tempo over Wi-Fi (Ableton Link)"); self.net.connect("toggled", lambda b: self.lock or self.e.cmd("option", net_sync=b.get_active()))
        self.idle = Gtk.CheckButton(label="Keep the clock running when stopped"); self.idle.connect("toggled", lambda b: self.lock or self.e.cmd("option", idle_clock=b.get_active()))
        row = box(label("Setup", "dim"), self.setup, button("Save", self.save), button("Delete", self.delete), self.qb, button("Sync all", lambda: self.all(True)), button("Sync none", lambda: self.all(False)), button("All notes off", lambda: self.e.cmd("silence")), gap=8); row.set_border_width(12)
        self.warn = label("", "warn", wrap=True); self.warn.set_no_show_all(True); self.warn.set_margin_start(12); self.warn.set_margin_end(12)
        self.flow = Gtk.FlowBox(); self.flow.set_selection_mode(Gtk.SelectionMode.NONE); self.flow.set_max_children_per_line(4); self.flow.set_row_spacing(10); self.flow.set_column_spacing(10); self.flow.set_border_width(12); self.flow.set_valign(Gtk.Align.START); self.flow.set_homogeneous(True)
        self.empty = label("No MIDI devices connected.\nPlug one in by USB and it appears here. For gear with MIDI sockets, use a USB MIDI interface.", "dim", x=.5, wrap=True); self.empty.set_justify(Gtk.Justification.CENTER); self.empty.set_no_show_all(True)
        foot = css(box(self.net, self.idle, self.link, self.late, gap=18), "bar"); body = scroll(self.flow); w.add(box(top, row, self.warn, self.empty, body, foot, v=True, gap=0, expand=(body,)))
        w.connect("key-press-event", self.key); self.e = Engine(self.state)
    def key(self, w, ev):
        if ev.keyval == Gdk.KEY_space: self.e.cmd("toggle"); return True
    def draw_beats(self, w, c):
        s = self.st; W = w.get_allocated_width()
        if not s: return
        q = int(s["quantum"]); at = int(s["beat"] % s["quantum"]) if s["beat"] >= 0 else -1; bw = min(46, (W - 8) / q)
        for i in range(q):
            c.rectangle(W / 2 - q * bw / 2 + i * bw + 3, 4, bw - 6, 10); c.set_source_rgb(*((.56, .86, .94) if i == at and s["playing"] else (.23, .35, .44) if i == at else (.13, .21, .28))); c.fill()
    def type_tempo(self):
        t = ask_text(self.win, "Tempo (20 to 300)", f"{self.st['tempo']:.2f}".rstrip("0").rstrip(".") if self.st else "120", ok="Set")
        try: t and self.e.cmd("tempo", bpm=float(t.replace(",", ".")))
        except ValueError: pass
    def all(self, on):
        for d in (self.st or {}).get("devices", []):
            if d["online"] and d["out"]: self.e.cmd("set", id=d["id"], clock=on, transport=on)
    def save(self):
        n = ask_text(self.win, "Save this setup", (self.st or {}).get("setup") or "", hint="Remembers the tempo and every device's settings.")
        if n: self.e.cmd("save_setup", name=n)
    def delete(self):
        n = (self.st or {}).get("setup")
        if n and ask(self.win, "Delete this setup?", f"“{n}” will be deleted. Your devices keep their current settings.", ok="Delete", danger=True): self.e.cmd("delete_setup", name=n)
    def pick(self, c):
        if not self.lock and c.get_active_id(): self.e.cmd("load_setup", name=c.get_active_id())
    def state(self, s):
        self.st = s
        if s is None: self.warn.set_text("The MIDI engine is not running. It should come back by itself in a few seconds."); self.warn.show(); return
        self.lock = True; self.tempo.set_label(f"{s['tempo']:.1f}" if abs(s["tempo"] * 10 % 1) < .001 or abs(s["tempo"] * 10 % 1) > .999 else f"{s['tempo']:.2f}"); b, q = s["beat"], s["quantum"]
        self.pos.set_text("Ready" if s["playing"] and b < 0 else f"{int(b // q) + 1}.{int(b % q) + 1}" if s["playing"] else "Stopped"); self.beats.queue_draw()
        self.play.set_label("Restart" if s["playing"] else "Play"); self.stop.set_sensitive(s["playing"]); self.cont.set_sensitive(not s["playing"] and s["resume_beat"] > 0)
        if s["setups"] != self.names: self.names = s["setups"]; self.setup.remove_all(); [self.setup.append(n, n) for n in self.names]
        self.setup.set_active_id(s["setup"] or None); self.qb.set_active_id(str(int(q))); self.net.set_active(s["net_sync"]); self.idle.set_active(s["idle_clock"])
        p = s["peers"]; self.link.set_text("Sharing is off" if not s["net_sync"] else f"{p} other app{'s' * (p != 1)} on this tempo" if p else "No other apps on this tempo")
        self.late.set_text(f"Clock at most {s['late_max_us'] / 1000:.2f} ms late" if s["ticks"] else ""); self.lock = False
        self.warn.set_text("\n".join(s["warnings"])); self.warn.set_visible(bool(s["warnings"])); seen = set()
        for d in sorted(s["devices"], key=lambda d: (not d["online"], d["id"])):
            seen.add(d["id"])
            if d["id"] not in self.cards: c = self.cards[d["id"]] = Card(self, d["id"]); self.flow.add(c); c.get_parent().set_can_focus(False); c.get_parent().show_all()
            self.cards[d["id"]].update(d, s["playing"])
        for i in [i for i in self.cards if i not in seen]: self.cards.pop(i).get_parent().destroy()
        self.empty.set_visible(not self.cards)

if __name__ == "__main__": setup("frost-midi-brain"); run(App().win)

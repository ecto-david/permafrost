"""What Permafrost's own apps share: the look, background work, and the line to the MIDI engine."""
import json, os, queue, socket, sys, threading, time, traceback
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

CSS = b"""
* { font-family: Inter; }
window, .bg, scrolledwindow, viewport, flowbox, flowboxchild, list, stack { background: #0c141c; color: #e8f2f7; }
dialog, .dialog-vbox, .dialog-action-area { background: #15212c; color: #e8f2f7; }
flowboxchild { padding: 0; }
.bar { background: #15212c; padding: 10px 14px; }
.card { background: #15212c; border-radius: 8px; padding: 12px; }
button, combobox button { background: #223747; color: #e8f2f7; border: none; border-radius: 6px; padding: 8px 14px; min-height: 28px; box-shadow: none; text-shadow: none; background-image: none; }
button:hover { background: #2d485d; } button:active { background: #3b5a70; } button:disabled { background: #15212c; color: #587083; }
button.main, button:checked { background: #8fdcf0; color: #0c141c; } button.main:hover { background: #abe6f5; } button.main:disabled { background: #223747; color: #587083; }
button.danger { background: #7a3038; } button.danger:hover { background: #94404a; }
button.small { padding: 4px 10px; min-height: 24px; }
entry, spinbutton { background: #0c141c; color: #e8f2f7; border: 1px solid #3b5a70; border-radius: 6px; padding: 6px 10px; min-height: 28px; box-shadow: none; } entry:focus { border-color: #8fdcf0; }
treeview { background: #0c141c; color: #e8f2f7; } treeview:selected { background: #2d485d; color: #ffffff; } treeview header button { background: #15212c; border-radius: 0; color: #9fb6c4; }
row { background: #0c141c; border-radius: 6px; } row:selected { background: #223747; }
.dim { color: #9fb6c4; } .big { font-size: 26px; font-weight: 600; } .huge { font-size: 58px; font-weight: 600; } .title { font-size: 17px; font-weight: 600; }
.warn { background: #4a3a1c; color: #ffe2a8; padding: 10px 14px; border-radius: 8px; } .good { color: #a5e08c; } .bad { color: #ff9d9d; }
progressbar trough { background: #223747; min-height: 10px; border-radius: 5px; border: none; } progressbar progress { background: #8fdcf0; min-height: 10px; border-radius: 5px; border: none; }
scrollbar slider { min-width: 12px; min-height: 40px; background: #3b5a70; } switch { background: #223747; } switch:checked { background: #8fdcf0; }
"""

def setup(app_id):
    p = Gtk.CssProvider(); p.load_from_data(CSS); Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    GLib.set_prgname(app_id); Gdk.set_program_class(app_id); Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)

def css(w, *names):
    for n in names: w.get_style_context().add_class(n)
    return w
def label(text="", *names, wrap=False, x=0.0, sel=False):
    l = css(Gtk.Label(label=text, xalign=x), *names); l.set_line_wrap(wrap); l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR); l.set_selectable(sel); return l
def button(text, fn, *names, tip=None):
    b = css(Gtk.Button(label=text), *names); b.connect("clicked", lambda *_: fn()); b.set_can_focus(False)
    if tip: b.set_tooltip_text(tip)
    return b
def box(*kids, v=False, gap=8, expand=()):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if v else Gtk.Orientation.HORIZONTAL, spacing=gap)
    for k in kids: b.pack_start(k, k in expand, k in expand, 0)
    return b
def scroll(w, h=Gtk.PolicyType.NEVER):
    s = Gtk.ScrolledWindow(); s.set_policy(h, Gtk.PolicyType.AUTOMATIC); s.set_overlay_scrolling(False); s.add(w); return s

def ask(win, title, text, ok="OK", danger=False, cancel="Cancel"):
    d = Gtk.Dialog(title=title, transient_for=win, modal=True); d.set_default_size(560, -1); c = d.get_content_area(); c.set_border_width(18); c.set_spacing(14)
    l = label(text, wrap=True, sel=False); l.set_max_width_chars(70); l.set_width_chars(min(62, len(text))); c.add(label(title, "title", wrap=True))
    if len(text) > 700: s = scroll(l); s.set_min_content_height(320); c.add(s)
    else: c.add(l)
    if cancel: d.add_button(cancel, Gtk.ResponseType.CANCEL)
    b = d.add_button(ok, Gtk.ResponseType.OK); css(b, "danger" if danger else "main"); d.set_default_response(Gtk.ResponseType.CANCEL if danger else Gtk.ResponseType.OK); d.show_all(); r = d.run(); d.destroy(); return r == Gtk.ResponseType.OK
def tell(win, title, text): ask(win, title, text, cancel=None)
def ask_text(win, title, value="", ok="Save", hint=""):
    d = Gtk.Dialog(title=title, transient_for=win, modal=True); d.set_default_size(420, -1); c = d.get_content_area(); c.set_border_width(18); c.set_spacing(12); e = Gtk.Entry(text=value, activates_default=True); c.add(label(title, "title")); c.add(e)
    if hint: c.add(label(hint, "dim", wrap=True))
    d.add_button("Cancel", Gtk.ResponseType.CANCEL); css(d.add_button(ok, Gtk.ResponseType.OK), "main"); d.set_default_response(Gtk.ResponseType.OK); d.show_all(); r = d.run(); t = e.get_text().strip(); d.destroy()
    return t if r == Gtk.ResponseType.OK and t else None

class Worker:
    """Runs one job at a time away from the window, so the window never freezes. Jobs never overlap."""
    def __init__(self): self.q = queue.Queue(); self.busy = 0; threading.Thread(target=self._run, daemon=True).start()
    def do(self, job, done=None, failed=None): self.busy += 1; self.q.put((job, done, failed))
    def _run(self):
        while True:
            job, done, failed = self.q.get()
            try: r, e = job(), None
            except Exception as x: r, e = None, x; traceback.print_exc()
            GLib.idle_add(self._end, r, e, done, failed)
    def _end(self, r, e, done, failed):
        self.busy -= 1
        if e is not None: failed and failed(e)
        elif done: done(r)
        return False

class Engine:
    """The MIDI engine. on_state(dict) is called about 12 times a second; on_state(None) when it is not running."""
    def __init__(self, on_state=None):
        self.on_state, self.s, self.buf, self.watch = on_state, None, b"", 0; self.path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "frost-midi.sock"); self.connect()
        if on_state: GLib.timeout_add(1500, lambda: (self.s or self.connect(), True)[1])
    def connect(self):
        try:
            s = socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect(self.path); self.s, self.buf = s, b""
            if self.on_state: s.setblocking(False); GLib.io_add_watch(s.fileno(), GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._read)
        except OSError: self.s = None; self.on_state and GLib.idle_add(lambda: (self.on_state(None), False)[1])
    def _read(self, *_):
        try:
            d = self.s.recv(1 << 20)
            if not d: raise OSError
        except BlockingIOError: return True
        except (OSError, AttributeError): self.s = None; self.on_state(None); return False
        self.buf += d; *lines, self.buf = self.buf.split(b"\n")
        if lines:
            try: self.on_state(json.loads(lines[-1]))
            except ValueError: pass
        return True
    def cmd(self, name, **k):
        if not self.s: self.connect()
        try: self.s and self.s.sendall(json.dumps({"cmd": name, **k}).encode() + b"\n"); return bool(self.s)
        except OSError: self.s = None; return False

class Held:
    """While this is open the MIDI engine leaves one device alone, so transfers are never mixed with clock."""
    def __init__(self, match): self.match = match
    def __enter__(self): self.e = Engine(); self.e.cmd("hold", match=self.match); time.sleep(0.15); return self
    def __exit__(self, *a):
        if self.e.s: self.e.s.close()

def main_window(title, w=1180, h=700):
    win = Gtk.Window(title=title); win.set_default_size(w, h); win.connect("destroy", Gtk.main_quit); win.maximize(); return win
def run(win): win.show_all(); Gtk.main()

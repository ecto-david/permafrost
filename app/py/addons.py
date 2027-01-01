#!/usr/bin/python3
"""Get add-ons: see what there is for Permafrost, put it on, take it off. All real work is done by permafrost-addon."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subprocess
from frostui import *
TOOL = os.environ.get("PERMAFROST_ADDON", "/usr/bin/permafrost-addon")

def tool(*args):
    """Run permafrost-addon away from a terminal, so it asks for the password in a window."""
    r = subprocess.run([TOOL, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode in (126, 127): raise RuntimeError("The password was not given, so nothing was changed.")
    if r.returncode: raise RuntimeError((r.stderr.strip() or r.stdout.strip() or "Something went wrong.")[-600:])
    return r.stdout

class App:
    def __init__(self):
        setup("permafrost-addons"); self.win = main_window("Get add-ons"); self.w = Worker(); self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10); self.list.set_border_width(14)
        self.status = label("Looking...", "dim", wrap=True); self.add = button("Add from a file...", self.from_file); self.spin = Gtk.Spinner()
        bar = css(box(self.status, self.spin, self.add, expand=(self.status,)), "bar"); page = scroll(self.list); self.win.add(css(box(bar, page, v=True, gap=0, expand=(page,)), "bg")); self.load()
    def busy(self, text): self.status.set_text(text); self.spin.start(); self.list.set_sensitive(False); self.add.set_sensitive(False)
    def load(self): self.busy("Looking for add-ons..."); self.w.do(lambda: json.loads(tool("list", "--json")), self.show, self.failed)
    def failed(self, e): self.spin.stop(); self.list.set_sensitive(True); self.add.set_sensitive(True); self.status.set_text("That did not work."); tell(self.win, "That did not work", str(e))
    def show(self, s):
        self.spin.stop(); self.list.set_sensitive(True); self.add.set_sensitive(True); [self.list.remove(c) for c in self.list.get_children()]
        self.status.set_text("Extra apps for your gear. Anyone can make one." if s["fresh"] else "Could not fetch the newest list, so this one came with Permafrost. Installing needs internet.")
        for a in s["addons"]: self.list.pack_start(self.card(a), False, False, 0)
        if not s["addons"]: self.list.pack_start(label("Nothing in the list yet.", "dim"), False, False, 0)
        self.list.show_all()
    def card(self, a):
        have = a["installed"]; more = [f"For: {a['gear']}"] if a["gear"] else []; more.append(f"By {a['author'] or 'unknown'}, version {a['version']}" + (f" ({have} installed)" if have and have != a["version"] else ""))
        text = box(label(a["name"], "title"), label(a["summary"], wrap=True), label("\n".join(more), "dim", wrap=True), v=True, gap=4); b = []
        if have: b.append(button("Remove", lambda: self.remove(a)))
        if a["available"] and have != a["version"]: b.append(button("Update" if have else "Install", lambda: self.install(a["id"], a["name"]), "main"))
        if not have and not a["available"]: b.append(label("Not ready for this\nkind of tablet yet", "dim"))
        for w in b: w.set_valign(Gtk.Align.CENTER)
        return css(box(text, *b, gap=12, expand=(text,)), "card")
    def install(self, what, name): self.busy(f"Installing {name}..."); self.w.do(lambda: tool("install", what), lambda r: self.load(), self.failed)
    def remove(self, a):
        if ask(self.win, f"Remove {a['name']}?", "The app is taken off. Files you made with it stay where they are.", ok="Remove", danger=True): self.busy(f"Removing {a['name']}..."); self.w.do(lambda: tool("remove", a["id"]), lambda r: self.load(), self.failed)
    def from_file(self):
        d = Gtk.FileChooserDialog(title="Choose an add-on", transient_for=self.win, action=Gtk.FileChooserAction.OPEN); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Choose", Gtk.ResponseType.OK); f = Gtk.FileFilter(); f.set_name("Add-ons (.deb)"); f.add_pattern("*.deb"); d.add_filter(f); r = d.run(); p = d.get_filename(); d.destroy()
        if r == Gtk.ResponseType.OK and p and ask(self.win, "Install this file?", f"{os.path.basename(p)}\n\nAn add-on from a file has not been looked at by anyone. It can do anything on this tablet, so only install it if you trust who made it.", ok="Install"): self.install(p, os.path.basename(p))

if __name__ == "__main__": run(App().win)

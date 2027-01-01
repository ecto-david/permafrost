#!/usr/bin/python3
"""Example add-on: shows the tempo and the connected MIDI devices, and starts and stops the clock.

It uses the two things most add-ons need:
  frostui   Permafrost's look, big touch buttons, and work that does not freeze the window
  Engine    the line to the MIDI engine, which already knows every connected device
"""
from frostui import *


class App:
    def __init__(self):
        setup("permafrost-example")                       # must be the add-on's app_id, so the taskbar knows the window
        self.win = main_window("Example")
        self.tempo = label("", "huge", x=.5)
        self.devices = label("", "dim", x=.5, wrap=True)
        self.play = button("Play", lambda: self.engine.cmd("toggle"), "main", "big")
        slow = button("Slow job", self.slow_job)          # shows how to do something that takes a while
        self.worker = Worker()
        page = box(self.tempo, self.devices, self.play, slow, v=True, gap=18); page.set_border_width(24)
        self.win.add(css(page, "bg"))
        self.engine = Engine(self.state)                  # calls self.state about 12 times a second

    def state(self, s):
        """s is everything the engine knows, or None while it is not running."""
        if s is None: self.tempo.set_text("No MIDI engine"); return
        self.tempo.set_text(f"{s['tempo']:.1f}")
        names = [d["name"] for d in s["devices"] if d["online"]]
        self.devices.set_text("Connected: " + ", ".join(names) if names else "No MIDI devices connected")
        self.play.set_label("Stop" if s["playing"] else "Play")

    def slow_job(self):
        def work(): time.sleep(2); return "two seconds"   # runs away from the window; must not touch it
        self.worker.do(work, done=lambda r: tell(self.win, "Done", f"That took {r}."), failed=lambda e: tell(self.win, "That did not work", str(e)))


if __name__ == "__main__": run(App().win)

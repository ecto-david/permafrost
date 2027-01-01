"""Pretend gear against the real MIDI engine: tick counts, start/stop together, late join, half speed, timing shift, hold, setups, reconnect."""
import sys, os, time, json, socket, statistics; sys.path[:0] = [os.environ.get("PY", "/usr/lib/permafrost/py"), "/usr/lib/permafrost/addons/ko2-samples"]      # "mido" comes with the KO II Samples add-on
import mido, threading
ok = bad = 0
def check(n, c, info=""):
    global ok, bad
    if c: ok += 1
    else: bad += 1
    print(("ok   " if c else "FAIL ") + n, info, flush=True)
class Gear:
    def __init__(self, name): self.i = mido.open_input("TEST " + name, virtual=True); self.ev = []; self.on = True; threading.Thread(target=self.run, daemon=True).start()
    def run(self):
        while self.on:
            m = self.i.poll()
            if m: self.ev.append((time.monotonic(), m.type))
            else: time.sleep(.0008)
        self.i.close()
    def n(self, t): return sum(e[1] == t for e in self.ev)
    def clear(self): self.ev.clear()
s = socket.socket(socket.AF_UNIX); s.connect(os.environ["XDG_RUNTIME_DIR"] + "/frost-midi.sock"); f = s.makefile("r"); st = {}
def rd():
    for l in f: st.update(json.loads(l)) # never empty in between, or a device would seem to be gone
threading.Thread(target=rd, daemon=True).start()
def cmd(c, **k): s.sendall(json.dumps({"cmd": c, **k}).encode() + b"\n")
def dev(n): return next((d for d in st.get("devices", []) if n in d["id"] and d["online"]), None)
def wait(fn, t=6):
    e = time.time() + t
    while time.time() < e:
        if fn(): return True
        time.sleep(.05)
    return False
a, b = Gear("Drum"), Gear("Synth"); check("both devices appear", wait(lambda: dev("Drum") and dev("Synth")), [d["id"] for d in st.get("devices", [])])
for n in ("Drum", "Synth"): cmd("set", id=dev(n)["id"], clock=True, transport=True, rate=1, offset=0)
cmd("option", net_sync=False, idle_clock=False); cmd("quantum", beats=4); cmd("tempo", bpm=120); time.sleep(.6); a.clear(); b.clear(); time.sleep(1)
check("no clock while stopped (option off)", a.n("clock") == 0, a.n("clock"))
cmd("play"); wait(lambda: a.n("start") and b.n("start")); check("start reaches both", a.n("start") == 1 and b.n("start") == 1, (a.n("start"), b.n("start")))
sa = next(t for t, k in a.ev if k == "start"); sb = next(t for t, k in b.ev if k == "start"); check("starts arrive together", abs(sa - sb) < .02, f"{abs(sa-sb)*1000:.1f} ms apart")
time.sleep(5); ta = [t for t, k in a.ev if k == "clock" and t >= sa]; rate = (len(ta) - 1) / (ta[-1] - ta[0]); check("48 clocks a second at 120 BPM", abs(rate - 48) < .5, f"{rate:.2f}")
g = [y - x for x, y in zip(ta, ta[1:])]; print(f"     gap avg {statistics.mean(g)*1000:.2f} ms, spread {statistics.pstdev(g)*1000:.2f} ms (emulator, includes this test's own delay); engine says at most {st['late_max_us']/1000:.2f} ms late")
c = Gear("Late"); wait(lambda: dev("Late")); cmd("set", id=dev("Late")["id"], clock=True, transport=True); check("late device waits for the bar, then starts", wait(lambda: c.n("start") == 1, 5)); b0 = st["beat"]; check("  on a bar line", min(b0 % 4, 4 - b0 % 4) < .5, f"beat {b0:.2f}")
cmd("set", id=dev("Synth")["id"], rate=.5); time.sleep(.5); a.clear(); b.clear(); time.sleep(4); r = b.n("clock") / max(1, a.n("clock")); check("half speed sends half the clocks", abs(r - .5) < .05, f"{r:.3f}")
cmd("set", id=dev("Synth")["id"], rate=1); cmd("tempo", bpm=90); time.sleep(.5); a.clear(); time.sleep(4); check("tempo change to 90", abs(a.n("clock") / 4 - 36) < 1.5, a.n("clock") / 4)
cmd("set", id=dev("Synth")["id"], offset=40); time.sleep(1); a.clear(); b.clear(); time.sleep(3)
A = [t for t, k in a.ev if k == "clock"]; B = [t for t, k in b.ev if k == "clock"]; per = 60 / 90 / 24; d = statistics.median(min(((y - x) % per for y in B[5:60] if abs(y - x) < .1), key=lambda v: v) for x in A[5:40]); check("timing shift of 40 ms", abs((d - .040) % per) < .006 or abs((d - .040) % per - per) < .006, f"{d*1000:.1f} ms within a {per*1000:.1f} ms tick")
h = socket.socket(socket.AF_UNIX); h.connect(os.environ["XDG_RUNTIME_DIR"] + "/frost-midi.sock"); h.sendall(b'{"cmd":"hold","match":"Synth"}\n'); time.sleep(.4); b.clear(); time.sleep(1); check("held device gets nothing", b.n("clock") == 0 and dev("Synth")["held"], b.n("clock")); h.close(); check("released when the app closes", wait(lambda: b.n("clock") > 10) and not dev("Synth")["held"])
a.clear(); b.clear(); c.clear(); cmd("stop"); time.sleep(.5); check("stop reaches all", all(x.n("stop") == 1 for x in (a, b, c)), [x.n("stop") for x in (a, b, c)]); a.clear(); time.sleep(.6); check("clock is quiet after stop", a.n("clock") == 0, a.n("clock"))
cmd("set", id=dev("Synth")["id"], transport=False); time.sleep(.2); a.clear(); b.clear(); cmd("continue"); time.sleep(2.5); check("continue carries on (not start)", a.n("continue") == 1 and a.n("start") == 0, (a.n("continue"), a.n("start"))); check("unticked device is not started", b.n("start") + b.n("continue") == 0); cmd("stop"); time.sleep(.3)
cmd("save_setup", name="Live set"); cmd("tempo", bpm=140); cmd("set", id=dev("Synth")["id"], transport=True); time.sleep(.4); cmd("load_setup", name="Live set"); time.sleep(.5); check("setup brings settings back", st["tempo"] == 90 and dev("Synth")["transport"] is False, st["tempo"]); cmd("delete_setup", name="Live set")
c.on = False; check("unplugged device shows as gone", wait(lambda: not dev("Late"))); c = Gear("Late"); check("remembers its settings when plugged in again", wait(lambda: dev("Late")) and dev("Late")["transport"])
# one FM-1, whatever its firmware calls it
def offline(n): return any(n in d["id"] and not d["online"] for d in st.get("devices", []))
def off(g, n): g.on = False; return wait(lambda: not dev(n))
F = Gear("M-VAVE FM-1"); wait(lambda: dev("M-VAVE FM-1")); cmd("set", id=dev("M-VAVE FM-1")["id"], rate=2, offset=7, transport=False, name="My synth"); time.sleep(.4); cmd("save_setup", name="FM set"); off(F, "M-VAVE FM-1")
F = Gear("h1 FM-1"); wait(lambda: dev("h1 FM-1")); d = dev("h1 FM-1") or {}; check("FM-1 with other firmware keeps its settings", d.get("rate") == 2 and d.get("offset") == 7 and d.get("transport") is False and d.get("name") == "My synth", d); check("  and its old name is gone", not offline("M-VAVE FM-1"))
cmd("set", id=d["id"], rate=1, offset=0, transport=True); time.sleep(.3); cmd("load_setup", name="FM set"); time.sleep(.5); check("a setup saved with the old firmware still fits", dev("h1 FM-1")["rate"] == 2 and dev("h1 FM-1")["offset"] == 7, dev("h1 FM-1")); cmd("delete_setup", name="FM set"); off(F, "h1 FM-1")
cmd("fm1_next"); time.sleep(.2); F = Gear("Oddly Named"); wait(lambda: dev("Oddly Named")); d = dev("Oddly Named") or {}; check("just installed firmware with any name keeps them too", d.get("rate") == 2 and d.get("name") == "My synth" and not offline("h1 FM-1"), d)
cmd("fm1_next"); cmd("fm1_next", on=False); time.sleep(.2); G = Gear("Other Box"); wait(lambda: dev("Other Box")); d = dev("Other Box") or {}; check("  but the next new device is its own, also after a failed install", d.get("rate") == 1 and d.get("kind") == "", d); off(G, "Other Box"); cmd("forget", id="TEST Other Box")
G = Gear("FM-1 second"); wait(lambda: dev("FM-1 second")); d = dev("FM-1 second") or {}; check("a second FM-1 connected as well stays separate", d.get("rate") == 1 and d.get("apart") and dev("Oddly Named")["rate"] == 2, d); off(G, "FM-1 second"); off(F, "Oddly Named")
F = Gear("Oddly Named"); wait(lambda: dev("Oddly Named")); check("  and both are remembered", dev("Oddly Named")["rate"] == 2 and offline("FM-1 second")); off(F, "Oddly Named"); [cmd("forget", id="TEST " + n) for n in ("Oddly Named", "FM-1 second")]
s.sendall(b'not json\n{"cmd":"tempo"}\n{"cmd":"set","id":"nope"}\n'); time.sleep(.4); n = st["beat"]; time.sleep(.3); check("bad messages do not break it", st["beat"] != n)
print(f"{ok} passed, {bad} failed")

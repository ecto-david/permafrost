"""Runs the real Live control script against a pretend Live, plus a pretend Mac network MIDI session. Prints what arrives."""
import sys, os, time, types, socket, struct, threading, json
sys.path.insert(0, os.environ.get("LIVE", "/usr/lib/permafrost/addons/shove/ableton-live")); out = open("/tmp/live.log", "w", buffering=1); say = lambda *a: print(*a, file=out)
class CS:
    def __init__(self, c): self.c = c
    def show_message(self, m): say("MESSAGE", m)
    def update_display(self): pass
    def disconnect(self): pass
for n in ("ableton", "ableton.v2", "ableton.v2.control_surface", "Live"): sys.modules[n] = types.ModuleType(n)
sys.modules["ableton.v2.control_surface"].ControlSurface = CS
class Spec:
    def __init__(self, pitch, start_time, duration, velocity=100, mute=False, probability=1.0): self.v = (pitch, round(start_time, 3), round(duration, 3), int(velocity), round(probability, 2))
sys.modules["Live"].Clip = types.SimpleNamespace(MidiNoteSpecification=Spec)
class Clip:
    name = ""
    def add_new_notes(self, n): self.notes = [x.v for x in n]; say("CLIP", self.name, "length", self.length, "notes", self.notes)
class Slot:
    has_clip = False
    def create_clip(self, l): assert not self.has_clip; self.clip = Clip(); self.clip.length = l; self.has_clip = True
class Song:
    root_note, scale_name = 9, "Dorian"
    def __init__(self):
        t = types.SimpleNamespace(name="1-MIDI", has_midi_input=True, clip_slots=[Slot(), Slot()], is_foldable=False, is_frozen=False); t.clip_slots[0].has_clip = True; self.tracks = [t]; self.scenes = ["a", "b"]; self.view = types.SimpleNamespace(selected_track=t, selected_scene="a")
    def create_scene(self, i): self.scenes.append("n"); self.tracks[0].clip_slots.append(Slot()); say("NEW SCENE")
import Shove
song = Song(); s = Shove.create_instance(None); s.song = song
def rtp(): # accepts one session the way macOS does, answers clock sync, prints notes
    c, d = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2)); c.bind(("0.0.0.0", 5004)); d.bind(("0.0.0.0", 5005))
    def run(k, name):
        while True:
            b, a = k.recvfrom(2000)
            if b[:2] == b"\xff\xff":
                if b[2:4] == b"IN": say("INVITE", name, b[16:].rstrip(b"\0").decode()); k.sendto(b"\xff\xffOK" + b[4:12] + struct.pack(">I", 77) + b"Mac\0", a)
                elif b[2:4] == b"CK" and b[8] == 0: k.sendto(b[:4] + struct.pack(">I", 77) + b"\1\0\0\0" + b[12:20] + struct.pack(">Q", int(time.time() * 1e4)) + b"\0" * 8, a)
                elif b[2:4] == b"CK": say("SYNC DONE")
                elif b[2:4] == b"BY": say("BYE")
            else: say("NOTE", b[13:].hex(), "seq", struct.unpack(">H", b[2:4])[0], "len", b[12] & 15, "ok" if len(b) == 13 + (b[12] & 15) and b[0] == 0x80 and b[1] & 127 == 0x61 else "BAD")
    threading.Thread(target=run, args=(c, "control"), daemon=True).start(); threading.Thread(target=run, args=(d, "data"), daemon=True).start()
rtp()
def bad(line):
    q = socket.create_connection(("127.0.0.1", 19841)); q.sendall(line); q.settimeout(3); time.sleep(.35)
    try: return q.recv(500).decode().strip()
    except TimeoutError: return "nothing"
def tease():
    time.sleep(1)
    for l in (b'{"op":"delete"}\n', b'nonsense\n', b'{"op":"clip","length":4,"notes":[[60,0,1,100,1e999]]}\n', b'{"op":"clip","length":4,"notes":[[200,0,1,100,100]]}\n', b'{"op":"clip","length":4,"notes":[]}\n'): say("REFUSED?", l[:46], bad(l))
threading.Thread(target=tease, daemon=True).start()
while True: s.update_display(); time.sleep(.1)

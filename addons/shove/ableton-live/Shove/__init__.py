"""Shove: lets the Shove app on a Permafrost tablet put clips into Ableton Live over the local network.

Choose "Shove" as a control surface in Live's Link, Tempo & MIDI settings. It announces itself on the local
network (UDP 19840) and accepts one kind of request (TCP 19841): "make a new MIDI clip with these notes".
It only ever fills an empty clip slot. It cannot change, delete, record or play anything already in the set.
Not made or endorsed by Ableton."""
import errno
import ipaddress
import json
import logging
import socket
import time

import Live

try:
    from ableton.v2.control_surface import ControlSurface
except ImportError:
    from _Framework.ControlSurface import ControlSurface

log = logging.getLogger("Shove")
HELLO, PORT, BIGGEST, MOST_NOTES = 19840, 19841, 1 << 20, 8192


def number(v, lo, hi):
    v = float(v)
    if not lo <= v <= hi:  # also refuses "not a number"
        raise ValueError("a value is out of range")
    return v


def read_request(line):
    """Check everything before touching the set."""
    j = json.loads(line)
    if not isinstance(j, dict) or j.get("op") != "clip":
        raise ValueError("unknown request")
    length, notes = number(j["length"], 0.25, 256), j["notes"]
    if not isinstance(notes, list) or not 0 < len(notes) <= MOST_NOTES:
        raise ValueError("no notes, or too many")
    out = []
    for p, at, dur, vel, chance in notes:
        out.append((int(number(p, 0, 127)), number(at, 0, 256), number(dur, 0.01, 256), number(vel, 1, 127), number(chance, 0, 100) / 100.0))
    return length, out, str(j.get("name") or "Shove")[:60]


class Shove(ControlSurface):
    def __init__(self, c_instance):
        super(Shove, self).__init__(c_instance)
        self._server, self._hello, self._peers, self._next, self._tries = None, None, {}, 0.0, 0.0
        self._open()

    def _open(self):
        try:
            self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server.bind(("0.0.0.0", PORT))
            self._server.listen(2)
            self._server.setblocking(False)
            self._hello = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._hello.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self._hello.setblocking(False)
            self.show_message("Shove is ready")
        except OSError as e:
            log.warning("could not start: %s", e)
            self._close()

    def _close(self):
        for s in [self._server, self._hello] + list(self._peers):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
        self._server, self._hello, self._peers = None, None, {}

    def disconnect(self):
        self._close()
        super(Shove, self).disconnect()

    def update_display(self):  # Live calls this about ten times a second
        super(Shove, self).update_display()
        now = time.time()
        try:
            if self._server is None:
                if now > self._tries:
                    self._tries = now + 10
                    self._open()
                return
            if now > self._next:
                self._next = now + 2
                self._announce()
            self._accept(now)
            for s in list(self._peers):
                self._read(s, now)
        except Exception:  # never let a network hiccup reach Live
            log.exception("Shove")

    def _announce(self):
        song = self.song() if callable(self.song) else self.song
        msg = json.dumps({"shove": 1, "name": "Ableton Live on " + socket.gethostname().split(".")[0], "port": PORT,
                          "root": int(getattr(song, "root_note", -1)), "scale": str(getattr(song, "scale_name", ""))})
        try:
            self._hello.sendto(msg.encode(), ("255.255.255.255", HELLO))
        except OSError:
            pass  # no network right now

    def _accept(self, now):
        try:
            s, who = self._server.accept()
        except OSError as e:
            if e.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.ECONNABORTED):
                raise
            return
        ip = ipaddress.ip_address(who[0])
        if len(self._peers) >= 2 or not (ip.is_private or ip.is_loopback or ip.is_link_local):
            s.close()
            return
        s.setblocking(False)
        self._peers[s] = [b"", now + 5]

    def _read(self, s, now):
        st, done = self._peers[s], False
        while True:
            try:
                d = s.recv(65536)
            except OSError as e:
                done = e.errno not in (errno.EAGAIN, errno.EWOULDBLOCK)
                break
            if not d:
                done = True
                break
            st[0] += d
            if b"\n" in st[0] or len(st[0]) > BIGGEST:
                break
        if b"\n" in st[0]:
            try:
                say, ok = self._make(*read_request(st[0].split(b"\n", 1)[0])), True
            except (ValueError, KeyError, TypeError) as e:
                say, ok = "Live could not use that clip: %s" % e, False
            except RuntimeError as e:
                say, ok = "Live refused: %s" % e, False
            try:
                s.sendall(json.dumps({"ok": ok, "say": say}).encode() + b"\n")
            except OSError:
                pass
            done = True
        if done or now > st[1] or len(st[0]) > BIGGEST:
            self._peers.pop(s, None)
            s.close()

    def _make(self, length, notes, name):
        song = self.song() if callable(self.song) else self.song
        track = song.view.selected_track
        if not getattr(track, "has_midi_input", False) or track not in list(song.tracks):
            raise RuntimeError("choose a MIDI track in Live first")
        if getattr(track, "is_foldable", False) or getattr(track, "is_frozen", False):
            raise RuntimeError("that track is a group or frozen. Choose another MIDI track")
        scenes, slots = list(song.scenes), list(track.clip_slots)
        first = scenes.index(song.view.selected_scene) if song.view.selected_scene in scenes else 0
        at = next((i for i in list(range(first, len(slots))) + list(range(first)) if not slots[i].has_clip), None)
        if at is None:
            song.create_scene(-1)
            slots = list(track.clip_slots)
            at = len(slots) - 1
        slots[at].create_clip(length)
        clip = slots[at].clip
        clip.name = name
        clip.add_new_notes(tuple(Live.Clip.MidiNoteSpecification(pitch=p, start_time=b, duration=d, velocity=v, probability=c) for p, b, d, v, c in notes))
        msg = "Added to %s, slot %d" % (track.name, at + 1)
        self.show_message("Shove: " + msg)
        return msg


def create_instance(c_instance):
    return Shove(c_instance)

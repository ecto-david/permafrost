"""A small stand-in for the 'mido' MIDI library, using the system's own MIDI connection (ALSA).
Only what the KO II library needs: list ports, send and receive messages."""
import ctypes as C, ctypes.util, select, os

_a = C.CDLL(ctypes.util.find_library("asound") or "libasound.so.2")
_P = C.c_void_p
_a.snd_seq_port_info_get_name.restype = _a.snd_seq_client_info_get_name.restype = _a.snd_strerror.restype = C.c_char_p
SYSEX, START, STOP, CLOCK, NOTEON, NOTEOFF = 130, 30, 32, 36, 6, 7
READ, WRITE = (1 | 32), (2 | 64)

class _Addr(C.Structure): _fields_ = [("client", C.c_ubyte), ("port", C.c_ubyte)]
class _Ext(C.Structure): _pack_ = 1; _fields_ = [("len", C.c_uint), ("ptr", _P)]
class _Data(C.Union): _fields_ = [("ext", _Ext), ("raw", C.c_ubyte * 12)]
class _Event(C.Structure):
    _fields_ = [("type", C.c_ubyte), ("flags", C.c_ubyte), ("tag", C.c_ubyte), ("queue", C.c_ubyte), ("time", C.c_uint * 2),
                ("source", _Addr), ("dest", _Addr), ("data", _Data)]
assert C.sizeof(_Event) == 28

class Message:
    def __init__(self, type, data=(), **k): self.type, self.data = type, bytes(data); self.__dict__.update(k)

class _Seq:
    def __init__(self, name, mode):
        self.h = _P(); r = _a.snd_seq_open(C.byref(self.h), b"default", mode, 1)
        if r < 0: raise OSError("MIDI is not available: " + _a.snd_strerror(r).decode())
        _a.snd_seq_set_client_name(self.h, name.encode())
    def close(self):
        if self.h: _a.snd_seq_close(self.h); self.h = None
    def __enter__(self): return self
    def __exit__(self, *a): self.close()

def _ports(cap):
    out, s = {}, _Seq("lookup", 1); ci, pi = _P(), _P(); _a.snd_seq_client_info_malloc(C.byref(ci)); _a.snd_seq_port_info_malloc(C.byref(pi))
    try:
        me = _a.snd_seq_client_id(s.h); _a.snd_seq_client_info_set_client(ci, -1)
        while _a.snd_seq_query_next_client(s.h, ci) >= 0:
            c = _a.snd_seq_client_info_get_client(ci)
            if c in (0, me): continue
            cn = _a.snd_seq_client_info_get_name(ci).decode(errors="replace")
            if cn.startswith("MIDI Brain") or cn == "Midi Through": continue
            _a.snd_seq_port_info_set_client(pi, c); _a.snd_seq_port_info_set_port(pi, -1)
            while _a.snd_seq_query_next_port(s.h, pi) >= 0:
                if _a.snd_seq_port_info_get_capability(pi) & cap == cap:
                    n = _a.snd_seq_port_info_get_port(pi); out[f"{cn}:{_a.snd_seq_port_info_get_name(pi).decode(errors='replace')} {c}:{n}"] = (c, n)
    finally:
        _a.snd_seq_client_info_free(ci); _a.snd_seq_port_info_free(pi); s.close()
    return out
def get_input_names(): return list(_ports(READ))
def get_output_names(): return list(_ports(WRITE))

class open_output(_Seq):
    def __init__(self, name, virtual=False):
        dest = None if virtual else _ports(WRITE).get(name)
        if not virtual and not dest: raise OSError(f"{name} is not connected")
        super().__init__(name if virtual else "Permafrost app", 1); self.p = _a.snd_seq_create_simple_port(self.h, b"out", READ, 1 << 20 | 2)
        _a.snd_seq_nonblock(self.h, 0); _a.snd_seq_set_client_pool_output(self.h, 1000)
        if dest:
            r = _a.snd_seq_connect_to(self.h, self.p, *dest)
            if r < 0: self.close(); raise OSError(f"could not open {name}: " + _a.snd_strerror(r).decode())
    def send(self, m):
        e = _Event(); e.queue = 253; e.source.port = self.p; e.dest = _Addr(254, 253)
        if m.type == "sysex":
            b = b"\xf0" + m.data + b"\xf7"; buf = C.create_string_buffer(b, len(b)); e.type = SYSEX; e.flags = 1 << 2; e.data.ext.len = len(b); e.data.ext.ptr = C.addressof(buf)
        elif m.type == "note_on": e.type = NOTEON; e.data.raw[0], e.data.raw[1], e.data.raw[2] = m.channel, m.note, m.velocity
        else: e.type = {"start": START, "stop": STOP, "clock": CLOCK}[m.type]
        r = _a.snd_seq_event_output_direct(self.h, C.byref(e))
        if r < 0: raise OSError("sending failed: " + _a.snd_strerror(r).decode())

class open_input(_Seq):
    def __init__(self, name, virtual=False):
        src = None if virtual else _ports(READ).get(name)
        if not virtual and not src: raise OSError(f"{name} is not connected")
        super().__init__(name if virtual else "Permafrost app", 2); self.p = _a.snd_seq_create_simple_port(self.h, b"in", WRITE, 1 << 20 | 2); self.part = bytearray()
        _a.snd_seq_set_client_pool_input(self.h, 2000)
        if src: _a.snd_seq_connect_from(self.h, self.p, *src)
    def poll(self):
        ev = C.POINTER(_Event)()
        while _a.snd_seq_event_input(self.h, C.byref(ev)) >= 0:
            e = ev.contents
            if e.type == SYSEX: # long messages arrive in pieces
                b = C.string_at(e.data.ext.ptr, e.data.ext.len)
                if b[:1] == b"\xf0": self.part = bytearray()
                self.part += b
                if self.part[-1:] == b"\xf7" and self.part[:1] == b"\xf0": d = bytes(self.part[1:-1]); self.part = bytearray(); return Message("sysex", data=d)
            elif e.type in (START, STOP, CLOCK, 31): return Message({START: "start", STOP: "stop", CLOCK: "clock", 31: "continue"}[e.type])
            elif e.type in (NOTEON, NOTEOFF): return Message("note_on" if e.type == NOTEON else "note_off", channel=e.data.raw[0], note=e.data.raw[1], velocity=e.data.raw[2])
        return None

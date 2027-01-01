"""A pretend EP-133 for testing: speaks enough of the file protocol for the KO II app. Never touches a real device."""
import sys, os, time, json, struct, math; sys.path[:0] = [os.environ.get("ADDON", "/usr/lib/permafrost/addons/ko2-samples"), os.environ.get("PY", "/usr/lib/permafrost/py")]
import mido
from epsysex.sysex import pack7, unpack7
NAME = sys.argv[1] if len(sys.argv) > 1 else "EP-133"
def tone(f, n): return b"".join(struct.pack("<h", int(12000 * math.sin(i * f / 7450) * (1 - i / n))) for i in range(n))
S = {i: {"name": nm, "data": tone(f, n), "meta": {"channels": 1, "samplerate": 46875, "format": "s16", "crc": 1, "name": nm, "sound.playmode": "oneshot", "envelope.release": 255, "sound.amplitude": 100, "time.mode": "off", "sample.start": 0, "sample.end": n}} for i, nm, f, n in ((1, "micro kick", 60, 9000), (2, "snare dry", 200, 7000), (100, "bass sub", 55, 20000), (400, "keys warm", 440, 30000))}
P = {1: os.urandom(5120), 2: os.urandom(10240)}; active = {2000: 3000, 3100: 3200, 4100: 4200, 3200: 3201, 4200: 4201}; put = None; get = b""; played = []; log = open("/tmp/ko2.log", "w", buffering=1)
def node(f):
    if 1 <= f <= 999 and f in S: return S[f]["name"] + ".pcm", S[f]["data"], 1000, 5
    if f >= 3000 and (f - 3000) % 1000 == 0 and (f - 3000) // 1000 + 1 in P: p = (f - 3000) // 1000 + 1; return f"{p:02d}", P[p], 2000, 6
def entry(f): n, d, _, fl = node(f); return struct.pack(">HBI", f, fl, len(d)) + n.encode() + b"\0"
def handle(b):
    global put, get
    c = b[0]
    if c == 1: return 0, b"\0" + struct.pack(">I", 512)
    if c == 4:
        pg, nd = struct.unpack(">HH", b[1:5]); ids = sorted(S) if nd == 1000 else [3000 + (p - 1) * 1000 for p in sorted(P)] if nd == 2000 else []; per = 3; part = ids[pg * per:pg * per + per]
        return 0, struct.pack(">H", pg) + b"".join(entry(i) for i in part)
    if c == 0x0b:
        f = struct.unpack(">H", b[1:3])[0]; n = node(f)
        return (0, struct.pack(">HHBI", f, n[2], n[3], len(n[1])) + n[0].encode() + b"\0") if n else (1, b"no such file")
    if c == 3 and b[1] == 0:
        f = struct.unpack(">H", b[2:4])[0]; n = node(f)
        if not n: return 1, b"no such file"
        get = n[1]; return 0, struct.pack(">HBI", f, n[3], len(n[1])) + n[0].encode() + b"\0"
    if c == 3: pg = struct.unpack(">H", b[2:4])[0]; return 0, struct.pack(">H", pg) + get[pg * 324:pg * 324 + 324]
    if c == 2 and b[1] == 0: fl, f, par, n = struct.unpack(">BHHI", b[2:11]); r = b[11:].split(b"\0", 1); put = [f, par, n, r[0].decode(), bytearray(), r[1] if len(r) > 1 else b""]; return 0, struct.pack(">H", f)
    if c == 2:
        d = b[4:]
        if d: put[4] += d; return 0, b""
        f, par, n, nm, data, extra = put
        if len(data) != n: return 1, b"wrong size"
        if par == 2000: P[(f - 3000) // 1000 + 1] = bytes(data)
        else:
            m = {}
            try: m = json.loads(extra.split(b"\0")[0] or b"{}")
            except ValueError: pass
            S[f] = {"name": m.get("name", nm), "data": bytes(data), "meta": {"channels": 1, "samplerate": 46875, "format": "s16", "crc": 1, "name": nm, "sound.playmode": "oneshot", "envelope.release": 255, **m}}
        log.write(f"put {f} {nm} {n}\n"); return 0, b""
    if c == 6: f = struct.unpack(">H", b[1:3])[0]; log.write(f"delete {f}\n"); return (0, b"") if S.pop(f, None) else (1, b"no such file")
    if c == 5: f = struct.unpack(">H", b[2:4])[0]; log.write(f"play {f}\n"); return 0, b""
    if c == 7 and b[1] == 2:
        f, pg = struct.unpack(">HH", b[2:6]); key = b[6:].split(b"\0")[0].decode(); m = S[f]["meta"] if f in S else {"active": active.get(f, 0)}; m = {key: m.get(key)} if key else m
        t = json.dumps(m, separators=(",", ":")).encode(); part = t[pg * 200:pg * 200 + 200]; last = (pg + 1) * 200 >= len(t); return 0, struct.pack(">H", pg) + part + (b"\0" if last else b"")
    if c == 7: # a real one refuses numbers for these two
        f = struct.unpack(">H", b[2:4])[0]; m = json.loads(b[4:].split(b"\0")[0])
        if any(k in m and not isinstance(m[k], str) for k in ("sound.playmode", "time.mode")): return 1, b"bad value"
        if f in S: S[f]["meta"].update(m); S[f]["name"] = S[f]["meta"]["name"]
        else: active[f] = m.get("active")
        log.write(f"meta {f} {m}\n"); return 0, b""
    return 1, b"unknown command"
i, o = mido.open_input(NAME, virtual=True), mido.open_output(NAME, virtual=True); clocks = 0
while True:
    m = i.poll()
    if not m: time.sleep(.0005); continue
    if m.type == "clock": clocks += 1; log.write("clock\n") if clocks % 240 == 0 else None
    if m.type != "sysex" or m.data[:3] != b"\0\x20\x76" or len(m.data) < 9: continue
    d = m.data
    try: st, r = handle(bytes(unpack7(d[8:])))
    except Exception as e: log.write(f"ERR {e!r}\n"); st, r = 1, repr(e).encode()
    o.send(mido.Message("sysex", data=list(d[:5]) + [d[5] & 0x1F | 0x20, d[6], d[7], st] + list(pack7(r))))

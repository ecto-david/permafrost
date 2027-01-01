"""The KO II app's own working parts against the pretend KO II."""
import sys, os, time, json, io, wave, zipfile, tempfile; P = os.environ.get("PY", "/usr/lib/permafrost/py"); sys.path[:0] = [os.environ.get("ADDON", "/usr/lib/permafrost/addons/ko2-samples"), P]
import numpy as np, ko2
ok = bad = 0
def check(n, c, info=""):
    global ok, bad
    if c: ok += 1
    else: bad += 1
    print(("ok   " if c else "FAIL ") + n, info, flush=True)
k = ko2.Ko2(); s = k.sounds(); check("lists sounds", sorted(s) == [1, 2, 100, 400], [(x["slot"], x["name"], x["size"]) for x in s.values()])
d = k.details(s[100]); check("reads details", d["name"] == "bass sub" and d["rate"] == 46875, d["name"]); check("lists projects", k.projects() == [1, 2], k.projects()); T = tempfile.mkdtemp()
# sound conversion: a 440 Hz stereo 44.1 kHz file must stay 440 Hz
r = 44100; t = np.arange(r) / r; a = np.stack([np.sin(2 * np.pi * 440 * t) * .5] * 2, 1); w = os.path.join(T, "tone.wav"); open(w, "wb").write(ko2.wav_bytes((a * 32767).astype("<i2").tobytes(), r, 2)); x, sr = ko2.load_audio(w); check("opens a WAV", x.shape == (r, 2) and sr == r, x.shape)
for rate in (46875, 26250, 11025):
    pcm, ch = ko2.prepare(x, sr, dst=rate); y = np.frombuffer(pcm, "<i2") / 32767; f = np.argmax(np.abs(np.fft.rfft(y * np.hanning(len(y))))) * rate / len(y); check(f"converts to {rate} Hz", ch == 1 and abs(len(y) - rate) <= 2 and abs(f - 440) < 1.5 and abs(np.abs(y).max() - .5) < .02, f"{f:.1f} Hz, peak {np.abs(y).max():.3f}, {len(y)} samples")
pcm, ch = ko2.prepare(x, sr); t0 = time.time(); k.write(5, pcm, "my tone", 46875, ch); check("sends and reads back a sound", k.read(5) == pcm, f"{len(pcm)} bytes in {time.time()-t0:.1f} s"); check("name is stored", k.details(k.sounds()[5])["name"] == "my tone")
k.c.set_sample_metadata(5, {"name": "renamed"}); check("renames", k.details(k.sounds()[5])["name"] == "renamed")
f = os.path.join(T, "b.pak"); n = ko2.backup(k, f, lambda *_: None); check("backs up everything", n == (5, 2), n); z = zipfile.ZipFile(f); check("  in the maker's layout", "/meta.json" in z.namelist() and "/projects/P01.tar" in z.namelist() and "/sounds/001 micro kick.wav" in z.namelist())
before = {i: k.read(i) for i in k.sounds()}; proj = k.c.read_project_archive(1)[0]; k.c.delete_sound(2); k.write(1, pcm, "wrong", 46875, 1); k.c.write_project_archive(1, b"x" * 512); check("(damaged on purpose)", 2 not in k.sounds())
r = ko2.restore(k, f, True, lambda *_: None); after = {i: k.read(i) for i in k.sounds()}; check("restore brings back every sound and project", after == before and k.c.read_project_archive(1)[0] == proj, r); check("  names too", k.details(k.sounds()[1])["name"] == "micro kick", k.details(k.sounds()[1])["name"])
try: ko2.read_pak(w); check("refuses a file that is not a backup", False)
except (ValueError, zipfile.BadZipFile): check("refuses a file that is not a backup", True)
print(f"{ok} passed, {bad} failed")

"""Hardware detection against pretend tablets: no real device needed. Run with: python3 tests/test_hardware.py"""
import os, struct, subprocess, sys, tempfile
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../overlay/usr/lib/permafrost/hardware"); ok = bad = 0

def tablet(files):
    root = tempfile.mkdtemp()
    for path, data in files.items():
        p = root + path; os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f: f.write(data if isinstance(data, bytes) else data.encode())
    # "-I" in the tool's first line ignores PYTHON* settings only, so this one still arrives
    r = subprocess.run([sys.executable, "-I", TOOL, "show"], env={**os.environ, "PERMAFROST_TEST_ROOT": root}, capture_output=True, text=True, check=True)
    return dict(l.split("=", 1) for l in r.stdout.replace('"', "").splitlines())

def check(name, got, **want):
    global ok, bad
    for k, v in want.items():
        if got[k] == v: ok += 1
        else: bad += 1; print(f"FAIL {name}: {k} should be {v!r}, is {got[k]!r}")

turn = lambda d: struct.pack(">I", d); PANEL = "/proc/device-tree/soc/dsi@14014000/panel@0/rotation"; G = str(64 * 1024 * 2048)
duet = {PANEL: turn(270), "/proc/device-tree/model": "MediaTek krane sku176 board\0", "/sys/class/drm/card0-DSI-1/status": "connected\n", "/sys/class/drm/card0-DP-1/status": "disconnected\n",
        "/sys/class/power_supply/sbs-12-000b/type": "Battery", "/sys/class/power_supply/sbs-12-000b/charge_full": "7000000", "/sys/class/power_supply/sbs-12-000b/capacity": "47",
        "/sys/class/power_supply/aaa-pen/type": "Battery", "/sys/class/power_supply/aaa-pen/scope": "Device", "/sys/class/power_supply/aaa-pen/capacity": "80",
        "/sys/class/power_supply/aab-empty/type": "Battery", "/sys/class/power_supply/aab-empty/capacity": "0", "/sys/class/power_supply/CROS_USBPD_CHARGER0/type": "USB",
        "/sys/block/mmcblk0/size": G, "/sys/block/mmcblk0/removable": "0", "/sys/block/mmcblk0/device/type": "MMC", "/sys/block/mmcblk0boot0/size": "8192", "/sys/block/sda/size": G, "/sys/block/sda/removable": "1", "/running-from": "sda"}
check("Duet", tablet(duet), OUTPUT="DSI-1", ROTATE="90", BATTERY="sbs-12-000b", INTERNAL="/dev/mmcblk0", SCALE="auto", MODEL="MediaTek krane sku176 board")
check("Duet running from its own drive", tablet({**duet, "/running-from": "mmcblk0"}), INTERNAL="")
check("SD card in the slot", tablet({**duet, "/sys/block/mmcblk1/size": G, "/sys/block/mmcblk1/device/type": "SD"}), INTERNAL="/dev/mmcblk0")
check("two built-in drives: do not guess", tablet({**duet, "/sys/block/nvme0n1/size": G, "/sys/block/nvme0n1/removable": "0"}), INTERNAL="")
check("local settings win", tablet({**duet, "/etc/permafrost/device.conf": 'ROTATE=180\nNAME="x"\n', "/etc/permafrost/local.conf": '# mine\nROTATE=270\nSCALE="1.25"\n'}), ROTATE="270", SCALE="1.25")
check("nothing odd reaches the shell", tablet({**duet, "/etc/permafrost/local.conf": "OUTPUT=DSI-1$(reboot)`x`;y\n"}), OUTPUT="DSI-1(reboot)xy")
for degrees, want in ((0, "normal"), (90, "270"), (180, "180"), (270, "90")): check(f"panel mounted at {degrees}", tablet({PANEL: turn(degrees)}), ROTATE=want)
check("laptop", tablet({"/sys/class/drm/card1-eDP-1/status": "connected", "/sys/class/drm/card1-HDMI-A-1/status": "connected", "/sys/class/dmi/id/sys_vendor": "ACME", "/sys/class/dmi/id/product_name": "Pad 3",
      "/sys/class/power_supply/BAT0/type": "Battery", "/sys/class/power_supply/BAT0/energy_full": "50000000", "/sys/class/power_supply/BAT0/capacity": "0"}), OUTPUT="eDP-1", ROTATE="normal", BATTERY="BAT0", MODEL="ACME Pad 3")
check("nothing at all", tablet({"/proc/empty": ""}), OUTPUT="", ROTATE="normal", BATTERY="", INTERNAL="", MODEL="unknown")
print(f"{ok} passed, {bad} failed"); sys.exit(bool(bad))

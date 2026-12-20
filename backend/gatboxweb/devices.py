# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""GET /api/devices: the USB devices GATBOX works with, from sysfs (no device is opened; the logger owns the port).

USB IDs read off this Pi with lsusb (2026-09-28), not guessed:
    DMM adapter   067b:xxxx  any Prolific (VID 067b), the same match as udev's /dev/gatbox-dmm rule
                             (the CableCreation PL-2303 reads 067b:23a3)
    T48           a466:0a53  XGecu T48 (lsusb calls it TL866II Plus; minipro -L sees a T48)
    touch         0eef:0005  Waveshare 7" (C) capacitive panel, D-WAV Scientific
    scanner       af99:8002  Eyoyo EY-H2 ("Totinfo TOT2D PRODUCT HID KBW", a keyboard wedge; confirmed with a test
                             scan 2026-09-28)
    analyzer      0925:3881  the 8-channel FX2 logic analyzer (lsusb: Lakeview Research Saleae Logic), read off the Pi
                             2026-12-07 (LOGIC, Task 0). The ID stays the same once sigrok has loaded fx2lafw into it;
                             only its strings change, to manufacturer "sigrok", product "fx2lafw" (Task 0b)
"""
import glob
import json
import os

from . import config
from .live import LIVE

USB = os.environ.get("GATBOX_SYS_USB", "/sys/bus/usb/devices")     # the env: tests only (a fake analyzer)
DMM_VID = "067b"
T48 = ("a466", "0a53")
TOUCH = ("0eef", "0005")
SCANNER = ("af99", "8002")
ANALYZER = ("0925", "3881")


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def usb():
    """[{id, vid, pid, product, manufacturer, path}] for every USB device (not the root hubs' interfaces)."""
    out = []
    for d in sorted(glob.glob(os.path.join(USB, "*"))):
        vid, pid = _read(os.path.join(d, "idVendor")), _read(os.path.join(d, "idProduct"))
        if vid and pid:
            out.append({"id": f"{vid}:{pid}", "vid": vid, "pid": pid, "product": _read(os.path.join(d, "product")),
                        "manufacturer": _read(os.path.join(d, "manufacturer")), "path": os.path.basename(d)})
    return out


def _tty(dev):
    """The ttyUSB* a USB serial adapter was given (from its interface directories)."""
    for t in glob.glob(os.path.join(USB, dev["path"] + ":*", "ttyUSB*")):
        return os.path.basename(t)
    return None


def scanner(devs):
    """The EY-H2: plugged in (sysfs) and held by gatbox-scand (its state file: grabbed = scans can't type into windows)."""
    d = next((d for d in devs if (d["vid"], d["pid"]) == SCANNER), None)
    try:
        with open(config.SCAND_STATE) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = None
    return {"present": bool(d), "usb_id": d and d["id"], "product": d and d["product"],
            "daemon": st is not None, "grabbed": bool(st and st.get("grabbed") and d),
            "scans": st.get("scans") if st else None, "last": st.get("last") if st else None}


def analyzer(devs=None):
    """The logic analyzer, from sysfs only (gatbox-web never opens it): plugged in, and whether fx2lafw is running in it
    (sigrok loads the firmware into its RAM at first contact after each plug-in, and its strings change then)."""
    d = next((d for d in (usb() if devs is None else devs) if (d["vid"], d["pid"]) == ANALYZER), None)
    return {"present": bool(d), "usb_id": d and d["id"], "product": d and d["product"],
            "firmware": bool(d and d["manufacturer"] == "sigrok" and d["product"] == "fx2lafw")}


def snapshot():
    devs = usb()
    adapter = next((d for d in devs if d["vid"] == DMM_VID), None)
    t48 = next((d for d in devs if (d["vid"], d["pid"]) == T48), None)
    touch = next((d for d in devs if (d["vid"], d["pid"]) == TOUCH), None)
    last, age = LIVE.last, LIVE.age()
    flowing = LIVE.logging()
    return {
        "dmm": {"adapter": {"present": bool(adapter), "usb_id": adapter and adapter["id"],
                            "product": adapter and adapter["product"], "tty": adapter and _tty(adapter)},
                "readings": {"flowing": flowing, "age_s": age, "mode": last["mode"] if (last and flowing) else None,
                             "file": LIVE.name if flowing else None},
                "chain": "UT61E → UT-D02 → PL-2303 → /dev/gatbox-dmm (19200 7O1, sigrok uni-t-ut61e-ser)"},
        "t48": {"present": bool(t48), "usb_id": t48 and t48["id"], "product": t48 and t48["product"]},
        "scanner": scanner(devs),
        "touch": {"present": bool(touch), "usb_id": touch and touch["id"], "product": touch and touch["product"]},
        "logic": analyzer(devs),
        "usb": devs,
    }

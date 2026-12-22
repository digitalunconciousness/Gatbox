# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""LOGIC captures on disk and the sigrok-cli calls on them (docs/plans/2026-12-07-logic.md).

logic.py analyses; this module names, files and reads. The capture job (tools/gatbox-logic), gatbox-web
(gatboxweb/logic.py) and the desk tool (tools/gatbox-logic-desk) all use it, so an id, a folder and a sidecar mean the
same thing everywhere.

The archive: <root>/<slug>/<id>.sr + <id>.json, root /srv/gatbox/logic, <slug> a roster slug or _unassigned, like the
ROM archive. An id is unique across the whole archive (a capture moving to another machine keeps it) and no file is
ever overwritten. Every sigrok-cli argument is an argv item, never a shell string; ids, slugs and decoder specs are
checked against the patterns below before any path or argument is built from them.
"""
import glob
import json
import os
import re
import subprocess
import time
import zipfile

from . import logic

ROOT = os.environ.get("GATBOX_LOGIC", "/srv/gatbox/logic")
UNASSIGNED = "_unassigned"
SIGROK = os.environ.get("GATBOX_SIGROK", "sigrok-cli")
DRIVER = "fx2lafw"

# What a capture may ask for. The FX2 streams to the host as it samples, so the ceiling is the Pi, not the analyzer.
# Measured on the Pi by LOGIC v2's Task 0 (2026-12-09, BRINGUP LOGIC v2), the analyzer behind the MEGA4 and
# gatbox-raillog running: written to /tmp (RAM), every rate up to 16 MHz returned every sample asked for, up to 10 s.
# At 24 MHz, 250 ms and 2 s came back whole, and 1 s, 5 s and 10 s stopped about 1.2 s in with no data; 2 s is also
# what Task 0b (2026-12-07) measured clean, so 24 MHz stops there. Written to the SD card, the same lengths came back
# short from 5 s on (22 to 80 %), so the job captures into its own /tmp and copies the file into the archive after
# (tools/gatbox-logic, do_capture).
RATES = [1_000_000, 2_000_000, 4_000_000, 8_000_000, 12_000_000, 16_000_000, 24_000_000]
DURATIONS_MS = [1, 5, 10, 50, 100, 250, 500, 1000, 2000, 5000, 10000]
MAX_MS = {1_000_000: 10000, 2_000_000: 10000, 4_000_000: 10000, 8_000_000: 10000, 12_000_000: 10000,
          16_000_000: 10000, 24_000_000: 2000}          # the longest capture each rate may ask for
MAX_SAMPLES = max(r * MAX_MS[r] // 1000 for r in RATES)  # 160 M (16 MHz x 10 s): the largest any rate allows

ID_RE = re.compile(r"^[0-9]{8}_[0-9]{6}(_[A-Za-z0-9-]{1,40})?$")
SPEC_RE = re.compile(r"^[a-z0-9_]+(:[a-z0-9_]+=[A-Za-z0-9_.]+)*$")      # i2c:scl=D1:sda=D0
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")                      # a roster slug (gatboxweb/roster.py)
CHANNEL_RE = re.compile(r"^D[0-7]$")
_LABEL_JUNK = re.compile(r"[^A-Za-z0-9-]+")
_ANNOT = re.compile(r"^(\d+)-(\d+)\s+(.*)$")                           # --protocol-decoder-samplenum lines
_BIT = re.compile(r"^\S+: [01]$")                                      # per-bit annotations ("i2c-1: 0"): noise


# ------------------------------------------------------------------------------------------------ names and folders
def slugify(label):
    """A label as it goes into an id: letters, digits and '-', at most 40."""
    return _LABEL_JUNK.sub("-", (label or "").strip()).strip("-").lower()[:40].strip("-")


def check_id(cid):
    if not isinstance(cid, str) or not ID_RE.match(cid):
        raise ValueError("bad capture id")
    return cid


def folder_for(machine):
    """The folder a machine's captures live in: its slug, or _unassigned for none."""
    if machine in (None, "", "unassigned", UNASSIGNED):
        return UNASSIGNED
    if not isinstance(machine, str) or not SLUG_RE.match(machine) or len(machine) > 64:
        raise ValueError("machine: not a roster slug: %r" % (machine,))
    return machine


def machine_of(folder):
    return "" if folder == UNASSIGNED else folder


def _folders(root):
    for d in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if (d == UNASSIGNED or SLUG_RE.match(d)) and os.path.isdir(os.path.join(root, d)):
            yield d


def find(cid, root=None):
    """(folder, .sr path, .json path) of a capture, wherever it is filed. FileNotFoundError when there is none. The
    .sr's real path must be inside the archive: a link out of it is never followed."""
    root = root or ROOT
    check_id(cid)
    real_root = os.path.realpath(root)
    for folder in _folders(root):
        sr = os.path.join(root, folder, cid + ".sr")
        if os.path.isfile(sr):
            real = os.path.realpath(sr)
            if not real.startswith(real_root + os.sep):
                break
            return folder, sr, sr[:-3] + ".json"
    raise FileNotFoundError(cid)


def exists(cid, root=None):
    try:
        find(cid, root)
        return True
    except FileNotFoundError:
        return False


def new_id(label, root=None, now=None):
    """YYYYmmdd_HHMMSS[_label], local time, and free across the whole archive: a second capture in the same second
    (or with the same label) gets -2, -3 ... on its label."""
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(now))
    lab = slugify(label)
    cid = stamp + ("_" + lab if lab else "")
    n = 2
    while exists(cid, root):
        tail = "-%d" % n
        cid = stamp + "_" + ((lab[:40 - len(tail)].rstrip("-") + tail) if lab else str(n))
        n += 1
    return cid


# ------------------------------------------------------------------------------------------------ sidecars
def write_json(path, obj):
    """Atomically: a temporary file beside it, then a rename."""
    tmp = os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def read_meta(cid, root=None):
    """The sidecar, with the folder it is filed in. A capture with no sidecar (or a damaged one) still opens: id,
    machine from its folder, no channel names, no checks."""
    folder, sr, js = find(cid, root)
    meta = {}
    try:
        with open(js, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    meta = dict({"id": cid, "label": "", "notes": "", "channels": {}, "checks": [], "decoder": "", "preset": ""}, **meta)
    meta["id"] = cid
    meta["machine"] = machine_of(folder)            # the folder is the truth: the sidecar follows it on a move
    meta["folder"] = folder
    return meta


def clean_channels(ch):
    out = {}
    for k, v in (ch or {}).items() if isinstance(ch, dict) else ():
        if CHANNEL_RE.match(str(k)) and isinstance(v, str):
            out[k] = v.strip()[:24]
    return out


PRESET_COPIES = ("checks", "readings", "pins", "expect", "expect_source")   # what a capture's sidecar keeps of its preset


def from_preset(pr):
    """The parts of a preset a capture's sidecar keeps, so the capture still reads the same if the preset changes."""
    return {k: pr.get(k, [] if k in ("checks", "readings") else {}) for k in PRESET_COPIES}


def preset_parts(meta, presets=None):
    """What a sidecar keeps of its preset (readings, pins, expect), from the preset it names when it is older than
    those (rule 14: an old sidecar is read as it is, never rewritten). A preset that is gone gives nothing."""
    parts = {k: meta[k] for k in ("readings", "pins", "expect") if k in meta}
    if len(parts) < 3:
        try:
            pr = (presets if presets is not None else load_presets()).get(meta.get("preset") or "") or {}
        except (OSError, ValueError):
            pr = {}
        parts = dict(from_preset(pr), **parts)
    return parts


def edit(meta, req, presets):
    """A sidecar with an edit applied (POST /api/logic/meta): label, notes, SWEEP, KNOWN GOOD, channel names, a preset (which brings its
    checks, readings, pins, expectations, decoder and channel names; channel names sent in the same request win, so
    a relabel survives choosing the preset). Pure; the machine (a move) is the caller's."""
    m = dict(meta)
    for k in ("label", "notes"):
        if k in req:
            if not isinstance(req[k], str):
                raise ValueError("%s: text" % k)
            m[k] = req[k].strip()[:200]
    if "channels" in req:
        if not isinstance(req["channels"], dict):
            raise ValueError("channels: {D0: name, ...}")
        m["channels"] = clean_channels(req["channels"])
    if "sweep" in req:                        # SWEEP: the inputs were moved during the capture (READINGS flags a still one)
        if not isinstance(req["sweep"], bool):
            raise ValueError("sweep: true or false")
        m["sweep"] = req["sweep"]
    if "reference" in req:                    # KNOWN GOOD (LOGIC v3, C1): a good board's capture, for COMPARE
        if not isinstance(req["reference"], bool):
            raise ValueError("reference: true or false")
        m["reference"] = req["reference"]     # when it was marked: the job's (do_meta), so this stays pure
    if "preset" in req:
        pr = presets.get(req["preset"]) if isinstance(req["preset"], str) else None
        if pr is None:
            raise ValueError("no such preset: %r" % (req["preset"],))
        m.update(from_preset(pr), preset=req["preset"], decoder=pr.get("decoder", ""),
                 channels=clean_channels(req["channels"] if "channels" in req else pr.get("channels", {})))
    return m


def summary_row(meta, sr_path):
    row = {k: meta.get(k) for k in ("id", "label", "machine", "preset", "samplerate", "duration_ms", "samples",
                                    "created", "short", "example", "source", "clock", "reference", "trigger")}
    try:
        row["size"] = os.path.getsize(sr_path)
    except OSError:
        row["size"] = None
    return row


def list_captures(root=None, machine=None):
    """Newest first (ids start with their time). machine None = every folder; "" = _unassigned only."""
    root = root or ROOT
    folders = [folder_for(machine)] if machine is not None else list(_folders(root))
    out = []
    for folder in folders:
        for sr in glob.glob(os.path.join(root, folder, "*.sr")):
            cid = os.path.basename(sr)[:-3]
            if not ID_RE.match(cid):
                continue
            try:
                out.append(summary_row(read_meta(cid, root), sr))
            except (OSError, ValueError):
                continue
    return sorted(out, key=lambda r: r["id"], reverse=True)


def move(cid, machine, root=None):
    """File a capture under another machine (POST /api/logic/meta with machine). The pair moves, its id stays, and
    nothing at the destination is overwritten. Returns the new folder."""
    root = root or ROOT
    folder, sr, js = find(cid, root)
    dest = folder_for(machine)
    if dest == folder:
        return folder
    d = os.path.join(root, dest)
    os.makedirs(d, exist_ok=True)
    nsr, njs = os.path.join(d, cid + ".sr"), os.path.join(d, cid + ".json")
    if os.path.exists(nsr) or os.path.exists(njs):
        raise FileExistsError("%s is already filed under %s" % (cid, dest))
    meta = read_meta(cid, root)
    meta.pop("folder", None)
    meta["machine"] = machine_of(dest)
    write_json(njs, meta)          # sidecar first: a .sr is never anywhere without one, and a stray old .json is ignored
    os.rename(sr, nsr)
    try:
        os.remove(js)
    except FileNotFoundError:
        pass
    return dest


# ------------------------------------------------------------------------------------------------ presets
def load_presets(path=None):
    """data/gatbox-logic-presets.json: {id: {name, for, channels, pins, expect, rate, ms, clip, checks, readings,
    decoder}}. channels: {D0: signal}; pins and expect are keyed by signal, so they follow a relabel."""
    if path is None:
        from . import profiles
        path = os.path.join(profiles.data_dir(), "gatbox-logic-presets.json")
    with open(path, encoding="utf-8") as f:
        p = json.load(f)
    if not isinstance(p, dict):
        raise ValueError("presets: expected an object")
    return p


# CLIP CHECK (C6): a short capture that isn't kept, to see which hooks are on something before the real one.
CLIPCHECK_RATE, CLIPCHECK_MS = 4_000_000, 100
CLIPCHECK_FRESH_S = 600       # a clip check this recent goes into the next capture's sidecar (the owner's Q2)

# HUNT (LOGIC v4b, P1): captures again and again until one is wrong. Each ends by itself at whichever cap comes first.
HUNT_MAX_S = 1800             # 30 minutes
HUNT_MAX_N = 500              # captures
HUNT_EDGES = 500_000          # each capture is judged with gatbox-web's edge limit (gatboxweb/logic.py MAX_EDGES)

# Where each of the job's limits comes from (v4a B3), in logic.source_text's kinds. tests/test_logic.py checks them.
THRESHOLDS = {
    "hunt_max": {"value": (HUNT_MAX_S, HUNT_MAX_N), "source": {
        "kind": "gatbox", "why": "a HUNT ends by itself after 30 minutes or 500 captures, whichever comes first (the LOGIC "
                                 "v4 note, the owner's to change)."}},
    "max_ms": {"value": MAX_MS, "source": {
        "kind": "field", "date": "2026-12-09", "record": "LOGIC v2's Task 0 on the Pi (BRINGUP.md)",
        "what": "written to /tmp, every rate up to 16 MHz came back whole at 10 s, and 24 MHz at 2 s"}},
    "clipcheck": {"value": (CLIPCHECK_RATE, CLIPCHECK_MS), "source": {
        "kind": "gatbox", "why": "100 ms at 4 MHz: long enough to see a strobe that runs every few ms, short enough to "
                                 "answer at once."}},
    "clipcheck_fresh_s": {"value": CLIPCHECK_FRESH_S, "source": {
        "kind": "gatbox", "why": "a CLIP CHECK from the last 10 minutes goes into the next capture's sidecar (the "
                                 "owner's answer to LOGIC v2's Q2)."}},
}


# ------------------------------------------------------------------------------------------------ .sr files
def sr_info(path):
    """(samplerate, samples) read from a sigrok session file itself: a zip holding 'metadata' and the logic data
    ('logic-1-1', 'logic-1-2' ...), one unit per sample. ValueError when it isn't one."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "metadata" not in names or "version" not in names:
                raise ValueError("not a sigrok session file")
            meta = z.read("metadata").decode("utf-8", "replace")
            unit, rate, cap = 1, None, "logic-1"
            for line in meta.splitlines():
                k, _, v = line.partition("=")
                if k == "unitsize":
                    unit = max(int(v), 1)
                elif k == "samplerate":
                    rate = logic._parse_rate(v)
                elif k == "capturefile":
                    cap = v.strip()
            size = sum(i.file_size for i in z.infolist()
                       if i.filename == cap or i.filename.startswith(cap + "-"))
    except (zipfile.BadZipFile, OSError) as e:
        raise ValueError("not a sigrok session file: %s" % e)
    return rate, size // unit


# ------------------------------------------------------------------------------------------------ sigrok-cli
def _env():
    """sigrok-cli's environment. gatbox-web is a DynamicUser with no $HOME, and GLib inside sigrok-cli then looks the
    user up, fails, and says so on every run (the Pi, Task 0b): give it /tmp, which is the service's own."""
    env = dict(os.environ)
    env.setdefault("HOME", "/tmp")
    return env


def run(args, timeout):
    """sigrok-cli with these argv items. (returncode, stdout, stderr without Python's warnings)."""
    p = subprocess.run([SIGROK] + list(args), capture_output=True, text=True, timeout=timeout, env=_env())
    return p.returncode, p.stdout, clean_err(p.stderr)


def clean_err(err):
    """sigrok's stderr without the SyntaxWarnings a newer Python prints while loading the bundled decoders (each one a
    warning line and the source line under it), and without GLib's complaints about a user with no home (above)."""
    out, skip = [], False
    for line in (err or "").splitlines():
        if skip:
            skip = False
            continue
        if "SyntaxWarning" in line or "DeprecationWarning" in line:
            skip = True
            continue
        if line.startswith("getpwuid_r(): failed") or line.startswith("Could not find home directory:"):
            continue
        if line.strip():
            out.append(line.rstrip())
    return "\n".join(out)


def hint(err):
    """What to do about a sigrok-cli failure, in the bench's words. None when there is nothing better to say."""
    e = (err or "").lower()
    if "fx2lafw" in e and ("failed to open resource" in e or "firmware upload failed" in e):
        return ("the analyzer's firmware isn't installed on this Pi (sigrok-firmware-fx2lafw): re-run the bootstrap, "
                "then unplug the analyzer and plug it back in")
    if "claim" in e or "busy" in e:
        return "something else has the analyzer: close PulseView (or another sigrok program) and try again"
    if "access" in e or "permission" in e:
        return "no access to the analyzer's USB device: unplug it and plug it back in (udev gives plugdev access)"
    if "no devices found" in e or "not found" in e:
        return "no analyzer found: is it plugged in? Unplug it, plug it back in, then SCAN"
    if "timeout" in e or "version info" in e:
        return "the analyzer stopped answering: unplug it, plug it back in, then SCAN"
    return None


def scan(timeout=30):
    """Look for the analyzer. fx2lafw loads its firmware into the analyzer's RAM on first contact (every plug-in: it
    is not kept), so the first scan after plugging in takes a couple of seconds. sigrok lists the device even when the
    firmware upload failed (the Pi, Task 0), so a scan is 'ready' only when stderr says nothing went wrong."""
    try:
        rc, out, err = run(["-d", DRIVER, "--scan"], timeout)
    except subprocess.TimeoutExpired:
        return {"state": "error", "text": "the scan took over %d s" % timeout, "hint": hint("timeout"), "at": time.time()}
    except OSError as e:
        return {"state": "error", "text": "sigrok-cli couldn't run: %s" % e, "hint": None, "at": time.time()}
    # only fx2lafw's own lines: a scan can also list libsigrok's demo device (the Pi, Task 0b)
    found = [l.strip() for l in out.splitlines() if l.startswith(DRIVER) and " - " in l]
    h = hint(err)
    if found and not h:
        return {"state": "ready", "text": found[0], "hint": None, "at": time.time()}
    text = (err.splitlines() or out.strip().splitlines() or ["no analyzer found"])[-1]
    return {"state": "error" if found else "none", "text": text, "hint": h or hint("no devices found"),
            "at": time.time()}


# TRIGGER (LOGIC v3, C3; docs/plans/2026-12-10-logic-v3.md). fx2lafw has no trigger of its own: libsigrok watches the
# samples for the edge (a software trigger) and keeps PRE % of the capture from before it (captureratio). The choices are
# the overnight picks, hers to change.
TRIGGER_PRE = (0, 10, 25, 50)
TRIGGER_WAIT_S = (5, 10, 30, 60)


def check_trigger(trig, channels=None):
    """A capture's trigger: {ch: D0..D7, edge: rise|fall, pre: %, wait_s} -> the same, checked, with the channel's signal
    name from CHANNELS ("" when it has none). None, {} or false: no trigger (the capture starts when asked)."""
    if trig in (None, False) or trig == {}:
        return None
    if not isinstance(trig, dict):
        raise ValueError("trigger: {ch, edge, pre, wait_s}")
    ch, edge = trig.get("ch"), trig.get("edge")
    if not isinstance(ch, str) or not CHANNEL_RE.match(ch):
        raise ValueError("trigger: ch is one of D0 to D7")
    if edge not in ("rise", "fall"):
        raise ValueError("trigger: edge is rise or fall")
    pre, wait = trig.get("pre", 0), trig.get("wait_s", 10)
    if isinstance(pre, bool) or not isinstance(pre, int) or pre not in TRIGGER_PRE:
        raise ValueError("trigger: pre is one of %s %%" % ", ".join(map(str, TRIGGER_PRE)))
    if isinstance(wait, bool) or not isinstance(wait, int) or wait not in TRIGGER_WAIT_S:
        raise ValueError("trigger: wait_s is one of %s s" % ", ".join(map(str, TRIGGER_WAIT_S)))
    sig = (channels or {}).get(ch) if isinstance(channels, dict) else None
    return {"ch": ch, "signal": sig if isinstance(sig, str) else "", "edge": edge, "pre": pre, "wait_s": wait}


def capture_args(rate, samples, out, trigger=None):
    """sigrok-cli's argv items for a capture (no shell). With a trigger: captureratio for the part kept from before the
    edge, and --triggers Dn=r|f."""
    cfg = "samplerate=%d" % int(rate)
    extra = []
    if trigger:
        cfg += ":captureratio=%d" % trigger["pre"]
        extra = ["--triggers", "%s=%s" % (trigger["ch"], "r" if trigger["edge"] == "rise" else "f")]
    return ["-d", DRIVER, "--config", cfg, "--samples", str(int(samples))] + extra + ["-o", out]


def check_capture(rate, ms):
    """(rate, ms, samples) of a capture request, refused past the length measured for its rate (MAX_MS)."""
    try:
        rate, ms = int(rate), int(ms)
    except (TypeError, ValueError):
        raise ValueError("rate and ms: whole numbers")
    if rate not in RATES:
        raise ValueError("rate: one of %s" % ", ".join("%g MHz" % (r / 1e6) for r in RATES))
    if ms not in DURATIONS_MS:
        raise ValueError("duration: one of %s ms" % ", ".join(map(str, DURATIONS_MS)))
    if ms > MAX_MS[rate]:
        raise ValueError("%g MHz holds %s at most: shorten it or lower the rate"
                         % (rate / 1e6, fmt_ms(MAX_MS[rate])))
    return rate, ms, rate * ms // 1000


def fmt_ms(ms):
    return "%g s" % (ms / 1000) if ms >= 1000 else "%d ms" % ms


def check_hunt(stop_on, max_min=None, max_n=None):
    """A HUNT's stops and caps, checked: -> (stop_on list, max_s, max_n). ValueError says what is wrong."""
    if stop_on is None:
        stop_on = list(logic.HUNT_STOPS[:3])
    if not isinstance(stop_on, list) or not stop_on or any(x not in logic.HUNT_STOPS for x in stop_on):
        raise ValueError("stop_on: a list of %s" % ", ".join(logic.HUNT_STOPS))
    out = []
    for v, cap, what in ((max_min, HUNT_MAX_S // 60, "max_min"), (max_n, HUNT_MAX_N, "max_n")):
        if v is None:
            out.append(cap)
        elif isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= cap:
            raise ValueError("%s: a whole number from 1 to %d" % (what, cap))
        else:
            out.append(v)
    return [x for x in logic.HUNT_STOPS if x in stop_on], out[0] * 60, out[1]


def judge(cap, m, preset=None, max_edges=None):
    """A capture's summary: the sidecar (or a HUNT's own meta), the measurements, the checks, the readings, which lines
    move, and what to check next (logic.annotate). gatbox-web's GET /api/logic/capture/<id> and HUNT both use it, so a
    HUNT judges a capture as the tab does. preset: the preset's own entry (its "next" words), {} for none."""
    names = m.get("channels") or {}
    parts = preset_parts(m)
    lines = logic.line_states(cap)
    at = logic.trigger_point(cap, m.get("trigger"))
    if preset is None:
        try:
            preset = load_presets().get(m.get("preset") or "") or {}
        except (OSError, ValueError):
            preset = {}
    return logic.annotate({
        "meta": m, "trigger_at": at, "trigger_s": None if at is None else at / cap.samplerate,
        "samplerate": cap.samplerate, "nsamples": cap.nsamples, "duration_s": cap.nsamples / cap.samplerate,
        "order": cap.order, "measure": logic.measure_all(cap),
        "checks": logic.run_checks(cap, m.get("checks"), names, m.get("preset") or None),
        "readings": logic.run_readings(cap, parts["readings"], names, bool(m.get("sweep"))),
        "pins": parts["pins"], "expect": parts["expect"],
        "lines": lines, "issues": logic.expectations(lines, names, parts["expect"]),
        "quiet": not any(v["state"] == "moving" for v in lines.values()),
        "truncated": cap.truncated, "max_edges": max_edges}, m.get("checks"), preset)


def glitches(sr_path, ch, under_s, samplerate=None, timeout=120):
    """logic.glitches over a capture file, streamed from sigrok-cli's VCD (sigrok's own D0 to D7 names). RuntimeError
    when sigrok-cli fails, ValueError when the file has no such line."""
    p = vcd(sr_path)
    ok = False
    try:
        res = logic.glitches(p.stdout, ch, under_s, samplerate)
        ok = True
    except ValueError as e:
        if "no line" in str(e):
            raise
        bad = str(e)
    finally:
        if p.poll() is None and not ok:
            p.kill()
        p.stdout.close()
        err = p.stderr.read()
        p.stderr.close()
        p.wait(timeout)
    if p.returncode != 0:
        raise RuntimeError("sigrok-cli couldn't read %s: %s" % (os.path.basename(sr_path), clean_err(err) or "exit %s" % p.returncode))
    if not ok:
        raise RuntimeError("sigrok-cli's VCD for %s didn't read: %s" % (os.path.basename(sr_path), bad))
    return res


def vcd(sr_path):
    """A running `sigrok-cli -i <file> -O vcd`: read .stdout line by line (logic.parse_vcd), then finish()."""
    return subprocess.Popen([SIGROK, "-i", sr_path, "-O", "vcd"], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, env=_env())


EXPORTS = {"vcd": "text/plain; charset=utf-8", "csv": "text/csv; charset=utf-8"}    # LOGIC v4a B1


def export(sr_path, meta, fmt, names=True, timeout=120):
    """A capture as VCD or CSV (logic.export_vcd / export_csv), text a line at a time, from a running sigrok-cli: never
    held in memory, whatever its size. Raises RuntimeError when sigrok-cli fails, at the start or part-way through."""
    if fmt not in EXPORTS:
        raise ValueError("export as vcd or csv")
    p = vcd(sr_path)
    ok, bad = False, None
    try:
        if fmt == "vcd":
            yield from logic.export_vcd(p.stdout, meta, names)
        else:
            yield from logic.export_csv(p.stdout, meta, names, samplerate=meta.get("samplerate"))
        ok = True
    except ValueError as e:
        bad = str(e)
    finally:
        if p.poll() is None and not ok:
            p.kill()                                  # the reader stopped (an error, or the download was cancelled)
        p.stdout.close()
        err = p.stderr.read()
        p.stderr.close()
        p.wait(timeout)
    if p.returncode != 0 and (ok or bad):         # sigrok's own words first: they say why its output stopped
        raise RuntimeError("sigrok-cli couldn't read %s: %s" % (os.path.basename(sr_path),
                                                                 clean_err(err) or "exit %s" % p.returncode))
    if bad:
        raise RuntimeError("sigrok-cli's VCD for %s didn't read: %s" % (os.path.basename(sr_path), bad))


def load(sr_path, samplerate=None, max_edges=None, timeout=120):
    """A capture file as a logic.Capture (through sigrok's VCD output, which lists only changes)."""
    p = vcd(sr_path)
    try:
        cap = logic.parse_vcd(p.stdout, samplerate=samplerate, max_edges=max_edges)
    except ValueError:
        cap = None
    finally:
        if p.poll() is None and cap is not None and cap.truncated:
            p.kill()                                  # the rest of the VCD isn't wanted
        p.stdout.close()
        err = p.stderr.read()
        p.stderr.close()
        p.wait(timeout)
    if cap is None or (p.returncode != 0 and not cap.truncated):
        raise RuntimeError("sigrok-cli couldn't read %s: %s" % (os.path.basename(sr_path),
                                                                 clean_err(err) or "exit %s" % p.returncode))
    return cap


def check_spec(spec):
    if not isinstance(spec, str) or len(spec) > 200 or not SPEC_RE.match(spec):
        raise ValueError("decoder spec looks like i2c:scl=D1:sda=D0")
    return spec


def annotations(out, rate, bits=False, limit=5000):
    """sigrok-cli -P ... --protocol-decoder-samplenum output as lines {a, b, t, text}, sorted by where they start.
    Per-bit lines are left out unless bits is True."""
    lines, truncated = [], False
    for l in out.splitlines():
        m = _ANNOT.match(l)
        if m:
            if not bits and _BIT.match(m.group(3)):
                continue
            a = int(m.group(1))
            lines.append({"a": a, "b": int(m.group(2)), "t": a / rate if rate else None, "text": m.group(3)})
        elif l.strip():
            lines.append({"a": None, "b": None, "t": None, "text": l})
        if len(lines) >= limit:
            truncated = True
            break
    lines.sort(key=lambda x: (x["a"] is None, x["a"] or 0, -(x["b"] or 0)))
    return {"lines": lines, "truncated": truncated}


def decode(sr_path, spec, rate, bits=False, timeout=60):
    rc, out, err = run(["-i", sr_path, "-P", check_spec(spec), "--protocol-decoder-samplenum"], timeout)
    if rc != 0:
        raise RuntimeError(err.strip() or "the decoder failed (exit %d)" % rc)
    return annotations(out, rate, bits)

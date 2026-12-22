# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The LOGIC tab (the logic analyzer). gatbox-web never opens the analyzer: its sandbox has no USB devices at all.

    dashboard → POST /api/logic/capture → gatbox-web checks it, writes <spool>/request.json
    gatbox-logic.path sees it → gatbox-logic.service (user gatbox-logic: plugdev, the archive and the spool) runs
        `gatbox-logic --job request.json`: claims it (→ running.json), captures, files <machine>/<id>.sr + .json,
        writes status.json
    gatbox-web watches the spool → SSE "logic" events → the tab's progress and result card

A scan (is the analyzer there, with its firmware running?) and an edit or a move (POST /api/logic/meta) go the same
way: the archive is the job's, and gatbox-web only reads it. Reading is done here, with sigrok-cli: `-i <file> -O vcd`
for the waveform and the measurements, `-P` for the protocol decoders. That works under gatbox-web's sandbox (the Pi,
Task 0b, 2026-12-07), so the captures need no second format beside the .sr.

One job at a time: a request is refused (409) while one is queued or running. A capture or a scan is also refused
while sysfs shows no analyzer, so the tab says "plug it in" at once instead of after a scan.
"""
import json
import math
import os
import threading
import time
import uuid

from gatboxlib import logic as L
from gatboxlib import logicio

from . import config, devices, roster
from .live import LIVE
from .meter import Bad, resolved

# Edges kept from one capture (all channels together). In the test container 500 k edges parse in about 0.5 s and take
# about 40 MB; the Pi is slower. A denser capture shows its first part and says so (truncated), and the .sr
# download holds all of it for PulseView.
MAX_EDGES = 500_000
SEND_STATE = "/var/lib/gatbox-disk-send"      # gatbox-disk-send's state: which captures the archive has (LOGIC v3, C4)
CACHE_N = 2                    # parsed captures kept: the one on screen and the one before it
LABEL_MAX = 80

_lock = threading.Lock()       # the spool: one request at a time
_parse = threading.Lock()      # one parse at a time: memory, on a 4 GB Pi
_cache = {}                    # id -> ((path, size, mtime_ns), Capture), oldest first
_version = []


def spool(name):
    return os.path.join(config.LOGIC_SPOOL, name)


def _read(name):
    try:
        with open(spool(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def sigrok_version():
    """sigrok-cli's own version line, asked once."""
    if not _version:
        try:
            rc, out, _ = logicio.run(["--version"], 10)
            _version.append(out.splitlines()[0].strip() if rc == 0 and out.strip() else None)
        except (OSError, ValueError):
            _version.append(None)
    return _version[0]


def status():
    """GET /api/logic/status: the analyzer (sysfs now, and the job's last scan), the job, and what a capture may ask."""
    queued, running = os.path.exists(spool("request.json")), os.path.exists(spool("running.json"))
    req = (_read("request.json") if queued else _read("running.json") if running else None) or {}
    request = {k: req.get(k) for k in ("op", "id", "preset", "rate", "ms", "label", "machine", "capture", "sweep")
               if k in req} or None
    scan = _read("scan.json")
    return {"driver": logicio.DRIVER, "sigrok": sigrok_version(), "usb": devices.analyzer(), "scan": scan,
            "device": scan.get("text") if isinstance(scan, dict) and scan.get("state") == "ready" else None,
            "busy": queued or running, "queued": queued, "running": running, "request": request,
            "status": _read("status.json"), "spool": os.path.isdir(config.LOGIC_SPOOL), "dir": config.LOGIC,
            "rates": logicio.RATES, "durations_ms": logicio.DURATIONS_MS, "max_samples": logicio.MAX_SAMPLES,
            "max_ms": {str(r): ms for r, ms in logicio.MAX_MS.items()},          # per rate: what the tab offers
            "trigger_pre": logicio.TRIGGER_PRE, "trigger_wait_s": logicio.TRIGGER_WAIT_S,
            "max_edges": MAX_EDGES, "clipcheck": _clipcheck(), "clipcheck_fresh_s": logicio.CLIPCHECK_FRESH_S,
            "labels": settings()["labels"]}


def _clipcheck():
    """The last CLIP CHECK, with its age by the Pi's clock (a phone's clock may differ)."""
    cc = _read("clipcheck.json")
    if not isinstance(cc, dict):
        return None
    try:
        cc["age_s"] = max(0, round(time.time() - float(cc["epoch"])))
    except (KeyError, TypeError, ValueError):
        cc["age_s"] = None
    return cc


# The tab's channel labels (the owner, 2026-12-09): 1 to 8 as on the analyzer's sticker, or 0 to 7 as sigrok counts.
# A display setting only (ids stay D0-D7 everywhere), kept here rather than in the browser (rule 10).
LABELS = ("1-8", "0-7")


def _settings_path():
    return os.path.join(config.CTRL, "logic-settings.json")


def settings():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    return {"labels": s.get("labels") if isinstance(s, dict) and s.get("labels") in LABELS else LABELS[0]}


def settings_request(body):
    """POST /api/logic/settings {labels: "1-8"|"0-7"}."""
    if not isinstance(body, dict) or body.get("labels") not in LABELS:
        raise Bad(400, "labels: \"1-8\" or \"0-7\"")
    s = dict(settings(), labels=body["labels"])
    path = _settings_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f)
    os.replace(tmp, path)
    return s


def presets():
    try:
        return logicio.load_presets()
    except (OSError, ValueError) as e:
        raise Bad(503, f"the LOGIC presets aren't installed: {e}")


def _machine(body):
    """The folder a request names: its FOR (a roster slug, or "unassigned"), else the dashboard's current machine."""
    m = body.get("machine") if "machine" in body else (resolved()["machine"] or "")
    if m in (None, "", "unassigned", logicio.UNASSIGNED):
        return ""
    if not isinstance(m, str) or m not in (roster.slugs() or set()):
        raise Bad(404, f"not in the roster: {m!r}")
    return m


def _queue(fields, analyzer=True):
    """request.json for gatbox-logic.service (the path unit fires on that name only)."""
    if not os.path.isdir(config.LOGIC_SPOOL):
        raise Bad(503, "the LOGIC job isn't installed (no spool)")
    with _lock:
        if os.path.exists(spool("request.json")) or os.path.exists(spool("running.json")):
            raise Bad(409, "a LOGIC job is already queued or running")
        if analyzer and not devices.analyzer()["present"]:
            raise Bad(409, "the logic analyzer isn't plugged in")
        req = dict(fields, id=uuid.uuid4().hex[:12], at=round(time.time(), 3))
        tmp = spool(f".request-{req['id']}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(req, f)
        os.replace(tmp, spool("request.json"))
    return req


def scan_request():
    """POST /api/logic/scan."""
    return _queue({"op": "scan"})


def capture_request(body):
    """POST /api/logic/capture {preset, rate, ms, label, machine, channels, sweep, trigger}. The capture's id comes back in the "logic"
    event when the job has filed it (status.result.id); the reply here is the queued request."""
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    try:
        rate, ms, _ = logicio.check_capture(body.get("rate"), body.get("ms"))
    except ValueError as e:
        raise Bad(400, str(e))
    preset = body.get("preset") or ""
    if preset and (not isinstance(preset, str) or preset not in presets()):
        raise Bad(400, f"no such preset: {preset!r}")
    label = body.get("label") or ""
    if not isinstance(label, str) or len(label.strip()) > LABEL_MAX:
        raise Bad(400, f"label: text, at most {LABEL_MAX} characters")
    channels = body.get("channels")
    if channels is not None and not isinstance(channels, dict):
        raise Bad(400, "channels: {D0: name, ...}")
    sweep = body.get("sweep", False)
    if not isinstance(sweep, bool):
        raise Bad(400, "sweep: true or false")
    fields = {"op": "capture", "rate": rate, "ms": ms, "preset": preset, "label": label.strip(),
              "machine": _machine(body), "sweep": sweep}
    if channels is not None:
        fields["channels"] = logicio.clean_channels(channels)
    try:                                         # TRIGGER (v3, C3): the signal's name from this capture's clip map
        trig = logicio.check_trigger(body.get("trigger"), fields.get("channels")
                                     if channels is not None else (presets().get(preset) or {}).get("channels"))
    except ValueError as e:
        raise Bad(400, str(e))
    if trig:
        fields["trigger"] = trig
    return _queue(fields)


def clipcheck_request(body):
    """POST /api/logic/clipcheck {preset, channels}: CLIP CHECK, a 100 ms look at the lines that isn't kept. Its result
    is <spool>/clipcheck.json, in /api/logic/status."""
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    preset = body.get("preset") or ""
    if preset and (not isinstance(preset, str) or preset not in presets()):
        raise Bad(400, f"no such preset: {preset!r}")
    channels = body.get("channels")
    if channels is not None and not isinstance(channels, dict):
        raise Bad(400, "channels: {D0: name, ...}")
    fields = {"op": "clipcheck", "preset": preset}
    if channels is not None:
        fields["channels"] = logicio.clean_channels(channels)
    return _queue(fields)


def _find(cid):
    try:
        logicio.check_id(cid)
        return logicio.find(cid, config.LOGIC)
    except ValueError as e:
        raise Bad(400, str(e))
    except FileNotFoundError:
        raise Bad(404, f"no capture {cid} in the archive")


def meta(cid):
    _find(cid)
    return logicio.read_meta(cid, config.LOGIC)


def meta_request(cid, body):
    """POST /api/logic/meta/<id> {label?, notes?, channels?, preset?, sweep?, reference?, machine?}: checked here against the capture as it
    is, then done by the job (the archive is its). The analyzer needn't be there."""
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    m = meta(cid)
    edits = {k: body[k] for k in ("label", "notes", "channels", "preset", "sweep", "reference") if k in body}
    try:
        logicio.edit(m, edits, presets() if "preset" in edits else {})
    except ValueError as e:
        raise Bad(400, str(e))
    fields = dict({"op": "meta", "capture": cid}, **edits)
    if "machine" in body:
        fields["machine"] = _machine(body)
    if len(fields) == 2:
        raise Bad(400, "nothing to change")
    return _queue(fields, analyzer=False)


def load(cid):
    """A capture parsed (cached: the last CACHE_N, keyed on the file's path, size and time)."""
    _, sr, _ = _find(cid)
    st = os.stat(sr)
    key = (sr, st.st_size, st.st_mtime_ns)
    hit = _cache.get(cid)
    if hit and hit[0] == key:
        return hit[1]
    with _parse:
        hit = _cache.get(cid)                    # parsed by another request while this one waited
        if hit and hit[0] == key:
            return hit[1]
        rate = logicio.read_meta(cid, config.LOGIC).get("samplerate")
        try:
            cap = logicio.load(sr, samplerate=rate, max_edges=MAX_EDGES)
        except RuntimeError as e:
            raise Bad(500, str(e))
        _cache.pop(cid, None)
        _cache[cid] = (key, cap)
        while len(_cache) > CACHE_N:
            _cache.pop(next(iter(_cache)))
    return cap


def summary(cid):
    """GET /api/logic/capture/<id>: the sidecar, the measurements, the checks and the readings (the laptop tool's
    shape, grown). pins and expect: {signal: ...}, the sidecar's or else its preset's."""
    m = meta(cid)
    cap = load(cid)
    names = m.get("channels") or {}
    parts = logicio.preset_parts(m)
    lines = L.line_states(cap)
    at = L.trigger_point(cap, m.get("trigger"))
    try:
        pr = logicio.load_presets().get(m.get("preset") or "") or {}
    except (OSError, ValueError):
        pr = {}
    return L.annotate({"meta": m, "trigger_at": at, "trigger_s": None if at is None else at / cap.samplerate, "samplerate": cap.samplerate, "nsamples": cap.nsamples,
            "duration_s": cap.nsamples / cap.samplerate, "order": cap.order, "measure": L.measure_all(cap),
            "checks": L.run_checks(cap, m.get("checks"), names, m.get("preset") or None),
            "readings": L.run_readings(cap, parts["readings"], names, bool(m.get("sweep"))),
            "pins": parts["pins"], "expect": parts["expect"],
            "lines": lines, "issues": L.expectations(lines, names, parts["expect"]),
            "quiet": not any(v["state"] == "moving" for v in lines.values()),
            "truncated": cap.truncated, "max_edges": MAX_EDGES}, m.get("checks"), pr)


def view(cid, q):
    """GET /api/logic/view/<id>?a=&b=&px=: what the waveform draws for samples a..b in px columns."""
    cap = load(cid)
    try:
        a = float((q.get("a") or ["0"])[0])
        b = float((q.get("b") or [str(cap.nsamples)])[0])
        px = int((q.get("px") or ["1000"])[0])
    except ValueError:
        raise Bad(400, "a, b: sample numbers; px: whole columns")
    if not (math.isfinite(a) and math.isfinite(b)):
        raise Bad(400, "a, b: sample numbers")
    return L.view(cap, a, b, max(10, min(px, 4000)))


def decode(cid, body):
    """POST /api/logic/decode/<id> {spec, bits}: sigrok's protocol decoder over the capture (reads only)."""
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    try:
        spec = logicio.check_spec(body.get("spec"))
    except ValueError as e:
        raise Bad(400, str(e))
    _, sr, _ = _find(cid)
    rate = logicio.read_meta(cid, config.LOGIC).get("samplerate") or load(cid).samplerate
    try:
        return logicio.decode(sr, spec, rate, bits=body.get("bits") is True)
    except RuntimeError as e:
        raise Bad(400, f"the decoder said: {e}")


def compare(cid, q):
    """GET /api/logic/compare/<id>[?ref=<id>]: this capture against a known-good one (docs/plans/2026-12-10-logic-v3.md, C1).
    The references offered: every capture marked KNOWN GOOD, the same preset first (the same machine's before others'),
    newest first. Without ?ref the first is used. -> {ref, refs, result}; ref None and refs [] when there is none. ?list=1
    names them without comparing (no capture is parsed): what the tab asks when a capture opens."""
    m = meta(cid)
    refs = L.reference_order(logicio.list_captures(config.LOGIC), cid, m.get("preset"), m.get("machine"))
    want = (q.get("ref") or [None])[0]
    if want:
        ref = next((r for r in refs if r["id"] == want), None)
        if ref is None:
            raise Bad(404, f"{want} isn't a known-good capture")
    else:
        ref = refs[0] if refs else None
    short = lambda r: {k: r.get(k) for k in ("id", "label", "machine", "preset", "created", "samplerate", "duration_ms")}  # noqa: E731
    if ref is None:
        return {"ref": None, "refs": [], "result": None}
    if (q.get("list") or [""])[0] == "1":
        return {"ref": short(ref), "refs": [short(r) for r in refs], "result": None}
    return {"ref": short(ref), "refs": [short(r) for r in refs], "result": L.compare(summary(cid), summary(ref["id"]))}


def archived():
    """{capture id: True} for the captures gatbox-disk-send has seen the archive store (its state.json), or None when the
    deck has no archive (the job has never run, or its archive.conf is empty)."""
    try:
        with open(os.path.join(os.environ.get("GATBOX_DISK_SEND_STATE", SEND_STATE), "state.json"), encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(st, dict) or st.get("result") == "off":
        return None
    caps = st.get("captures") if isinstance(st.get("captures"), dict) else {}
    return {cid: True for cid, c in caps.items() if isinstance(c, dict) and c.get("stored")}


def send_export(h, cid, fmt, q):
    """GET /logic/<id>.vcd and /logic/<id>.csv (v4a B1): the capture as text, streamed from sigrok-cli, with the signal
    names (?names=0: sigrok's D0 to D7). A read, so a phone may have it. The first part is read before the headers go out,
    so a capture sigrok can't open is an error page, not an empty file. gatbox-web and the desk tool both send it here."""
    sr = _find(cid)[1]
    meta = logicio.read_meta(cid, config.LOGIC)
    names = (q.get("names") or ["1"])[0] not in ("0", "no", "false")
    it = logicio.export(sr, meta, fmt, names)
    first = []
    try:
        for chunk in it:
            first.append(chunk)
            if len(first) >= 64:
                break
    except RuntimeError as e:
        raise Bad(500, str(e))
    h.send_response(200)
    h.send_header("Content-Type", logicio.EXPORTS[fmt])
    h.send_header("Content-Disposition", f'attachment; filename="{cid}.{fmt}"')
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Cache-Control", "no-cache")
    h.end_headers()
    buf = "".join(first)
    try:
        for chunk in it:
            buf += chunk
            if len(buf) >= 1 << 16:
                h.wfile.write(buf.encode())
                buf = ""
        h.wfile.write(buf.encode())
    except RuntimeError:
        pass                    # the headers went out already: the file ends where sigrok-cli stopped
    finally:
        it.close()


def sr_path(cid):
    """GET /logic/<id>.sr: the file itself (find() keeps it inside the archive)."""
    return _find(cid)[1]


def captures(q):
    """GET /api/logic/captures[?machine=slug]: newest first. "unassigned" lists the captures filed under no machine."""
    m = (q.get("machine") or [None])[0]
    try:
        rows = logicio.list_captures(config.LOGIC, None if m is None else "" if m == "unassigned" else m)
    except ValueError as e:
        raise Bad(400, str(e))
    arc = archived()
    for r in rows:
        r["archived"] = None if arc is None else bool(arc.get(r["id"]))
    return rows


def watch():
    """Relay the job: an SSE 'logic' event whenever the spool changes (a request, the claim, progress, a scan)."""
    def loop():
        last = None
        while True:
            try:
                sig = tuple(os.stat(spool(n)).st_mtime_ns if os.path.exists(spool(n)) else 0
                            for n in ("request.json", "running.json", "status.json", "scan.json"))
                if sig != last:
                    if last is not None:
                        LIVE.emit("logic", status())
                    last = sig
            except OSError:
                pass
            time.sleep(0.5)
    threading.Thread(target=loop, name="logic-watch", daemon=True).start()

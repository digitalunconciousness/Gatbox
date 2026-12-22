# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The DUMP flow (M7). gatbox-web never touches the T48: its sandbox can't even see the programmer.

    dashboard → POST /api/dump → gatbox-web validates, writes <spool>/request.json
    gatbox-dump.path sees it → gatbox-dump.service (user gatbox-dump: the T48 and the archive, nothing else) runs
        `gatbox-dump --job request.json`: claims it (→ running.json), reads, identifies, archives, writes status.json
    gatbox-web watches status.json → SSE "dump" events → the dashboard's progress and result card

Each job keeps a run folder in the archive (<roms>/_runs/<id>/run.json, written once by the job), and the bench's events
after it (POWER-ON, WARM RESET, a note) go through the same spool as op "note": the job appends them to events.jsonl.
gatbox-web only reads the runs. A burn needs a complete burn profile for its part (gatboxlib/burnprofiles.py, the 2026-12-16
rules): gatbox-web checks it before it queues, and the job checks it again before it touches the chip.

One dump at a time: a request is refused while one is queued or running. The spool (/var/spool/gatbox-dump) is
group gatbox-dump, setgid; gatbox-web joins that group for it. Part names are minipro's own, from the list the
bootstrap generates at install (minipro -q T48 -l); the tiles are families from data/eproms.json.
"""
import glob
import hashlib
import json
import os
import re
import threading
import time
import uuid

from gatboxlib import burnprofiles, profiles

from . import config, devices, hubs, orders, romsync, roster
from .live import LIVE
from .meter import Bad, resolved

LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")      # gatbox-dump's rule: the label becomes a file name
RUN_ID = re.compile(r"^\d{8}T\d{6}Z_(dump|blank|burn)(_\d{1,2})?$")   # gatbox-dump's run folder names
RUN_FIELDS = {"operator": 60, "board_rev": 40, "video_at": 40, "notes": 500}   # gatbox-dump's lengths
EVENTS, RESULTS = ("power-on", "warm-reset", "note"), ("works", "fails")
_parts = [None, []]                                            # (mtime, names)
_lock = threading.Lock()


def spool(name):
    return os.path.join(config.DUMP_SPOOL, name)


def all_parts():
    """minipro's T48 part names (the install-time list; '#' lines are its header)."""
    try:
        st = os.stat(config.MINIPRO_PARTS)
    except OSError:
        return []
    if _parts[0] != st.st_mtime:
        with open(config.MINIPRO_PARTS, encoding="utf-8", errors="replace") as f:
            names = [l.strip() for l in f if l.strip() and not l.startswith("#")]
        _parts[:] = [st.st_mtime, names]
    return _parts[1]


def is_dip(name):
    return "@" not in name or "@DIP" in name.upper()


def families():
    d = profiles._load(os.path.join(profiles.data_dir(), "eproms.json")) or {}
    return d.get("families", [])


def search(q=None, family=None, limit=300):
    """GET /api/dump/parts: the families, and the parts matching a family's terms or a free search. DIP first,
    minipro's order within each group, no duplicates (minipro lists some names twice)."""
    fams = families()
    terms = None
    if family:
        f = next((x for x in fams if x["id"] == family), None)
        if not f:
            raise Bad(404, f"no such family: {family!r}")
        terms = [t.lower() for t in f["search"]]
    elif q:
        q = q.strip()
        if len(q) < 2 or len(q) > 40:
            raise Bad(400, "search: 2 to 40 characters")
        terms = [q.lower()]
    out = []
    if terms:
        seen = set()
        for n in all_parts():
            if n not in seen and any(t in n.lower() for t in terms):
                seen.add(n)
                out.append(n)
        out = [n for n in out if is_dip(n)] + [n for n in out if not is_dip(n)]
    return {"families": fams, "parts": out[:limit], "more": max(0, len(out) - limit),
            "installed": bool(all_parts())}


def _read(name):
    try:
        with open(spool(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def status():
    """GET /api/dump: the T48, whether a dump is queued/running, and the latest progress or result."""
    queued, running = os.path.exists(spool("request.json")), os.path.exists(spool("running.json"))
    st = _read("status.json")
    t48 = devices.snapshot()["t48"]
    req = (_read("request.json") if queued else _read("running.json") if running else None) or {}
    # what's queued or running (a dump, a blank check, a burn), so the progress card is titled by it at once
    request = {k: req.get(k) for k in ("op", "part", "label", "image", "run") if k in req} or None
    if request is not None:
        request.setdefault("op", "dump")
    return {"t48": t48, "busy": queued or running, "queued": queued, "running": running, "status": st,
            "request": request, "note": _read("note.json"), "spool": os.path.isdir(config.DUMP_SPOOL)}


def _run(body):
    """The bench's words for the job's run folder (OPERATOR, BOARD REV, VIDEO, NOTES): {} when none. The same rules as
    gatbox-dump's (text only, spaces folded, each cut to its length), so what the screen sent is what the run keeps."""
    src = body.get("run") if isinstance(body, dict) else None
    if src is None:
        return {}
    if not isinstance(src, dict):
        raise Bad(400, "run: an object of operator, board_rev, video_at, notes")
    out = {}
    for k, v in src.items():
        if k not in RUN_FIELDS:
            raise Bad(400, f"run: no field {k!r} (operator, board_rev, video_at, notes)")
        if v is None:
            continue
        if not isinstance(v, str):
            raise Bad(400, f"run.{k}: text")
        if " ".join(v.split()):
            out[k] = " ".join(v.split())[:RUN_FIELDS[k]]
    return out


def request(body):
    """POST /api/dump {part, label, machine?, ignore_id?, keep_blank?, yes?}."""
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    part, label = body.get("part"), body.get("label")
    if not isinstance(part, str) or part not in all_parts():
        raise Bad(400, f"not a T48 part name in minipro: {part!r}")
    if not isinstance(label, str) or not LABEL.match(label.strip()):
        raise Bad(400, "label: 1-40 of letters, digits, '.', '_', '-' (it becomes the file name)")
    machine = body.get("machine") or resolved()["machine"] or "unassigned"
    if machine != "unassigned" and machine not in (roster.slugs() or set()):
        raise Bad(404, f"not in the roster: {machine!r}")
    run = _run(body)
    return _queue(dict({"part": part, "label": label.strip(), "machine": machine,
                        "ignore_id": body.get("ignore_id") is True, "keep_blank": body.get("keep_blank") is True,
                        "yes": body.get("yes") is True}, **_order(body, machine), **({"run": run} if run else {})))


def _order(body, machine):
    """{"order": id} when the request names an order, else {}. The order is the hub's own id for one of this machine's
    open orders as of the last sync (the 7" offers only those): the hubs never guess a link, so a made-up or stale one is
    refused here, and the dump or burn is listed on that order at the hub (contract v1, `order`)."""
    order = body.get("order")
    if order is None:
        return {}
    if isinstance(order, bool) or not isinstance(order, int):
        raise Bad(400, "order: the hub's number for the order")
    if machine == "unassigned" or order not in {o.get("id") for o in orders.hub_open(machine)}:
        raise Bad(400, f"order {order} isn't open for {machine} as of the last sync with its hub")
    return {"order": order}


def _queue(fields, check=None, t48=True):
    """request.json for gatbox-dump.service (the path unit fires on that name only): one job at a time, the T48 there
    (t48=False: a note, which never opens it). check(): a last look at the state, under the lock, just before the request
    is written."""
    if not os.path.isdir(config.DUMP_SPOOL):
        raise Bad(503, "the dump service isn't installed (no spool)")
    with _lock:
        if os.path.exists(spool("request.json")) or os.path.exists(spool("running.json")):
            raise Bad(409, "a dump is already queued or running")
        if t48 and not devices.snapshot()["t48"]["present"]:
            raise Bad(409, "the T48 isn't plugged in")
        if check:
            check()
        req = dict(fields, id=uuid.uuid4().hex[:12], at=round(time.time(), 3))
        tmp = spool(f".request-{req['id']}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(req, f)
        os.replace(tmp, spool("request.json"))
    return req


# --- BURN (2026-09-29, the owner's decision): an image from the archive into a blank chip. gatbox-web only queues the
# BLANK CHECK and the armed burn; gatbox-dump.service does both (see tools/gatbox-dump, class Burn). The burn is
# accepted from the Pi's own screen only (the hold stands in for the physical ARM button to come), and only after a
# blank check of the same image and part that passed in the last 5 minutes.
ARM_S, BLANK_FRESH_S = 30, 300
_sha = {}                                                        # (path, size, mtime) -> sha1, for images with no sidecar


def images():
    """GET /api/burn/images: every .bin in the archive's machine folders and in _images/, by real path inside it."""
    root = os.path.realpath(config.ROMS)
    out = []
    for p in sorted(glob.glob(os.path.join(config.ROMS, "*", "*.bin"))):
        real = os.path.realpath(p)
        if not real.startswith(root + os.sep) or not os.path.isfile(real):
            continue                                             # a link out of the archive is never offered
        folder, name = os.path.basename(os.path.dirname(p)), os.path.basename(p)
        side = {}
        try:
            with open(p[:-4] + ".json", encoding="utf-8") as f:
                side = json.load(f)
        except (OSError, ValueError):
            pass
        st = os.stat(real)
        sha1 = side.get("sha1")
        if not sha1:
            k = (real, st.st_size, st.st_mtime_ns)
            if k not in _sha:
                h = hashlib.sha1()
                with open(real, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 20), b""):
                        h.update(chunk)
                _sha[k] = h.hexdigest()
            sha1 = _sha[k]
        ri = side.get("romident") or {}
        out.append({"image": f"{folder}/{name}", "folder": folder, "name": name, "label": side.get("label"),
                    "size": st.st_size, "sha1": sha1, "match": ri.get("match"),
                    "matches": [f"{m.get('set')}/{m.get('rom')}" for m in ri.get("matches", [])]})
    return out


def _image(rel):
    """An image from the list above (by its archive-relative name), as the absolute path the job gets."""
    if not isinstance(rel, str) or rel not in {x["image"] for x in images()}:
        raise Bad(400, f"not an image in the archive: {rel!r}")
    return os.path.join(config.ROMS, rel)


def profiles_path():
    return os.environ.get("GATBOX_BURN_PROFILES") or os.path.join(profiles.data_dir(), burnprofiles.FILE)


def burn_profiles():
    """GET /api/burn/profiles: every burn profile and what it still lacks (the DUMP tab's PROFILE line). A file that
    can't be read is said, not raised: then every burn is refused, and the screen says why."""
    try:
        return {"profiles": burnprofiles.listing(burnprofiles.load(profiles_path())), "error": None}
    except burnprofiles.ProfileError as e:
        return {"profiles": [], "error": e.what, "hint": e.hint}


def _profile(part, wanted):
    """The burn profile for PART (the one asked for, else the only one naming it), complete, or the reason it isn't.
    gatbox-dump checks it again before it touches the chip, with the part's width from minipro."""
    if wanted is not None and not isinstance(wanted, str):
        raise Bad(400, "profile: a burn profile's id")
    try:
        pid, p = burnprofiles.pick(burnprofiles.load(profiles_path()), part, wanted)
        missing = burnprofiles.gaps(part, p)
    except burnprofiles.ProfileError as e:
        raise Bad(409, f"{e.what} ({e.hint})" if e.hint else e.what)
    if missing:
        raise Bad(409, f"burn profile {pid} isn't complete: it needs {'; '.join(missing)}")
    return pid


def _burn_fields(body):
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    image, part = _image(body.get("image")), body.get("part")
    if not isinstance(part, str) or part not in all_parts():
        raise Bad(400, f"not a T48 part name in minipro: {part!r}")
    machine = body.get("machine") or resolved()["machine"] or "unassigned"
    if machine != "unassigned" and machine not in (roster.slugs() or set()):
        raise Bad(404, f"not in the roster: {machine!r}")
    run = _run(body)
    return dict({"image": image, "part": part, "machine": machine, "yes": body.get("yes") is True,
                 "profile": _profile(part, body.get("profile"))}, **_order(body, machine), **({"run": run} if run else {}))


def blank_request(body):
    """POST /api/burn/blank {image, part, machine?, yes?}: the BLANK CHECK (size, pin check, minipro -b)."""
    return _queue(dict(_burn_fields(body), op="blank"))


def burn_request(body, local):
    """POST /api/burn {image, part, machine?, yes?}: the burn, armed by a hold on the Pi's own screen."""
    if not local:
        raise Bad(403, "a burn is armed at the Pi: hold BURN on its own screen")
    f = _burn_fields(body)

    def blank_first():
        last = _read("status.json") or {}
        if not (last.get("op") == "blank" and last.get("state") == "done" and last.get("blank_ok") is True
                and last.get("image") == f["image"] and last.get("part") == f["part"]
                and (last.get("finished_at") or 0) >= time.time() - BLANK_FRESH_S):
            raise Bad(409, "BLANK CHECK this image and part first (a passing one in the last 5 minutes)")
    now = round(time.time(), 3)
    return _queue(dict(f, op="burn", armed={"by": "screen", "at": now, "until": now + ARM_S}), check=blank_first)


def _run_dir(rid):
    if not isinstance(rid, str) or not RUN_ID.match(rid):
        raise Bad(400, f"not a run name: {rid!r}")
    folder = os.path.join(config.ROMS, "_runs", rid)
    if not os.path.isfile(os.path.join(folder, "run.json")):
        raise Bad(404, f"no run {rid}")
    return folder


def run(rid):
    """GET /api/dump/run/<id>: a job's run.json and the bench's events after it, oldest first."""
    folder = _run_dir(rid)
    try:
        with open(os.path.join(folder, "run.json"), encoding="utf-8") as f:
            out = json.load(f)
    except (OSError, ValueError) as e:
        raise Bad(500, f"run {rid} can't be read: {e}")
    events = []
    try:
        with open(os.path.join(folder, "events.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue                                     # a torn last line (a power cut) is skipped
    except OSError:
        pass
    return {"id": rid, "run": out, "events": events}


def note_request(body):
    """POST /api/dump/note {run, event, result?, operator?, video_at?, notes?}: POWER-ON or WARM RESET (works or fails) or a
    NOTE, appended to the run's events.jsonl by the job (gatbox-web only reads the archive). The T48 isn't needed."""
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    rid = body.get("run")
    _run_dir(rid)
    event, result = body.get("event"), body.get("result")
    if event not in EVENTS:
        raise Bad(400, f"event: one of {', '.join(EVENTS)}")
    if result is not None and result not in RESULTS:
        raise Bad(400, f"result: one of {', '.join(RESULTS)}")
    fields = _run({"run": {k: body.get(k) for k in RUN_FIELDS if k in body}})
    if event == "note" and not fields.get("notes"):
        raise Bad(400, "a note needs its words")
    return _queue({"op": "note", "run": rid, "event": event, "fields": fields, **({"result": result} if result else {})},
                  t48=False)


def dumps(slug):
    """GET /api/dumps?machine=: the archive's sidecars for a machine, newest first."""
    if slug != "unassigned" and slug not in (roster.slugs() or set()):
        raise Bad(404, f"not in the roster: {slug!r}")
    out, states = [], hubs.rom_states()
    for side in glob.glob(os.path.join(config.ROMS, slug, "*.json")):
        try:
            with open(side, encoding="utf-8") as f:
                j = json.load(f)
        except (OSError, ValueError):
            continue
        ri = j.get("romident") or {}
        name = os.path.basename(side)[:-5] + ".bin"
        out.append({"key": f"dump:{slug}/{name}", "file": name, "label": j.get("label"), "part": j.get("part"),
                    "size": j.get("size"), "sha1": j.get("sha1"), "sha256": j.get("sha256"), "crc32": j.get("crc32"),
                    "date": j.get("date"), "byte_order_seen": j.get("byte_order_seen"), "run": j.get("run"),
                    "epoch": j.get("epoch"), "match": ri.get("match"), "matches": ri.get("matches", []),
                    "blank": j.get("blank"), "id_check": j.get("id_check"),
                    "sent": states.get(f"dump:{slug}/{name}")})
    return sorted(out, key=lambda x: x.get("epoch") or 0, reverse=True)


def burns(slug, limit=20):
    """GET /api/dumps?machine= (its "burns"): this machine's burns, newest first, each with where it stands with the hubs
    (the same words as a dump's: sent, waiting, held, refused). Read from burns.jsonl, which only gatbox-dump writes."""
    states, out = hubs.rom_states(), []
    for b in romsync.burns():
        if b.get("machine") == slug:
            out.append({"key": b["key"], "epoch": b["epoch"], "state": b.get("state"), "part": b.get("part"),
                        "image": os.path.basename(b["image"]) if b.get("image") else None, "size": b.get("size"),
                        "vpp": b.get("vpp"), "blank_ok": b.get("blank_ok"), "error": b.get("error"),
                        "sha256": b.get("sha256"), "readback_sha256": b.get("readback_sha256"),
                        "profile": b.get("profile"), "run": b.get("run"), "sent": states.get(b["key"])})
    return sorted(out, key=lambda x: x["epoch"], reverse=True)[:limit]


def watch():
    """Relay the job's progress: an SSE 'dump' event whenever the spool changes."""
    def loop():
        last = None
        while True:
            try:
                sig = tuple(os.stat(spool(n)).st_mtime_ns if os.path.exists(spool(n)) else 0
                            for n in ("request.json", "running.json", "status.json", "note.json"))
                if sig != last:
                    if last is not None:
                        LIVE.emit("dump", status())
                    last = sig
            except OSError:
                pass
            time.sleep(0.5)
    threading.Thread(target=loop, name="dump-watch", daemon=True).start()

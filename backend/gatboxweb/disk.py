# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The DISK flow (docs/plans/2026-11-02-disk-imaging.md). gatbox-web never opens a block device and never serves image
bytes: it lists disks from sysfs (gatboxlib.disks), reads the store's sidecars, and queues jobs.

    the 7" → POST /api/disk/… → gatbox-web validates → <spool>/request.json
    gatbox-disk.path sees it → gatbox-disk.service (user gatbox-disk: whole USB disks and the store, nothing else) runs
        `gatbox-disk --job request.json`: claims it (→ running.json), reads, checks or writes, writes status.json
    gatbox-web watches status.json → SSE "disk" events → the DISK tab's progress and result cards

One disk job at a time; a T48 job doesn't block it. A WRITE is accepted from the Pi's own screen only (the hold there
is the arm, as for a burn), after a passing TARGET CHECK of the same image and drive in the last 5 minutes, and is
armed for 30 seconds. The job checks all of that again before it writes. The spool is group gatbox-disk-queue, which
gatbox-web joins; the devices' group is the job's alone (§9.3). The swap checklist is kept here, in gatbox-web's
state, one record per write (keyed by its job id) or per checklist started on its own: the store is the job's to write.
"""
import fcntl
import json
import os
import re
import shutil
import threading
import time
import uuid

from gatboxlib import disks as dl
from gatboxlib import records as R
from gatboxlib import refs as RF
from gatboxlib import sweep as SW

from . import config, hubs, roster
from .live import LIVE
from .meter import Bad, resolved

ARM_S, CHECK_FRESH_S = 30, 300
LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")      # gatbox-disk's rule: the label becomes a file name
MEDIA = ("hdd", "cf", "sd", "ssd")
FORMATS = ("fat32", "exfat", "ext4")                            # gatbox-disk's FORMATS
FLABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,10}$")       # its label rule; it puts the label in capitals
# The swap checklist (note §4.4). It blocks nothing; each tick keeps its time.
CHECKLIST = [("before", "version", "power-up screen: version noted (phone photo)"),
             ("before", "settings", "settings and audits photographed"),
             ("before", "five_volts", "5 V at the board under load, 5.0–5.2 V (the last reading here, or SAVE READING)"),
             ("before", "jumper", "jumper, pin-1 stripe and power plug photographed"),
             ("after", "version_match", "version matches"),
             ("after", "settings_match", "settings and audits match"),
             ("after", "games", "3+ full games played (guns if fitted)"),
             ("after", "cold_boots", "5 cold boots, about 30 s apart"),
             ("after", "attract", "30–60 min of attract mode"),
             ("after", "original", "the original labelled and left with the machine's owner")]
_lock = threading.Lock()


def spool(name):
    return os.path.join(config.DISK_SPOOL, name)


def _read(name):
    try:
        with open(spool(name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def store():
    """The image store: mounted with its marker, and its space (statvfs only, nothing read)."""
    s = {"path": dl.DISKS, "mounted": dl.store_mounted(), "free": None, "total": None}
    if s["mounted"]:
        try:
            u = shutil.disk_usage(dl.DISKS)
            s.update(free=u.free, total=u.total)
        except OSError:
            pass
    return s


def status():
    """GET /api/disk: the disks, the store, whether a job is queued or running, and the latest progress or result."""
    queued, running = os.path.exists(spool("request.json")), os.path.exists(spool("running.json"))
    req = (_read("request.json") if queued else _read("running.json") if running else None) or {}
    request = {k: req.get(k) for k in ("op", "device", "label", "image", "machine") if k in req} or None
    st = _read("status.json")
    if isinstance(st, dict) and st.get("state") == "running" and not (queued or running):
        # A status that says "running" with no claim behind it is a job that died without finishing: a power cut or a reboot (the claim
        # is removed at boot, tmpfiles) leaves the last tick behind. Shown as running it would be a progress card for ever.
        st = dict(st, state="stopped", stale=True,
                  error=st.get("error") or "the job stopped without finishing (the Pi was restarted, or power was cut)",
                  hint=st.get("hint") or "a write stopped partway leaves the drive partly written: don't put it in a machine; write it again")
    return {"disks": dl.disks(), "store": store(), "busy": queued or running, "queued": queued, "running": running,
            "status": st, "request": request, "spool": os.path.isdir(config.DISK_SPOOL)}


SEND_STATE = "/var/lib/gatbox-disk-send"


def send_state():
    """gatbox-disk-send's state.json (the drain to the archive, over the home network): {} before it ever ran."""
    try:
        with open(os.path.join(os.environ.get("GATBOX_DISK_SEND_STATE", SEND_STATE), "state.json"), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def send_summary(st=None):
    """What the DISK tab says about the drain: the last run's result and why, when, and how many images are on the archive."""
    st = send_state() if st is None else st
    if not st:
        return None
    cur = st.get("current") or {}
    return {"result": st.get("result"), "why": st.get("why"), "at": st.get("at"), "sent": len(st.get("sent") or {}),
            "current": {"image": cur.get("image"), "have": cur.get("have"), "parts": cur.get("parts"),
                        "checking": bool(cur.get("checking"))} if cur else None}


# --- the image integrity sweep (gatbox-disk-sweep: docs/plans/2026-12-08-sweep-and-fixtures.md) -----------------------------
# gatbox-web only reads its state and leaves SWEEP NOW's request in its spool; the sweep is the one writer of its results.

def _sweep_dir():
    return os.environ.get("GATBOX_DISK_SWEEP_STATE", SW.STATE_DIR)


def _sweep_spool():
    return os.environ.get("GATBOX_DISK_SWEEP_SPOOL", SW.SPOOL)


def sweep_state():
    """gatbox-disk-sweep's state.json: {} before it ever ran."""
    try:
        with open(os.path.join(_sweep_dir(), "state.json"), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _sweep_running():
    """A sweep holds an exclusive lock on its .lock for the whole run: if a shared one can't be had now, one is running. A lock,
    not the state's "running", because a power cut leaves that word behind, and chdman verify can go hours without a save."""
    try:
        fd = os.open(os.path.join(_sweep_dir(), ".lock"), os.O_RDONLY)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except OSError:
        return True
    finally:
        os.close(fd)


def sweep_summary(st=None):
    """GET /api/disk/sweep: the last run, the counts, each problem in words, what it is on now, and whether SWEEP NOW is waiting."""
    st = sweep_state() if st is None else st
    s = SW.summary(st, time.time())
    s["running"] = _sweep_running()
    run = s.get("run") or {}
    if run.get("result") == "running" and not s["running"]:
        s["run"] = dict(run, result="stopped", why="the sweep stopped without finishing (the Pi was restarted, or power was cut): "
                                                     "the next run carries on")
        s["current"] = None
    s.update(asked=os.path.exists(os.path.join(_sweep_spool(), SW.NOW_FILE)), installed=os.path.isdir(_sweep_spool()),
             all_since=st.get("all_since"), ran=bool(st))
    return s


def image_check(rel, sha256, st):
    """One image's last sweep result, if it was checked against the SHA-256 its sidecar has now: {state, at, level, words}."""
    r = ((st or {}).get("images") or {}).get(rel)
    if not r or (r.get("sha256") and sha256 and r["sha256"] != sha256):
        return None
    return {"state": r.get("state"), "at": r.get("at"), "level": SW.level(r), "words": SW.words(r)}


def sweep_now():
    """POST /api/disk/sweep (SWEEP NOW, the Pi's own screen: the write gate): now.json in the sweep's spool. gatbox-disk-sweep.path
    starts the sweep; pressed while one runs, the next one starts when it ends. Every image and CHD, due or not."""
    sp = _sweep_spool()
    if not os.path.isdir(sp):
        raise Bad(503, "the sweep isn't installed (no spool)")
    _store()
    now = os.path.join(sp, SW.NOW_FILE)
    if not os.path.exists(now):
        tmp = os.path.join(sp, f".now-{uuid.uuid4().hex[:12]}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"at": round(time.time(), 3)}, f)
        os.replace(tmp, now)
    return sweep_summary()


def images():
    """GET /api/disk/images: the store's images from their sidecars, newest first. Never their bytes. The archive state is
    gatbox-disk-send's where it has one (the sidecar is the disk job's and stays "pending"); "check" is the sweep's last result, and
    "archive_check" the archive's sweep's last check of its copy (gatbox-disk-send keeps it)."""
    if not dl.store_mounted():
        return []
    out, st, sw = dl.images(), send_state(), sweep_state()
    sent, cur = st.get("sent") or {}, st.get("current") or {}
    checked, held = st.get("checked") or {}, st.get("held") or {}
    for i in out:
        i["check"] = image_check(i["image"], i.get("sha256"), sw)
        if i.get("sha256") and isinstance(checked.get(i["sha256"]), dict):
            i["archive_check"] = checked[i["sha256"]]           # the archive's sweep's last check of its copy: {at, state}
        if i.get("sha256") and isinstance(held.get(i["sha256"]), dict):
            i["archive"] = "held"                                # its copy there is damaged and this one isn't known good
            i["archive_why"] = held[i["sha256"]].get("why")
        elif i.get("sha256") and i["sha256"] in sent:
            i["archive"] = "uploaded"
        elif i.get("sha256") and i["sha256"] == cur.get("sha256"):
            i["archive"] = "sending"
            i["sending"] = {"have": cur.get("have"), "parts": cur.get("parts"), "checking": bool(cur.get("checking"))}
    return out


def _machine(body):
    machine = body.get("machine") or resolved()["machine"] or "unassigned"
    if machine != "unassigned" and machine not in (roster.slugs() or set()):
        raise Bad(404, f"not in the roster: {machine!r}")
    return machine


def _realm(machine):
    """The machine's world: the hub whose roster has it (Phase 8). None for a machine no hub has, or two do."""
    hub, _ = hubs.owner(machine)
    return hub.get("name") if hub else None


def _disk(name, identity):
    """The disk the 7" picked, if it may be a source or target and is still the drive it showed."""
    d = next((x for x in dl.disks() if x["name"] == name), None) if isinstance(name, str) else None
    if d is None:
        raise Bad(404, f"no USB disk called {name!r}")
    if d["role"] != "ok":
        what, _ = dl.REFUSED[d["role"]]
        raise Bad(409, what.format(n=name, m=", ".join(d["mounted"])))
    if not isinstance(identity, dict) or not dl.same_drive(d["identity"], identity):
        raise Bad(409, f"{name} isn't the drive that was picked: pick it again")
    return d


def _store():
    if not dl.store_mounted():
        raise Bad(409, "IMAGE STORE NOT CONNECTED")


def _image(rel):
    """An image from the store's list (by its store-relative name), as the absolute path the job gets."""
    found = next((i for i in images() if i["image"] == rel), None) if isinstance(rel, str) else None
    if found is None:
        raise Bad(400, f"not an image in the store: {rel!r}")
    return os.path.join(os.path.realpath(dl.DISKS), rel), found


def _queue(fields, check=None):
    """request.json for gatbox-disk.service (the path unit fires on that name only): one disk job at a time.
    check(): a last look at the state, under the lock, just before the request is written. What it returns goes into
    the request, so the job never sees a half-written one."""
    if not os.path.isdir(config.DISK_SPOOL):
        raise Bad(503, "the disk service isn't installed (no spool)")
    with _lock:
        if os.path.exists(spool("request.json")) or os.path.exists(spool("running.json")):
            raise Bad(409, "a disk job is already queued or running")
        if check:
            fields = dict(fields, **(check() or {}))
        req = dict(fields, id=uuid.uuid4().hex[:12], at=round(time.time(), 3))
        tmp = spool(f".request-{req['id']}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(req, f)
        os.replace(tmp, spool("request.json"))
    return req


def _obj(body):
    if not isinstance(body, dict):
        raise Bad(400, "expected a JSON object")
    return body


def read_request(body):
    """POST /api/disk/read {device, identity, machine?, label, media, note?}."""
    body = _obj(body)
    label, media = body.get("label"), body.get("media")
    if not isinstance(label, str) or not LABEL.match(label.strip()):
        raise Bad(400, "label: 1-40 of letters, digits, '.', '_', '-' (it becomes the file name)")
    if media not in MEDIA:
        raise Bad(400, f"media: one of {', '.join(MEDIA)} (a USB bridge can't tell a disk from flash)")
    machine = _machine(body)
    _store()
    d = _disk(body.get("device"), body.get("identity"))
    note = body.get("note") if isinstance(body.get("note"), str) else ""
    return _queue({"op": "read", "device": d["name"], "identity": d["identity"], "machine": machine,
                   "label": label.strip(), "media": media, "realm": _realm(machine), "note": note[:500]})


def retry_request(body):
    """POST /api/disk/retry {machine, label}: ddrescue -r3 on that read's map (the read stopped on bad areas)."""
    body = _obj(body)
    label = body.get("label")
    if not isinstance(label, str) or not LABEL.match(label):
        raise Bad(400, "label: the label of the read that stopped")
    machine = _machine(body)
    _store()
    if not os.path.isfile(os.path.join(os.path.realpath(dl.DISKS), machine, label + ".read.json")):
        raise Bad(404, f"no read of {label} in progress for {machine}")
    return _queue({"op": "retry", "machine": machine, "label": label})


def check_request(body):
    """POST /api/disk/check {image, device, identity, restore?}: the TARGET CHECK. restore is the owner's deliberate way to put an
    image back on the drive it came from (2026-11-16); the job decides whether the drive and the image qualify."""
    body = _obj(body)
    _store()
    path, img = _image(body.get("image"))
    d = _disk(body.get("device"), body.get("identity"))
    return _queue({"op": "check", "image": path, "device": d["name"], "identity": d["identity"],
                   "machine": img.get("machine"), "realm": img.get("realm"), "restore": body.get("restore") is True})


def write_request(body, local):
    """POST /api/disk/write {image, device, ack?, verify_only?}: armed by a hold on the Pi's own screen."""
    if not local:
        raise Bad(403, "a disk write is armed at the Pi: hold WRITE on its own screen")
    body = _obj(body)
    _store()
    path, img = _image(body.get("image"))
    ack, verify_only = body.get("ack") is True, body.get("verify_only") is True
    device = body.get("device")

    def check_first():
        last = _read("status.json") or {}
        if not (last.get("op") == "check" and last.get("state") == "done" and last.get("target_ok") is True
                and last.get("image") == path and last.get("device") == device
                and (last.get("at") or 0) >= time.time() - CHECK_FRESH_S):
            raise Bad(409, "CHECK this image and drive first (a passing check in the last 5 minutes)")
        if last.get("needs_ack") and not ack and not verify_only:
            raise Bad(409, "the target isn't blank: acknowledge that it gets overwritten")
        if verify_only and not last.get("already_written"):
            raise Bad(409, "the target doesn't hold this image: write it instead")
        d = next((x for x in dl.disks() if x["name"] == device), None)
        if d is None or d["role"] != "ok" or not dl.same_drive(d["identity"], last.get("identity") or {}):
            raise Bad(409, f"{device} isn't the drive that was checked: check it again")
        return {"check": last}                      # the job re-validates it before it writes
    now = round(time.time(), 3)
    req = _queue({"op": "write", "image": path, "device": device, "ack": ack, "verify_only": verify_only,
                  "machine": img.get("machine"), "realm": img.get("realm"),
                  "armed": {"by": "screen", "at": now, "until": now + ARM_S}}, check=check_first)
    ident = req["check"].get("identity") or {}
    _record(req["id"], image=img["image"], device=device, machine=img.get("machine"),
            target=f"{ident.get('vendor', '')} {ident.get('model', '')}".strip() or None)
    return req


def format_check_request(body):
    """POST /api/disk/format-check {device, identity, fs, label?}: the FORMAT CHECK (what is on the drive, and whether the store has
    an image of it). It reads; nothing is written."""
    body = _obj(body)
    fs, label = body.get("fs"), body.get("label") or ""
    if fs not in FORMATS:
        raise Bad(400, f"fs: one of {', '.join(FORMATS)}")
    if not isinstance(label, str) or (label.strip() and not FLABEL.match(label.strip())):
        raise Bad(400, "label: up to 11 of A-Z, 0-9, '_' and '-', or empty")
    _store()
    d = _disk(body.get("device"), body.get("identity"))
    return _queue({"op": "format_check", "device": d["name"], "identity": d["identity"], "fs": fs, "label": label.strip().upper()})


def format_request(body, local):
    """POST /api/disk/format {device, ack?}: a quick format, armed by a hold on the Pi's own screen (hard rule 6: a disk write).
    What is made is what the passing FORMAT CHECK of the last 5 minutes said: the filesystem and the label come from it, not from here."""
    if not local:
        raise Bad(403, "a format is armed at the Pi: hold FORMAT on its own screen")
    body = _obj(body)
    _store()
    device, ack = body.get("device"), body.get("ack") is True

    def check_first():
        last = _read("status.json") or {}
        if not (last.get("op") == "format_check" and last.get("state") == "done" and last.get("target_ok") is True
                and last.get("device") == device and (last.get("at") or 0) >= time.time() - CHECK_FRESH_S):
            raise Bad(409, "run FORMAT CHECK on this drive first (a passing check in the last 5 minutes)")
        if last.get("needs_ack") and not ack:
            raise Bad(409, "the drive isn't blank: acknowledge that it gets erased")
        d = next((x for x in dl.disks() if x["name"] == device), None)
        if d is None or d["role"] != "ok" or not dl.same_drive(d["identity"], last.get("identity") or {}):
            raise Bad(409, f"{device} isn't the drive that was checked: check it again")
        return {"check": last}                      # the job re-validates it before it writes
    now = round(time.time(), 3)
    return _queue({"op": "format", "device": device, "ack": ack, "armed": {"by": "screen", "at": now, "until": now + ARM_S}},
                  check=check_first)


def formats():
    """GET /api/disk/formats: the latest formats from the store's writes.jsonl (op: format), newest first."""
    if not dl.store_mounted():
        return {"formats": []}
    rows = [w for w in dl.writes() if w.get("op") == "format"][::-1][:6]
    return {"formats": [{"date": w.get("date"), "state": w.get("state"), "device": w.get("device"), "fs": w.get("fs"),
                         "table": w.get("table"), "label": w.get("label"), "error": w.get("error"), "written": bool(w.get("written")),
                         "target": " ".join(x for x in ((w.get("target") or {}).get("vendor"), (w.get("target") or {}).get("model")) if x)}
                        for w in rows]}


# --- the MAME CHD check (the plan's §7, Task 3) --------------------------------------------------------------------------
def _mame_roms():
    from . import libsource
    try:
        with open(config.MAME_ROMS, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    return libsource.mame_roms(data)


def chds():
    """GET /api/disk/chd: the reference CHDs in the store's _chd/ folder, each with the MAME disk it is (chdman info reads only a CHD's
    header, so this is quick)."""
    from gatboxlib import chd
    if not dl.store_mounted():
        return {"mounted": False, "chds": []}
    return {"mounted": True, "chds": chd.list_chds(os.path.realpath(dl.DISKS), _mame_roms())}


def mame_request(body):
    """POST /api/disk/mame {image}: the MAME CHD check of one stored image, as a disk job (it reads the image, and may unpack a CHD
    into the store to see where they differ). The machine's MAME disks go with the request: the library's lists, which the job can't
    read itself. A hub's machine counts as the game it is linked to."""
    from gatboxlib import chd
    body = _obj(body)
    _store()
    path, img = _image(body.get("image"))
    machine = img.get("machine") or "unassigned"
    lib = roster.library(machine) if machine != "unassigned" else None
    disks = chd.mame_disks(_mame_roms(), lib) if lib else {}
    return _queue({"op": "mame", "image": path, "machine": machine, "disks": disks})


def references():
    """GET /api/disk/references: the test-fixture library. Each image marked as a reference and each CHD in _chd/, with its MAME
    answer, its last sweep check, and why the sweep says not to trust it (a phone reads this too)."""
    if not dl.store_mounted():
        return {"mounted": False, "references": [], "chds": []}
    sw = sweep_state()
    refs = []
    for i in dl.images():
        if i.get("reference"):
            r = RF.image_ref(i["image"], i)
            r.update(check=image_check(i["image"], i.get("sha256"), sw), distrust=RF.distrust(r, sw))
            refs.append(r)
    cs = []
    for row in chds()["chds"]:
        r = RF.chd_ref(row)
        c = (sw.get("chds") or {}).get(row["file"])
        r.update(check={"state": c.get("state"), "at": c.get("at"), "level": SW.level(c), "words": SW.words(c)} if c else None,
                 distrust=RF.distrust(r, sw))
        cs.append(r)
    refs.sort(key=lambda r: (r["machine"] or "", r["label"] or ""))
    return {"mounted": True, "references": refs, "chds": cs}


def reference_request(body):
    """POST /api/disk/reference {image, mark, note?}: MARK AS REFERENCE (mark true) or UNMARK, a disk job (the sidecar is the job's to
    write, as FILE UNDER). The Pi's own screen (the write gate)."""
    body = _obj(body)
    _store()
    path, img = _image(body.get("image"))
    mark, note = body.get("mark"), body.get("note") or ""
    if not isinstance(mark, bool):
        raise Bad(400, "mark: true (a reference) or false (not one)")
    if not isinstance(note, str) or len(note) > 500:
        raise Bad(400, "note: at most 500 characters")
    if mark and not img.get("sha256"):
        raise Bad(409, "this image's record has no SHA-256, so a drive can't be checked against it")
    return _queue({"op": "reference", "image": path, "mark": mark, "note": note.strip()})


def refcheck_request(body):
    """POST /api/disk/refcheck {device, identity, machine?}: CHECK AGAINST THE REFERENCES, a disk job that reads the drive and writes
    nothing. MACHINE is the FOR machine; none or unassigned: every reference (the owner's answer, 2026-12-08). That machine's MAME
    disks go with the request, as for MAME CHECK."""
    from gatboxlib import chd
    body = _obj(body)
    _store()
    d = _disk(body.get("device"), body.get("identity"))
    machine = body.get("machine") or "unassigned"
    if machine != "unassigned" and machine not in (roster.slugs() or set()):
        raise Bad(404, f"not in the roster: {machine!r}")
    req = {"op": "refcheck", "device": d["name"], "identity": d["identity"], "machine": machine}
    if machine != "unassigned":
        lib = roster.library(machine)
        req["disks"] = chd.mame_disks(_mame_roms(), lib) if lib else {}
    return _queue(req)


def incoming():
    """GET /api/disk/incoming: the files waiting in the store's _incoming folder for IMPORT, and a label made from each name."""
    if not dl.store_mounted():
        return {"mounted": False, "files": []}
    from gatboxlib import disks as D
    rows = D.incoming()
    for r in rows:
        r["label"] = _import_label(r["name"])
    return {"mounted": True, "folder": D.incoming_dir(), "files": rows}


def _import_label(name):
    stem = re.sub(r"\.(img|bin|raw|dd|iso)$", "", name, flags=re.I)
    lab = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-._")[:40].rstrip("-._")
    return lab if LABEL.match(lab or "") else "IMPORTED"


def import_request(body):
    """POST /api/disk/import {file, machine, label, media, note?}: IMPORT a waiting file, filed like a READ. A disk job: it hashes
    the file and moves it into the store (the store is the job's to write)."""
    body = _obj(body)
    _store()
    from gatboxlib import disks as D
    name = body.get("file")
    row = next((r for r in D.incoming() if r["name"] == name), None) if isinstance(name, str) else None
    if row is None:
        raise Bad(404, f"{name!r} isn't waiting in {D.INCOMING}")
    if not row["settled"]:
        raise Bad(409, f"{name} changed {row['age']:.0f} s ago: it may still be arriving")
    if not body.get("machine"):
        raise Bad(400, "machine: a roster slug, or unassigned")
    machine = _machine(body)
    label = body.get("label") or _import_label(name)
    if not isinstance(label, str) or not LABEL.match(label):
        raise Bad(400, "label: 1-40 of letters, digits, '.', '_', '-'")
    media = body.get("media") or "hdd"
    if media not in MEDIA:
        raise Bad(400, "media: hdd, cf, sd or ssd")
    return _queue({"op": "import", "file": name, "machine": machine, "label": label, "media": media,
                   "realm": _realm(machine) if machine != "unassigned" else None, "note": str(body.get("note") or "")[:500]})


def file_request(body):
    """POST /api/disk/file {image, machine}: FILE UNDER. Which machine a stored image is for, or "unassigned" (NOT ARCADE).
    A disk job, because the store is the job's to write; it changes the image's sidecar only."""
    body = _obj(body)
    _store()
    path, img = _image(body.get("image"))
    if not body.get("machine"):
        raise Bad(400, "machine: a roster slug, or unassigned")
    machine = _machine(body)
    return _queue({"op": "file", "image": path, "machine": machine, "realm": _realm(machine) if machine != "unassigned" else None})


# --- the swap checklist ------------------------------------------------------------------------------------------------
# One record per write, made when the write is queued, and one per checklist started on its own (a drive written
# somewhere else, an original put back). Kept in gatbox-web's state (the store is the job's to write), the newest 50.
BOOK_KEEP = 50
WRITE_ID = re.compile(r"^[0-9a-f]{12}$")


def _book_path():
    return os.path.join(config.CTRL, "disk-checklists.json")


def _book():
    try:
        with open(_book_path(), encoding="utf-8") as f:
            b = json.load(f)
    except (OSError, ValueError):
        return {}
    return b if isinstance(b, dict) else {}


def _save(book):
    keep = dict(sorted(book.items(), key=lambda kv: (kv[1] or {}).get("at") or 0, reverse=True)[:BOOK_KEEP])
    tmp = _book_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(keep, f)
    os.replace(tmp, _book_path())


def _record(write_id, **what):
    with _lock:
        b = _book()
        b[write_id] = dict(what, at=round(time.time(), 3), items={})
        _save(b)


def new_checklist():
    """POST /api/disk/checklist/new: a checklist on its own."""
    write_id = uuid.uuid4().hex[:12]
    _record(write_id, image=None, device=None, machine=resolved()["machine"], target=None)   # the machine now set
    return checklist(write_id)


def checklists():
    """GET /api/disk/checklists: the kept checklists, newest first, with how many lines are ticked."""
    b = _book()
    rows = sorted(b.items(), key=lambda kv: (kv[1] or {}).get("at") or 0, reverse=True)
    return {"checklists": [{"write": k, "image": v.get("image"), "device": v.get("device"), "target": v.get("target"),
                            "at": v.get("at"), "of": len(CHECKLIST),
                            "done": sum(1 for t in (v.get("items") or {}).values() if (t or {}).get("done"))}
                           for k, v in rows]}


def checklist(write_id=None):
    """GET /api/disk/checklist[?write=ID]: that write's checklist, or the newest one; its items and their ticks."""
    b = _book()
    if write_id is None:
        write_id = max(b, key=lambda k: (b[k] or {}).get("at") or 0, default=None)
    elif write_id not in b:
        raise Bad(404, f"no checklist for write {write_id!r}")
    rec = b.get(write_id) or {}
    ticks = rec.get("items") or {}
    return {"write": write_id, "image": rec.get("image"), "device": rec.get("device"), "target": rec.get("target"),
            "machine": rec.get("machine"), "at": rec.get("at"),
            "items": [{"when": w, "item": k, "text": text, "done": bool((ticks.get(k) or {}).get("done")),
                       "at": (ticks.get(k) or {}).get("at")} for w, k, text in CHECKLIST]}


def tick(body):
    """POST /api/disk/checklist {write, item, done}: tick or untick one item. It blocks nothing."""
    body = _obj(body)
    write_id, item, done = body.get("write"), body.get("item"), body.get("done")
    if not isinstance(write_id, str) or not WRITE_ID.match(write_id):
        raise Bad(400, "write: the write's job id")
    if item not in {k for _, k, _ in CHECKLIST} or not isinstance(done, bool):
        raise Bad(400, "item: one of the checklist's, done: true or false")
    with _lock:
        b = _book()
        if write_id not in b:
            raise Bad(404, f"no checklist for write {write_id!r}")
        b[write_id].setdefault("items", {})[item] = {"done": done, "at": round(time.time(), 3)}
        _save(b)
    return checklist(write_id)


# --- the job record -----------------------------------------------------------------------------------------------------
# The bench procedure's Appendix B ("Job record"), filled in from what the deck wrote down: the image's sidecar, the store's
# writes.jsonl and the swap checklist. A line the deck does not know stays blank (value None) to be written in by hand.
# Times go out as epochs, for the browser to show in its own zone.
_row, _took, _drive_text, _contents_text = R.row, R.took, R.drive_text, R.contents_text   # shared with every record (gatboxlib/records.py)


def _check_row(c):
    """The record's line for the sweep: blank until the image's first check."""
    if not c:
        return _row("Last integrity check", None)
    return _row("Last integrity check", c["words"], c["at"], {"ok": True, "bad": False}.get(c["level"]))


def record(rel):
    """GET /api/disk/record?image=REL: the job record of one stored image, as sections of rows."""
    _store()
    side = dl.sidecar(rel)
    if side is None:
        raise Bad(404, f"not an image in the store: {rel!r}")
    dd, fp = side.get("ddrescue") or {}, side.get("fingerprint") or {}
    reads = side.get("reads")
    started, finished = side.get("started"), side.get("finished")
    passes = side.get("passes") or []
    arch = (side.get("archive") or {}).get("state")
    read = [_row("Date and machine", side.get("machine") or "unassigned", started),
            _row("Source media", _drive_text(side.get("source")) or None),
            _row("What it is", {"hdd": "hard disk", "cf": "CF card", "sd": "SD card", "ssd": "SSD"}.get(side.get("media"), side.get("media"))),
            _row("Fingerprint, first 64 MiB (non-zero bytes)", f"{fp['nonzero']:,}" if isinstance(fp.get("nonzero"), int) else None),
            _row("ddrescue", (f"{dd['rescued_pct']}% rescued · {dd['bad_areas']} bad area{'' if dd['bad_areas'] == 1 else 's'}"
                              f" · {dd['bad_bytes']:,} bytes not read") if dd else None, ok=bool(dd.get("complete")) if dd else None),
            _row("Passes", (f"{len(passes)} ddrescue pass{'' if len(passes) == 1 else 'es'}"
                            + (", read twice and both match" if reads == 2 else ", read once")) if passes else None),
            _row("Read took", _took(started, finished)),
            _row("Image file", rel),
            _row("Image bytes", f"{side['bytes']:,}" if isinstance(side.get("bytes"), int) else None),
            _row("Image SHA-256", side.get("sha256")), _row("Image SHA-1", side.get("sha1")),
            _row("Copied to the archive", {"pending": "queued, not sent yet", "uploaded": "in the archive", "none": "no: not for a machine, so it is not queued"}.get(arch, arch)),
            _check_row(image_check(rel, side.get("sha256"), sweep_state())),
            _row("Notes", side.get("note") or None)]
    sections = [{"title": "THE READ", "rows": read}]

    mine = [w for w in dl.writes() if w.get("sha1") and w.get("sha1") == side.get("sha1")][::-1][:6]
    wrows = []
    for w in mine:
        ok = w.get("state") == "verified"
        wrows.append(_row("Write" + (" (verify only)" if w.get("verify_only") else "")
                          + (" (restore: back on the drive it came from)" if w.get("restore") else ""),
                          "verified: read back twice, both equal the image" if ok
                          else "stopped" + (f": {w['error']}" if w.get("error") else "") + (", part of the image was written" if w.get("written") else ", nothing was written"),
                          w.get("epoch"), ok))
        wrows.append(_row("Target media", _drive_text(w.get("target"))))
        if w.get("contents") is not None:
            wrows.append(_row("On the target before", _contents_text(w.get("contents")) + (", overwrite acknowledged" if w.get("ack") else "")))
        if isinstance(w.get("untouched_bytes"), int) and ok:
            wrows.append(_row("Beyond the image, left as it was", f"{w['untouched_bytes']:,} bytes"))
    sections.append({"title": "WRITTEN TO A DRIVE", "rows": wrows or [_row("Written to a drive", None)]})

    b = _book()
    lists = sorted(((k, v) for k, v in b.items() if (v or {}).get("image") == rel), key=lambda kv: kv[1].get("at") or 0, reverse=True)
    write_id = lists[0][0] if lists else None
    ticks = (lists[0][1].get("items") or {}) if lists else {}
    cab = []
    for when, key, text in CHECKLIST:
        t = ticks.get(key) or {}
        cab.append(_row(("Before: " if when == "before" else "After: ") + text, "done" if t.get("done") else None, t.get("at") if t.get("done") else None,
                        True if t.get("done") else None))
    sections.append({"title": "IN THE CAB", "rows": cab})
    return {"image": rel, "label": side.get("label"), "machine": side.get("machine"), "writes": len(mine),
            "checklist": write_id, "sections": sections}


def watch():
    """Relay the job's progress: an SSE 'disk' event whenever the spool changes."""
    def loop():
        last = None
        while True:
            try:
                sig = tuple(os.stat(spool(n)).st_mtime_ns if os.path.exists(spool(n)) else 0
                            for n in ("request.json", "running.json", "status.json"))
                if sig != last:
                    if last is not None:
                        LIVE.emit("disk", status())
                    last = sig
            except OSError:
                pass
            time.sleep(0.5)
    threading.Thread(target=loop, name="disk-watch", daemon=True).start()

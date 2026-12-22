# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""WRITES and RECORDS in gatbox-web: GET /api/writes and GET /api/record (docs/plans/2026-12-08-write-log-and-records.md).

Read-only. The log is merged from gatbox-dump's <roms>/burns.jsonl and gatbox-disk's <store>/writes.jsonl; a record is built from
one of those lines, a dump's sidecar, or a rail session's report (gatboxlib/records.py). A phone reads both: a record is printed
from a phone, since the 7" has no printer. An image's own job record stays at /api/disk/record.
"""
import json
import os
import re

from gatboxlib import disks as dl
from gatboxlib import records as R
from gatboxlib import writelog as W

from . import config, report, roster
from .live import LIVE
from .meter import Bad

DUMP_KEY = re.compile(r"^dump:([A-Za-z0-9][A-Za-z0-9_-]{0,63})/([A-Za-z0-9][A-Za-z0-9._-]{0,80}\.bin)$")
RECORD_KINDS = ("session", "dump", "logic") + W.KINDS


def _burns():
    return W.read_lines(os.path.join(config.ROMS, "burns.jsonl"))


def _store():
    """writes.jsonl's lines, or None when the image store isn't mounted (its log lives on it)."""
    return W.read_lines(os.path.join(os.path.realpath(dl.DISKS), "writes.jsonl")) if dl.store_mounted() else None


def _names(slugs):
    out = {}
    for s in slugs:
        if s and s != "unassigned" and s not in out:
            try:
                out[s] = roster.name(s)
            except Exception:                         # a broken roster or hub cache costs the name, not the log
                out[s] = None
    return out


def writes(kind=None, limit=None):
    """GET /api/writes?kind=&limit=: every hardware write the deck logged, newest first."""
    if kind is not None and kind not in W.KINDS:
        raise Bad(400, "kind: one of " + ", ".join(W.KINDS))
    try:
        n = int(limit) if limit not in (None, "") else 200
    except ValueError:
        raise Bad(400, "limit: a number")
    burns, store = _burns(), _store()
    names = _names({x.get("machine") for x in burns + (store or [])})
    every = W.entries(burns, store, kind=kind, names=names)
    return {"store": store is not None, "kinds": list(W.KINDS), "total": len(every), "writes": every[:max(1, min(n, 1000))]}


def _side(key):
    """A dump's sidecar from its key, only from inside the dump archive."""
    m = DUMP_KEY.match(key or "")
    if not m:
        raise Bad(400, "id: a dump's key, dump:<machine>/<file>.bin")
    root = os.path.realpath(config.ROMS)
    path = os.path.realpath(os.path.join(root, m.group(1), m.group(2)[:-4] + ".json"))
    if not path.startswith(root + os.sep) or m.group(1) == "_images":
        raise Bad(400, "id: not a dump in the archive")
    try:
        with open(path, encoding="utf-8") as f:
            side = json.load(f)
    except (OSError, ValueError):
        raise Bad(404, f"no dump {key!r} in the archive")
    if not isinstance(side, dict):
        raise Bad(404, f"no dump {key!r} in the archive")
    return side


def _run(rid):
    """A T48 job's run folder ({id, run, events}), or None: an old dump or burn has none, and a run that can't be read
    costs the record its run rows, not the record."""
    if not rid:
        return None
    from . import dump
    try:
        return dump.run(rid)
    except Bad:
        return None


def record(kind, key):
    """GET /api/record?kind=&id=: one procedure's record, as sections of rows (the DISK job record's shape)."""
    if kind not in RECORD_KINDS:
        raise Bad(400, "kind: one of " + ", ".join(RECORD_KINDS))
    if not isinstance(key, str) or not key:
        raise Bad(400, "id: which one")
    if kind == "session":
        if not config.log_path(key):
            raise Bad(404, f"no session {key!r}")
        J = report.summary(key, live=key == LIVE.name and LIVE.logging())
        return R.session(J, key, _names({J.get("machine")}))
    if kind == "logic":                               # a LOGIC capture (docs/plans/2026-12-10-logic-v3.md, C2)
        from . import logic as LG
        S = LG.summary(key)
        mach = S["meta"].get("machine")
        try:
            pname = (LG.presets().get(S["meta"].get("preset") or "") or {}).get("name")
        except Bad:
            pname = None
        arc, cmp = LG.archived(), LG.compare(key, {})
        return R.capture(S, cmp, _names({mach} | {r.get("machine") for r in cmp.get("refs") or []}),
                         labels=LG.settings()["labels"], preset_name=pname, archived=None if arc is None else bool(arc.get(key)))
    if kind == "dump":
        side = _side(key)
        return R.dump(side, key, _names({side.get("machine") or key[5:].split("/", 1)[0]}), _run(side.get("run")))
    if kind == "burn":
        burns = _burns()
        hit = W.find(burns, None, "burn", key)
        if hit is None:
            raise Bad(404, f"no burn {key!r} in burns.jsonl")
        line = hit[0]
        root = os.path.realpath(config.ROMS)
        real = os.path.realpath(str(line.get("image") or "")) if line.get("image") else None
        image = os.path.relpath(real, root) if real and real.startswith(root + os.sep) and os.path.isfile(real) else None
        return R.burn(line, key, image, _names({line.get("machine")}), _run(line.get("run")))
    store = _store()
    if store is None:
        raise Bad(409, "IMAGE STORE NOT CONNECTED: the disk writes are logged on it")
    hit = W.find(None, store, kind, key)
    if hit is None:
        raise Bad(404, f"no {kind} {key!r} in the store's log")
    line = hit[0]
    rel = _store_rel(line.get("image"))
    if rel:
        line = dict(line, image=rel)
    return R.disk(line, kind, key, _names({line.get("machine")}), kept=dl.sidecar(rel) is not None)


def _store_rel(path):
    """The store-relative name of an image a write line names (gatbox-disk logs its real, absolute path), or None for a path
    that isn't inside the store."""
    if not isinstance(path, str) or not path:
        return None
    store = os.path.realpath(dl.DISKS)
    real = os.path.realpath(path if os.path.isabs(path) else os.path.join(store, path))
    return os.path.relpath(real, store) if real.startswith(store + os.sep) else None

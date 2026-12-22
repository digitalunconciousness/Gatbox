# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""WRITES: one list of the deck's hardware writes, merged from the logs the jobs already keep
(docs/plans/2026-12-08-write-log-and-records.md).

Two logs, one writer each, both append-only: gatbox-dump writes a line per burn to <roms>/burns.jsonl, and gatbox-disk a line per
WRITE, RESTORE, FORMAT and HOLES pass to <store>/writes.jsonl. Nothing here writes; entries() merges what they hold, newest first.
A line that isn't JSON or has no epoch is skipped (a power cut can leave half a line). A verify-only WRITE wrote nothing, so it
isn't listed; reads (dumps, disk READs, IMPORTs) have their records on their own tabs and no line here (the owner, 2026-12-08).
"""
import json
import os

from . import records as R

KINDS = ("burn", "write", "restore", "format", "holes")


def read_lines(path):
    """Every JSON object in a .jsonl file that carries an epoch, oldest first; [] when the file can't be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            raw = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in raw:
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if isinstance(j, dict) and isinstance(j.get("epoch"), (int, float)) and not isinstance(j.get("epoch"), bool):
            out.append(j)
    return out


def burn_key(epoch, sha1):
    """A burn's id: the key gatbox-sync sends it to the hubs under (gatboxweb/romsync.py), so a record and a hub agree."""
    return f"burn:{float(epoch):.3f}:{sha1}"


def disk_key(epoch):
    return f"{float(epoch):.3f}"


def kind_of(line):
    """Which disk job a writes.jsonl line is: write, restore, format or holes; None for a verify-only WRITE (nothing written) and
    for an op this deck doesn't know."""
    op = line.get("op")
    if op is None:
        return None if line.get("verify_only") else "restore" if line.get("restore") else "write"
    return op if op in ("format", "holes") else None


def _base(p):
    return os.path.basename(p) if isinstance(p, str) and p else None


def entries(burns, store, kind=None, limit=None, names=None):
    """BURNS: burns.jsonl's lines; STORE: writes.jsonl's (or None when the store isn't mounted). NAMES: roster slug -> name.
    -> newest first, each {kind, id, epoch, ok, written, result, what, sha1, machine, armed}. WHAT is the job in one line (the
    image and where it went); WRITTEN is None when a stopped line doesn't say (burns logged before 2026-12-08)."""
    out = []
    for b in burns:
        ok = b.get("state") == "verified"
        out.append({"kind": "burn", "id": burn_key(b["epoch"], b.get("sha1")), "epoch": b["epoch"], "ok": ok,
                    "written": True if ok else b.get("written"),
                    "result": "verified" if ok else R.stopped_text(b.get("error"), b.get("written"), "the chip"),
                    "what": f"{_base(b.get('image')) or '?'} → {b.get('part') or '?'}", "sha1": b.get("sha1"),
                    "machine": R.machine_text(b.get("machine"), names), "armed": R.armed(b.get("armed"), "the part name")["value"]})
    for w in store or []:
        k = kind_of(w)
        if k is None:
            continue
        ok = w.get("state") in ("verified", "done")
        drive = R.drive_text(w.get("target")) or w.get("device") or "?"
        if k == "holes":
            imgs, freed = w.get("images") or [], w.get("freed")
            what = f"the image store: {len(imgs)} image{'' if len(imgs) == 1 else 's'}" + (f", {freed:,} bytes freed" if isinstance(freed, int) else "")
        elif k == "format":
            made = " ".join(x for x in ({"dos": "MBR", "gpt": "GPT"}.get(w.get("table"), w.get("table")), w.get("fs")) if x)
            what = f"{made or 'a format'} → {drive}"
        else:
            what = f"{_base(w.get('image')) or '?'} → {drive}"
        out.append({"kind": k, "id": disk_key(w["epoch"]), "epoch": w["epoch"], "ok": ok,
                    "written": None if k == "holes" else True if ok else w.get("written"),
                    "result": ("done" if k == "holes" else "verified") if ok
                    else R.stopped_text(w.get("error"), None if k == "holes" else w.get("written"), "the images" if k == "holes" else "the drive"),
                    "what": what, "sha1": w.get("sha1"), "machine": R.machine_text(w.get("machine"), names),
                    "armed": R.armed(w.get("armed"), "the drive's model")["value"] if k != "holes" else None})
    if kind:
        out = [e for e in out if e["kind"] == kind]
    out.sort(key=lambda e: (e["epoch"], e["id"]), reverse=True)
    return out[:limit] if limit else out


def find(burns, store, kind, key):
    """The log line behind an entry: (line, kind) or None."""
    if kind == "burn":
        return next(((b, "burn") for b in burns if burn_key(b["epoch"], b.get("sha1")) == key), None)
    return next(((w, k) for w in store or [] for k in [kind_of(w)] if k == kind and disk_key(w["epoch"]) == key), None)

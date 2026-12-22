# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The image integrity sweep (docs/plans/2026-12-08-sweep-and-fixtures.md): what is due, what a result means, and the summary the
DISK tab and SYSTEM show. Pure: tools/gatbox-disk-sweep does the reading and keeps the state; gatbox-web and gatbox-disk only read it.

The state (gatbox-disk-sweep's state.json):
    {"run": {started, ended, result, why, all, checked}, "current": {kind, image, bytes, done} or None,
     "all_since": the start of a full pass (SWEEP NOW) not finished yet, or absent,
     "images": {<store-relative .img>: {sha256, bytes, at, state, took, error, where, fails, got}},
     "chds": {<file in _chd/>: {bytes, mtime, at, state, took, error}}}

An image's state: match; mismatch (its bytes, read twice alike, no longer hash to its sidecar's SHA-256); unstable (two reads gave
different bytes); unreadable (a read error, and where); size (the file isn't the sidecar's size); gone (the sidecar is there and the
image isn't); no_record (an image with no sidecar: nothing to check it against). A CHD's: ok, bad (chdman verify failed), unreadable.
"""
import os

WEEK = 7 * 24 * 3600
INTERVAL = float(os.environ.get("GATBOX_SWEEP_INTERVAL", str(WEEK)))
STATE_DIR = os.environ.get("GATBOX_DISK_SWEEP_STATE", "/var/lib/gatbox-disk-sweep")
SPOOL = os.environ.get("GATBOX_DISK_SWEEP_SPOOL", "/var/spool/gatbox-disk-sweep")
NOW_FILE = "now.json"                     # SWEEP NOW: gatbox-web leaves it, the sweep removes it as it starts

IMAGE_STATES = ("match", "mismatch", "unstable", "unreadable", "size", "gone", "no_record")
CHD_STATES = ("ok", "bad", "unreadable")


def due(entries, results, now, interval=INTERVAL, every=False, since=None):
    """The keys of ENTRIES ({key: {"sha256", "bytes"}} for images, {key: {"bytes", "mtime"}} for CHDs) to check in this run, the
    never-checked first and then the longest-unchecked. One is due when it was never checked, when what it is changed since (another
    SHA-256 in its sidecar, another size or time on a CHD), when its last check is INTERVAL old, or when the last read failed (a read
    error is tried again at the next run before it counts twice). EVERY: all of them. SINCE (SWEEP NOW, a time): each one not checked
    since then, so a full pass that a disk job stopped carries on where it was at the next run, rather than from the start."""
    out = []
    for key, e in entries.items():
        r = results.get(key) or {}
        same = all(r.get(k) == e.get(k) for k in e)
        if (every or not r.get("at") or not same or now - r["at"] >= interval or r.get("state") == "unreadable"
                or (since and r["at"] < since)):
            out.append((r.get("at") or 0, key))
    return [k for _, k in sorted(out)]


def level(r):
    """ok, warn, bad or info (no record to check against), for one image's or CHD's last result (None: not checked yet)."""
    if not r or not r.get("state"):
        return None
    st = r["state"]
    if st in ("match", "ok"):
        return "ok"
    if st == "unreadable" and (r.get("fails") or 1) < 2:
        return "warn"                     # once: tried again at the next run
    if st == "no_record":
        return "info"                     # nothing to check it against: said, not counted as a problem
    return "bad"


WORDS = {
    "match": "matches the SHA-256 it was read with",
    "mismatch": "its bytes no longer hash to the SHA-256 it was read with: a bad sector on the store, or the file was changed",
    "unstable": "two reads gave different bytes: the store's drive or its USB link is failing",
    "unreadable": "a read error on the store",
    "size": "the file isn't the size its record says",
    "gone": "its record is there and the image isn't",
    "no_record": "no record (sidecar) to check it against",
    "ok": "chdman verify passed",
    "bad": "chdman verify failed",
}


def words(r):
    """One image's or CHD's last result in words, with where and why when there is one."""
    if not r or not r.get("state"):
        return "not checked yet"
    w = WORDS.get(r["state"], r["state"])
    if r["state"] == "unreadable":
        w += f" at byte {r['where']:,}" if isinstance(r.get("where"), int) else ""
        w += ": tried again at the next run" if (r.get("fails") or 1) < 2 else f", {r.get('fails')} runs in a row"
    if r.get("error") and r["state"] in ("unreadable", "bad"):
        w += f" ({r['error']})"
    return w


def summary(state, now=None, interval=INTERVAL):
    """What the DISK tab's store line and SYSTEM's tile say: the last run, the counts by level, each problem, how many are due."""
    state = state or {}
    imgs, chds = state.get("images") or {}, state.get("chds") or {}
    counts = {"ok": 0, "warn": 0, "bad": 0, "info": 0, "unchecked": 0}
    problems = []
    for kind, rows in (("image", imgs), ("chd", chds)):
        for key, r in sorted(rows.items()):
            lv = level(r)
            counts[lv or "unchecked"] += 1
            if lv in ("warn", "bad"):
                problems.append({"kind": kind, "key": key, "level": lv, "state": r.get("state"), "at": r.get("at"), "words": words(r)})
    ats = [r["at"] for r in list(imgs.values()) + list(chds.values()) if r.get("at")]
    return {"run": state.get("run"), "current": state.get("current"), "images": len(imgs), "chds": len(chds), "counts": counts,
            "problems": problems, "oldest": min(ats) if ats else None, "interval": interval}

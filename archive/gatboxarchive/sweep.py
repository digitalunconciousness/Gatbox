# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The archive's integrity sweep (docs/plans/2026-12-08-sweep-and-fixtures.md): every stored disk image and every file in the file
store (manuals, ROM and dump images) re-hashed against the SHA-256 that names it, each once a week, at idle priority
(gatbox-archive-sweep.timer). The deck runs its own sweep of its own store; this one is the archive's copies.

A damaged disk image (two reads alike, neither the SHA-256 it is named by) is moved to <disks>/damaged/ with its sidecar, never
deleted, and leaves the list: the deck sends it again when its own copy matched at its last check. A LOGIC capture (<disks>/logic,
LOGIC v3) is checked the same way and moved to <disks>/logic/damaged/; the deck sends it again as it does an image. A damaged file in the file store
is only reported: a manual or a ROM image there is named by its hash in the library, and nothing sends it again on its own.

    <data>/sweep.json   {"run": {started, ended, result, why, all, checked},
                         "images": {<sha256>: {bytes, at, state, took, got, error}}, "files": {<sha256>: {...}},
                         "captures": {<sha256>: {...}}}

States: match; mismatch (moved aside, for an image); unstable (two reads disagreed: the disk under the archive is failing);
unreadable (a read error); gone (listed when the run began, not there when it was read).
"""
import fcntl
import hashlib
import json
import os
import re
import time

from gatboxlib import sweep as SW

INTERVAL = float(os.environ.get("ARCHIVE_SWEEP_INTERVAL", str(SW.WEEK)))
CHUNK = 4 << 20
_SHA = re.compile(r"^[0-9a-f]{64}$")
CAPTURES = "logic"          # <disks>/logic: the deck's LOGIC captures, a store of the disk images' kind (LOGIC v3, C4)


def state_path(data):
    return os.path.join(data, "sweep.json")


def load(data):
    """The last sweep's state: {} before the first."""
    try:
        with open(state_path(data), encoding="utf-8") as f:
            st = json.load(f)
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data, st):
    tmp = state_path(data) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f)
    os.replace(tmp, state_path(data))


def stored_images(disks_root):
    """{sha256: path} of every stored disk image."""
    out, base = {}, os.path.join(disks_root, "stored")
    try:
        dirs = os.listdir(base)
    except OSError:
        return out
    for d in dirs:
        try:
            names = os.listdir(os.path.join(base, d))
        except OSError:
            continue
        for n in names:
            if n.endswith(".img") and _SHA.match(n[:-4]):
                out[n[:-4]] = os.path.join(base, d, n)
    return out


def stored_files(files_root):
    """{sha256: path} of every file in the file store (<root>/<aa>/<sha256>; its .incoming parts are not files yet)."""
    out = {}
    try:
        dirs = [d for d in os.listdir(files_root) if len(d) == 2]
    except OSError:
        return out
    for d in dirs:
        try:
            names = os.listdir(os.path.join(files_root, d))
        except OSError:
            continue
        for n in names:
            if _SHA.match(n) and n.startswith(d):
                out[n] = os.path.join(files_root, d, n)
    return out


def hash_file(path):
    """SHA-256 of a whole file, read past the page cache's keeping (it is read once a week, not again soon)."""
    h = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_SEQUENTIAL)
        off = 0
        while True:
            b = os.pread(fd, CHUNK, off)
            if not b:
                break
            h.update(b)
            os.posix_fadvise(fd, off, len(b), os.POSIX_FADV_DONTNEED)
            off += len(b)
    finally:
        os.close(fd)
    return h.hexdigest()


def check(path, sha):
    """One stored file against the SHA-256 that names it. Read twice when it differs, so a mismatch is two reads alike."""
    try:
        first = hash_file(path)
        if first == sha:
            return {"state": "match"}
        second = hash_file(path)
    except FileNotFoundError:
        return {"state": "gone"}
    except OSError as e:
        return {"state": "unreadable", "error": e.strerror or str(e)}
    if second != first:
        return {"state": "unstable", "got": [first, second]}
    return {"state": "mismatch", "got": first}


def move_aside(disks_root, sha, path, got):
    """A damaged disk image out of the list, kept: <disks>/damaged/<sha256>.img and .json, the sidecar saying what was found."""
    dd = os.path.join(disks_root, "damaged")
    os.makedirs(dd, mode=0o750, exist_ok=True)
    if os.path.exists(os.path.join(dd, sha + ".img")):       # damaged before, sent again, damaged again: the older pair is kept too
        stamp = str(int(os.path.getmtime(os.path.join(dd, sha + ".img"))))
        for ext in (".img", ".json"):
            try:
                os.replace(os.path.join(dd, sha + ext), os.path.join(dd, f"{sha}.{stamp}{ext}"))
            except OSError:
                pass
    side_src = path[:-4] + ".json"
    try:
        with open(side_src, encoding="utf-8") as f:
            side = json.load(f)
    except (OSError, ValueError):
        side = {}
    side["damaged"] = {"at": round(time.time(), 3), "got": got}
    with open(os.path.join(dd, sha + ".json.tmp"), "w", encoding="utf-8") as f:
        json.dump(side, f, indent=1)
    os.replace(os.path.join(dd, sha + ".json.tmp"), os.path.join(dd, sha + ".json"))
    os.replace(path, os.path.join(dd, sha + ".img"))      # the image first out of stored/: it is what makes it "stored"
    try:
        os.remove(side_src)
    except OSError:
        pass


def damaged(disks_root):
    """The images moved aside and not stored again since: [{sha256, size, at, got, machine, label}]."""
    out, dd = [], os.path.join(disks_root, "damaged")
    try:
        names = sorted(os.listdir(dd))
    except OSError:
        return out
    for n in names:
        sha = n[:-5]
        if not n.endswith(".json") or not _SHA.match(sha):
            continue
        if os.path.isfile(os.path.join(disks_root, "stored", sha[:2], sha + ".img")):
            continue                                        # sent again and stored: no longer missing
        try:
            with open(os.path.join(dd, n), encoding="utf-8") as f:
                side = json.load(f)
        except (OSError, ValueError):
            side = {}
        dmg = side.get("damaged") or {}
        try:
            size = os.path.getsize(os.path.join(dd, sha + ".img"))
        except OSError:
            size = None
        out.append({"sha256": sha, "size": size, "at": dmg.get("at"), "got": dmg.get("got"), "machine": side.get("machine"),
                    "label": side.get("label")})
    return out


def run(data, disks_root=None, files_root=None, every=False, say=print):
    """One sweep: what is due (a week since its last check, or never checked), the longest-unchecked first. -> the run record."""
    os.makedirs(data, exist_ok=True)
    lock = os.open(os.path.join(data, ".sweep.lock"), os.O_CREAT | os.O_RDWR, 0o640)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(lock)
        say("a sweep is already running")
        return None
    try:
        st = load(data)
        started = time.time()
        st["run"] = {"started": round(started, 3), "ended": None, "result": "running", "why": "", "all": every, "checked": 0}
        imgs, files = st.setdefault("images", {}), st.setdefault("files", {})
        caps = st.setdefault("captures", {})
        have_i = stored_images(disks_root) if disks_root else {}
        have_f = stored_files(files_root) if files_root else {}
        cap_root = os.path.join(disks_root, CAPTURES) if disks_root else None
        have_c = stored_images(cap_root) if cap_root and os.path.isdir(os.path.join(cap_root, "stored")) else {}
        for rows, have in ((imgs, have_i), (files, have_f), (caps, have_c)):
            for k in list(rows):
                if (k in have) == bool(rows[k].get("moved")):
                    # stored again after it was moved aside (checked afresh), or taken away; a moved one stays to be said
                    del rows[k]
        ents_i = {k: {"bytes": os.path.getsize(p)} for k, p in have_i.items() if os.path.exists(p)}
        ents_f = {k: {"bytes": os.path.getsize(p)} for k, p in have_f.items() if os.path.exists(p)}
        todo = [("image", k) for k in SW.due(ents_i, imgs, started, INTERVAL, every)]
        todo += [("file", k) for k in SW.due(ents_f, files, started, INTERVAL, every)]
        ents_c = {k: {"bytes": os.path.getsize(p)} for k, p in have_c.items() if os.path.exists(p)}
        todo += [("capture", k) for k in SW.due(ents_c, caps, started, INTERVAL, every)]
        _save(data, st)
        bad = 0
        for kind, sha in todo:
            rows, path, e = {"image": (imgs, have_i.get(sha), ents_i.get(sha)), "file": (files, have_f.get(sha), ents_f.get(sha)),
                             "capture": (caps, have_c.get(sha), ents_c.get(sha))}[kind]
            t0 = time.monotonic()
            r = check(path, sha)
            r.update(e, at=round(time.time(), 3), took=round(time.monotonic() - t0, 1))
            if r["state"] == "unreadable":
                old = rows.get(sha) or {}
                r["fails"] = (old.get("fails") or 1) + 1 if old.get("state") == "unreadable" else 1
            if r["state"] == "mismatch" and kind in ("image", "capture"):
                move_aside(disks_root if kind == "image" else cap_root, sha, path, r["got"])
                r["moved"] = True
            rows[sha] = r
            st["run"]["checked"] += 1
            bad += SW.level(r) in ("warn", "bad")
            say(f"{kind} {sha[:12]}: {r['state']} ({r['took']} s)")
            _save(data, st)
        n = st["run"]["checked"]
        st["run"].update(ended=round(time.time(), 3), result="done",
                         why="nothing was due" if not n else f"{n} checked, " + (f"{bad} with a problem" if bad else "all good"))
        _save(data, st)
        say(st["run"]["why"])
        return st["run"]
    finally:
        os.close(lock)


def summary(data, disks_root=None):
    """The one line `gatbox-archive status` prints, and what /api/v1/disks says beside each image."""
    st = load(data)
    run_ = st.get("run") or {}
    rows = [r for k in ("images", "files", "captures") for r in (st.get(k) or {}).values()]
    problems = [r for r in rows if SW.level(r) in ("warn", "bad")]
    moved = damaged(disks_root) if disks_root else []
    if not run_:
        return "integrity: not swept yet"
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(run_.get("ended") or run_.get("started") or 0))
    return (f"integrity: last sweep {when} ({run_.get('result')}: {run_.get('why')}) · {len(rows)} checked, "
            + (f"{len(problems)} with a problem" if problems else "all match")
            + (f" · {len(moved)} disk image{'s' if len(moved) != 1 else ''} moved aside, waiting to be sent again" if moved else ""))


def checks(data, kind="images"):
    """{sha256: {at, state}} of the disk images (or the LOGIC captures: "captures"), for /api/v1/disks and /api/v1/captures."""
    return {k: {"at": r.get("at"), "state": r.get("state")} for k, r in (load(data).get(kind) or {}).items()}

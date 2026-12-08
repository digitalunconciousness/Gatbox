#!/usr/bin/env python3
"""gatbox-disk-sweep (docs/plans/2026-12-08-sweep-and-fixtures.md): the real tool over a fake image store (tests/fakedisk.py) and the
fake chdman. Images that match, one with a flipped byte, a short one, a sparse one, one with no sidecar, a sidecar with no image, one
that can't be read, CHDs that verify and one that doesn't; what is due and when; SWEEP NOW; the stop for a disk job; an unplugged
store. Every byte and name is invented.
    python3 tests/test-disk-sweep.py
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
sys.path.insert(0, os.path.join(REPO, "tests"))
from fakedisk import FakeDisks  # noqa: E402
from gatboxlib import sweep as SW  # noqa: E402

TOOL = os.path.join(REPO, "tools", "gatbox-disk-sweep")
DAY = 24 * 3600
passed = failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
        print(f"  ok    {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}")


def main():
    tmp = tempfile.mkdtemp(prefix="gatbox-disk-sweep-")
    try:
        pure()
        run(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"disk sweep: {passed} passed, {failed} failed")
    return 1 if failed else 0


def pure():
    print("gatboxlib/sweep.py:")
    now = 100 * DAY
    ents = {"a.img": {"sha256": "aa", "bytes": 1}, "b.img": {"sha256": "bb", "bytes": 1}, "c.img": {"sha256": "cc", "bytes": 1},
            "d.img": {"sha256": "dd", "bytes": 1}, "e.img": {"sha256": "ee", "bytes": 1}}
    res = {"a.img": {"sha256": "aa", "bytes": 1, "at": now - DAY, "state": "match"},
           "b.img": {"sha256": "bb", "bytes": 1, "at": now - 8 * DAY, "state": "match"},
           "c.img": {"sha256": "OTHER", "bytes": 1, "at": now - DAY, "state": "match"},
           "d.img": {"sha256": "dd", "bytes": 1, "at": now - DAY, "state": "unreadable", "fails": 1}}
    d = SW.due(ents, res, now, 7 * DAY)
    check("due: never checked first, then the longest-unchecked; a week old, a changed SHA-256 and a read error are due; a day-old "
          "match isn't", d == ["e.img", "b.img", "c.img", "d.img"])
    check("due, every (SWEEP NOW): all of them", sorted(SW.due(ents, res, now, 7 * DAY, every=True)) == sorted(ents))
    check("levels: a match is ok, one read error is to watch, two are bad, a mismatch is bad, no record is said but not a problem",
          SW.level({"state": "match"}) == "ok" and SW.level({"state": "unreadable", "fails": 1}) == "warn"
          and SW.level({"state": "unreadable", "fails": 2}) == "bad" and SW.level({"state": "mismatch"}) == "bad"
          and SW.level({"state": "no_record"}) == "info" and SW.level(None) is None)
    check("words: a read error says where, and that it's tried again",
          SW.words({"state": "unreadable", "where": 4194304, "fails": 1, "error": "Input/output error"})
          == "a read error on the store at byte 4,194,304: tried again at the next run (Input/output error)")
    s = SW.summary({"images": res, "chds": {"x.chd": {"state": "bad", "at": now, "error": "Error: raw SHA1"}}}, now)
    check("summary: the counts, the problems by level, the oldest check",
          s["counts"] == {"ok": 3, "warn": 1, "bad": 1, "info": 0, "unchecked": 0} and [p["key"] for p in s["problems"]] == ["d.img", "x.chd"]
          and s["oldest"] == now - 8 * DAY)


def run(tmp):
    F = FakeDisks(f"{tmp}/fake")
    F.mount_table()
    store = F.store
    spool, sspool, state = f"{tmp}/spool", f"{tmp}/sweep-spool", f"{tmp}/state"
    for d in (spool, sspool):
        os.makedirs(d)
    env = F.env(GATBOX_LIB=os.path.join(REPO, "backend"), GATBOX_DISK_SPOOL=spool, GATBOX_DISK_SWEEP_SPOOL=sspool,
                GATBOX_DISK_SWEEP_STATE=state)

    def image(rel, data, side=True, sparse_to=None, sha=None, nbytes="auto"):
        path = f"{store}/{rel}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
            if sparse_to:
                f.truncate(sparse_to)
        full = open(path, "rb").read() if sparse_to else data
        if side:
            j = {"label": os.path.basename(rel)[:-4], "machine": rel.split("/")[0], "sha1": hashlib.sha1(full).hexdigest(),
                 "sha256": sha or hashlib.sha256(full).hexdigest(), "bytes": len(full) if nbytes == "auto" else nbytes}
            json.dump(j, open(path[:-4] + ".json", "w"))
        return path

    def sweep(*args, extra=None):
        e = dict(env, **(extra or {}))
        r = subprocess.run([sys.executable, TOOL, *args], env=e, capture_output=True, text=True, timeout=120)
        return r

    def st():
        return json.load(open(f"{state}/state.json"))

    data = os.urandom(3 << 20)
    image("widget-wars/GOOD_20261201_aaaaaaaa.img", data)
    flip = image("widget-wars/FLIP_20261201_bbbbbbbb.img", data[:1 << 20])
    image("widget-wars/SHORT_20261201_cccccccc.img", data[:1 << 20], nbytes=(1 << 20) + 512)
    image("widget-wars/SPARSE_20261201_dddddddd.img", data[:65536], sparse_to=64 << 20)
    image("unassigned/NOREC_20261201_eeeeeeee.img", data[:4096], side=False)
    json.dump({"label": "GONE", "sha1": "0" * 40, "sha256": "0" * 64, "bytes": 4096}, open(f"{store}/widget-wars/GONE_20261201_ffffffff.json", "w"))
    # /proc/self/mem reads back EIO at byte 0: a read error with no real drive (its size is 0, so its record gives none)
    os.symlink("/proc/self/mem", f"{store}/widget-wars/EIO_20261201_99999999.img")
    json.dump({"label": "EIO", "sha256": "1" * 64}, open(f"{store}/widget-wars/EIO_20261201_99999999.json", "w"))
    os.makedirs(f"{store}/_browse")
    json.dump({"sha1": "2" * 40, "bytes": 1}, open(f"{store}/_browse/index.json", "w"))      # the store's own folder: not an image
    os.makedirs(f"{store}/_chd")
    raw = f"{tmp}/chd-raw.bin"
    open(raw, "wb").write(data[:1 << 20])
    json.dump({"raw": raw, "cyls": 1, "heads": 1, "secs": 1}, open(f"{store}/_chd/widgetwars.chd", "w"))
    json.dump({"raw": raw, "cyls": 1, "heads": 1, "secs": 1, "data_sha1": "3" * 40}, open(f"{store}/_chd/widgetwars-old.chd", "w"))
    with open(flip, "r+b") as f:              # one byte changed after it was read: a bad sector, as far as the sweep can tell
        f.seek(12345)
        b = f.read(1)
        f.seek(12345)
        f.write(bytes([b[0] ^ 0xFF]))

    print("the first run: everything is due")
    r = sweep()
    s = st()
    im = s["images"]
    check("it ends done, and says how many it checked and that some have a problem",
          r.returncode == 0 and s["run"]["result"] == "done" and s["run"]["checked"] == 7 and "4 with a problem" in s["run"]["why"])
    check("a good image matches, and a sparse one matches through its holes",
          im["widget-wars/GOOD_20261201_aaaaaaaa.img"]["state"] == "match" and im["widget-wars/SPARSE_20261201_dddddddd.img"]["state"] == "match")
    check("a flipped byte is a mismatch, read twice alike, with the SHA-256 it got",
          im["widget-wars/FLIP_20261201_bbbbbbbb.img"]["state"] == "mismatch" and len(im["widget-wars/FLIP_20261201_bbbbbbbb.img"]["got"]) == 64)
    check("a file shorter than its record is 'size', and isn't read",
          im["widget-wars/SHORT_20261201_cccccccc.img"]["state"] == "size" and "1,049,088" in im["widget-wars/SHORT_20261201_cccccccc.img"]["error"])
    check("an image with no sidecar has no record; a sidecar with no image is gone; the store's own _browse isn't an image",
          im["unassigned/NOREC_20261201_eeeeeeee.img"]["state"] == "no_record" and im["widget-wars/GONE_20261201_ffffffff.img"]["state"] == "gone"
          and not any(k.startswith("_") for k in im))
    eio = im["widget-wars/EIO_20261201_99999999.img"]
    check("a read error is 'unreadable', where it happened and why, once so far",
          eio["state"] == "unreadable" and eio["where"] == 0 and eio["fails"] == 1 and SW.level(eio) == "warn")
    check("CHDs: one verifies; one whose data no longer matches its header is bad, with chdman's own last line",
          s["chds"]["widgetwars.chd"]["state"] == "ok" and s["chds"]["widgetwars-old.chd"]["state"] == "bad"
          and "actual SHA1" in s["chds"]["widgetwars-old.chd"]["error"])
    check("each result keeps what it was checked against, when, and how long it took",
          im["widget-wars/GOOD_20261201_aaaaaaaa.img"]["sha256"] == hashlib.sha256(data).hexdigest()
          and isinstance(im["widget-wars/GOOD_20261201_aaaaaaaa.img"]["took"], float) and s["current"] is None)
    check("the journal gets a line per image", "widget-wars/FLIP_20261201_bbbbbbbb.img: mismatch" in r.stdout)
    check("it wrote nothing to the store", sorted(os.listdir(f"{store}/widget-wars")) == sorted(
        ["GOOD_20261201_aaaaaaaa.img", "GOOD_20261201_aaaaaaaa.json", "FLIP_20261201_bbbbbbbb.img", "FLIP_20261201_bbbbbbbb.json",
         "SHORT_20261201_cccccccc.img", "SHORT_20261201_cccccccc.json", "SPARSE_20261201_dddddddd.img", "SPARSE_20261201_dddddddd.json",
         "GONE_20261201_ffffffff.json", "EIO_20261201_99999999.img", "EIO_20261201_99999999.json"]))

    print("the next runs: only what is due")
    r = sweep()
    s = st()
    check("straight after: only the read error is tried again, and a second one is bad",
          s["run"]["checked"] == 1 and s["images"]["widget-wars/EIO_20261201_99999999.img"]["fails"] == 2
          and SW.level(s["images"]["widget-wars/EIO_20261201_99999999.img"]) == "bad")
    os.remove(f"{store}/widget-wars/EIO_20261201_99999999.img")
    os.remove(f"{store}/widget-wars/EIO_20261201_99999999.json")
    s = st()
    s["images"]["widget-wars/GOOD_20261201_aaaaaaaa.img"]["at"] -= 8 * DAY
    json.dump(s, open(f"{state}/state.json", "w"))
    r = sweep()
    s = st()
    check("a week on, that image is checked again, and nothing else; an image taken away with its record is forgotten",
          s["run"]["checked"] == 1 and s["images"]["widget-wars/GOOD_20261201_aaaaaaaa.img"]["at"] > time.time() - 60
          and "widget-wars/EIO_20261201_99999999.img" not in s["images"] and s["run"]["why"] == "1 checked, all good")
    r = sweep()
    check("nothing due: it says so", st()["run"]["why"] == "nothing was due" and st()["run"]["checked"] == 0)

    print("SWEEP NOW")
    open(f"{sspool}/now.json", "w").write('{"at": 1}')
    sweep()
    s = st()
    check("now.json in its spool: every image and CHD, due or not, and the file is gone",
          s["run"]["all"] is True and s["run"]["checked"] == 6 and not os.path.exists(f"{sspool}/now.json"))
    sweep("--all")
    check("--all from the terminal does the same", st()["run"]["all"] is True and st()["run"]["checked"] == 6)

    print("imaging comes first")
    open(f"{spool}/request.json", "w").write("{}")
    sweep("--all")
    s = st()
    check("a disk job queued: the run waits and checks nothing", s["run"]["result"] == "waiting" and s["run"]["checked"] == 0)
    os.remove(f"{spool}/request.json")
    big = f"{store}/widget-wars/BIG_20261201_12121212.img"
    with open(big, "wb") as f:
        f.truncate(1 << 30)                   # 1 GiB of holes: long enough to queue a job while it is read
    zero = hashlib.sha256()
    chunk = bytes(4 << 20)
    for _ in range(256):
        zero.update(chunk)
    json.dump({"label": "BIG", "sha256": zero.hexdigest(), "bytes": 1 << 30}, open(big[:-4] + ".json", "w"))
    p = subprocess.Popen([sys.executable, TOOL], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    t0 = time.time()
    while time.time() - t0 < 30:
        try:
            cur = st().get("current")
        except (OSError, ValueError):
            cur = None
        if cur and cur.get("image") == "widget-wars/BIG_20261201_12121212.img":
            break
        time.sleep(0.005)
    open(f"{spool}/running.json", "w").write("{}")
    out = p.communicate(timeout=60)[0]
    s = st()
    check("a disk job started mid-image: the sweep stops there, says where, and leaves that image unchecked",
          s["run"]["result"] == "waiting" and "BIG_20261201_12121212.img" in s["run"]["why"]
          and "widget-wars/BIG_20261201_12121212.img" not in s["images"] and s["current"] is None)
    os.remove(f"{spool}/running.json")
    sweep()
    check("... and checks it at the next run", st()["images"]["widget-wars/BIG_20261201_12121212.img"]["state"] == "match")

    print("the store unplugged")
    F.mount_table(store=False)
    sweep()
    check("no store: it says so and changes no result", st()["run"]["result"] == "no_store"
          and st()["images"]["widget-wars/GOOD_20261201_aaaaaaaa.img"]["state"] == "match")
    F.mount_table()

    print("the terminal")
    sweep()
    r = sweep("--status")
    check("--status: the last run, the counts, and each problem in words",
          "last run: done" in r.stdout and "BAD   widget-wars/FLIP_20261201_bbbbbbbb.img: its bytes no longer hash" in r.stdout
          and "1 with no record" in r.stdout)
    check("--status --json is the state", json.loads(sweep("--status", "--json").stdout)["run"]["result"] == "done")

    print("two reads that disagree")
    loader = importlib.machinery.SourceFileLoader("gatbox_disk_sweep", TOOL)
    spec = importlib.util.spec_from_loader("gatbox_disk_sweep", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    reads = iter(["1" * 64, "2" * 64])
    mod.hash_file = lambda path, algo, progress: next(reads)
    r = mod.check_image(store, "widget-wars/GOOD_20261201_aaaaaaaa.img", {"sha256": "0" * 64, "bytes": len(data)}, lambda d: None)
    check("two reads of one image that differ from each other: unstable (the drive or its link), not a mismatch",
          r["state"] == "unstable" and r["got"] == ["1" * 64, "2" * 64] and SW.level(r) == "bad")
    reads = iter(["1" * 64, "0" * 64])
    r = mod.check_image(store, "widget-wars/GOOD_20261201_aaaaaaaa.img", {"sha256": "0" * 64, "bytes": len(data)}, lambda d: None)
    check("a first read wrong and a second right is unstable too: a read that silently gave wrong bytes", r["state"] == "unstable")


if __name__ == "__main__":
    sys.exit(main())

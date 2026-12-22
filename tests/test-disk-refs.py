#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""REFERENCES, the test-fixture library (docs/plans/2026-12-08-sweep-and-fixtures.md): gatbox-disk's `reference` and `refcheck` and
gatboxlib/refs.py, over the fake machine of tests/fakedisk.py and tests/fake-chdman (no real drive, no real CHD).

What is checked: MARK AS REFERENCE and UNMARK change the sidecar only, keep the first time on a new note, and refuse an image with no
SHA-256; a drive that holds a reference image MATCHES it, saying how much of the drive was past it; one the game wrote to DIFFERS in a
few places, another version in many; MAME's CHD matches through its data SHA-1, for its machine and with no machine; the FOR machine
picks the references and no machine means all of them; a reference bigger than the drive, one the sweep no longer trusts, and one with
no hash are left out and said; NONE when there is nothing to check against; one read of the drive for every reference; the drive and
the store unchanged; the job mode and the terminal. Every byte and name is invented.
    python3 tests/test-disk-refs.py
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

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))
sys.path.insert(0, os.path.join(REPO, "backend"))
from fakedisk import FakeDisks, MiB  # noqa: E402

TOOL = os.path.join(REPO, "tools", "gatbox-disk")
T = tempfile.mkdtemp(prefix="gatbox-refs-test-")
F = FakeDisks(T)
passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")


def sha1(b):
    return hashlib.sha1(b).hexdigest()


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def tree(path):
    """Every file under PATH with its bytes' SHA-1: what 'unchanged' means here."""
    out = {}
    for d, _, files in os.walk(path):
        for f in files:
            p = os.path.join(d, f)
            if not os.path.islink(p):
                out[os.path.relpath(p, path)] = sha1(open(p, "rb").read())
    return out


def main():
    F.mount_table()
    store = F.store
    state = f"{T}/sweep"
    os.makedirs(state)
    raws = f"{T}/raws"
    os.makedirs(raws)
    os.makedirs(f"{store}/_chd")

    card = os.urandom(2 * MiB)                  # Widget Wars' known-good CF card
    mame = os.urandom(3 * MiB)                  # MAME's hard disk for Widget Wars
    sprock = os.urandom(1 * MiB)                # Sprocket's card
    damaged = os.urandom(1 * MiB)               # a reference the sweep found changed
    raw = f"{raws}/widgetw.raw"
    open(raw, "wb").write(mame)
    json.dump({"raw": raw, "cyls": 100, "heads": 4, "secs": 15}, open(f"{store}/_chd/widgetw.chd", "w"))
    combined = sha1(mame + b"CYLS:100,HEADS:4,SECS:15,BPS:512")
    roms = {"meta": {}, "machines": {"widget-wars": {"set": "widgetw", "versions": [
        {"name": "widgetw", "desc": "Widget Wars (v1.1)", "parent": True, "roms": [], "disks": [{"name": "widgetw", "sha1": combined}]}]}}}
    rp = f"{T}/mame-roms.json"
    json.dump(roms, open(rp, "w"))
    os.environ.update(F.env(GATBOX_MAME_ROMS=rp, GATBOX_DISK_SWEEP_STATE=state))
    loader = importlib.machinery.SourceFileLoader("gatbox_disk", TOOL)
    spec = importlib.util.spec_from_loader("gatbox_disk", loader)
    G = importlib.util.module_from_spec(spec)
    loader.exec_module(G)
    from gatboxlib import chd as C
    from gatboxlib import refs as RF

    def put(machine, label, data, side_extra=None, nohash=False):
        os.makedirs(f"{store}/{machine}", exist_ok=True)
        base = f"{store}/{machine}/{label}_20261201_{sha1(data)[:8]}"
        open(base + ".img", "wb").write(data)
        side = {"label": label, "machine": machine, "media": "cf", "bytes": len(data), "sha1": sha1(data),
                "sha256": None if nohash else sha256(data), "mame": {"state": "no_disk"}}
        side.update(side_extra or {})
        json.dump(side, open(base + ".json", "w"))
        return os.path.relpath(base + ".img", store)

    def side(rel):
        return json.load(open(f"{store}/{rel[:-4]}.json"))

    def work():
        return G.Work(None, lambda *a: None)

    ww = put("widget-wars", "CARDWW", card)
    other = put("widget-wars", "OTHERWW", os.urandom(MiB))
    sp = put("sprocket", "SPROCK", sprock)
    dm = put("widget-wars", "DAMAGED", damaged)
    nh = put("widget-wars", "NOHASH", os.urandom(4096), nohash=True)

    print("MARK AS REFERENCE and UNMARK (the sidecar only)")
    img_before = open(f"{store}/{ww}", "rb").read()
    m = G.mark_reference(ww, True, "this card ran the game", work())
    check("marked: the sidecar has the mark with its note and time; the image's bytes are as they were",
          m["note"] == "this card ran the game" and side(ww)["reference"]["at"] > 0 and open(f"{store}/{ww}", "rb").read() == img_before)
    first = side(ww)["reference"]["at"]
    G.mark_reference(ww, True, "ran 3 games, 5 cold boots", work())
    check("marked again with a new note: the note changes, the first time stays",
          side(ww)["reference"]["note"] == "ran 3 games, 5 cold boots" and side(ww)["reference"]["at"] == first
          and side(ww)["reference"].get("edited"))
    G.mark_reference(other, True, "", work())
    G.mark_reference(other, False, "", work())
    check("unmarked: the mark is gone, nothing else in the sidecar changed", "reference" not in side(other) and side(other)["label"] == "OTHERWW")
    check("unmarking one that isn't a reference says so", G.mark_reference(other, False, "", work()) is None)
    try:
        G.mark_reference(nh, True, "", work())
        got = None
    except G.Stop as e:
        got = e.what
    check("an image with no SHA-256 in its record can't be a reference, said why", got and "no SHA-256" in got and "reference" not in side(nh))
    G.mark_reference(sp, True, "Sprocket's good card", work())
    G.mark_reference(dm, True, "", work())
    json.dump({"images": {dm: {"sha256": sha256(damaged), "bytes": len(damaged), "state": "mismatch", "at": 1}}},
              open(f"{state}/state.json", "w"))

    print("the references a drive is checked against")
    refs = G.reference_list(os.path.realpath(store), "widget-wars", C.mame_disks(roms, "widget-wars"))
    check("for widget-wars: its marked images and its MAME CHD, not another machine's and not an unmarked one",
          sorted(r["key"] for r in refs) == sorted([ww, dm, "widgetw.chd"]))
    every = G.reference_list(os.path.realpath(store), "unassigned", None)
    check("for no machine: every reference, the CHD named from the installed checklist",
          sorted(r["key"] for r in every) == sorted([ww, dm, sp, "widgetw.chd"])
          and next(r for r in every if r["kind"] == "chd")["set"] == "widgetw")
    use, skipped = RF.pick(every, 4 * MiB, json.load(open(f"{state}/state.json")))
    check("one the sweep found changed is left out, saying why; the rest are used",
          [r["key"] for r, _ in skipped] == [dm] and "didn't pass" in skipped[0][1] and "no longer hash" in skipped[0][1]
          and sorted(r["key"] for r in use) == sorted([ww, sp, "widgetw.chd"]))
    use, skipped = RF.pick(every, (3 * MiB) // 2, {})
    check("a reference bigger than the drive is left out with both sizes", any(r["key"] == ww and "bigger than this drive" in why
                                                                              for r, why in skipped))

    def drive(data, nbytes=4 * MiB, name="sdb"):
        F.usb_disk(name, nbytes, "WIDGET", "CF READER", port=3, data=data, devnum="8:16")
        return name

    def refcheck(device, machine, disks="auto"):
        if disks == "auto":
            disks = C.mame_disks(roms, machine) if machine != "unassigned" else None
        return G.refcheck(device, machine, disks, work())

    print("CHECK AGAINST THE REFERENCES")
    store_before = tree(store)
    d = drive(card)
    dev_before = sha1(open(f"{F.dev}/sdb", "rb").read())
    r = refcheck(d, "widget-wars")
    check("a drive holding the reference card: MATCH, naming it, and how much of the drive was past it",
          r["state"] == "match" and r["ref"]["key"] == ww and r["unread"] == 2 * MiB and "MATCHES CARDWW (widget-wars)" in r["why"]
          and "weren't read" in r["why"])
    check("... every reference was tried, and the one the sweep distrusts is said, not used",
          {t["key"] for t in r["tried"]} == {ww, "widgetw.chd"} and [k["key"] for k in r["skipped"]] == [dm])
    check("... the drive and the store are as they were", sha1(open(f"{F.dev}/sdb", "rb").read()) == dev_before and tree(store) == store_before)
    calls = []
    real_bh = G.boundary_hashes

    def counting(path, sizes, **kw):
        calls.append(sorted(set(sizes)))
        return real_bh(path, sizes, **kw)
    G.boundary_hashes = counting
    refcheck(d, "unassigned")
    G.boundary_hashes = real_bh
    check("one read of the drive for every reference, as far as the biggest one", calls == [[1 * MiB, 2 * MiB, 3 * MiB]])

    worn = bytearray(card)
    for off in (1000, 1001, 700000):
        worn[off] ^= 0x5A                        # the game's audits and settings
    drive(bytes(worn))
    r = refcheck("sdb", "widget-wars")
    check("a card the game has written to: DIFFERS from the reference, in 2 places (3 bytes), 'written'",
          r["state"] == "differs" and r["ref"]["key"] == ww and r["bytes"] == 3 and r["places"] == 2 and r["verdict"] == "written"
          and "Most likely this version" in r["why"])
    drive(os.urandom(2 * MiB))
    r = refcheck("sdb", "widget-wars")
    check("another card entirely: DIFFERS, 'other'", r["state"] == "differs" and r["verdict"] == "other" and "another version" in r["why"].lower())

    drive(mame + bytes(MiB))
    r = refcheck("sdb", "widget-wars")
    check("a drive holding MAME's disk: MATCH through the CHD's data SHA-1, naming the set", r["state"] == "match"
          and r["ref"]["kind"] == "chd" and "MAME's widgetw (widgetw)" in r["why"])
    r = refcheck("sdb", "unassigned")
    check("... and with no machine picked (every reference)", r["state"] == "match" and r["ref"]["key"] == "widgetw.chd")
    r = refcheck("sdb", "sprocket")
    check("for sprocket (no MAME disk): DIFFERS from its card", r["state"] == "differs" and r["ref"]["key"] == sp)

    drive(damaged)
    r = refcheck("sdb", "widget-wars")
    check("a drive holding the bytes of the reference the sweep distrusts is never reported as matching it",
          r["state"] != "match" and dm in [k["key"] for k in r["skipped"]])
    r = refcheck("sdb", "gizmo-racer", disks={})
    check("a machine with no references: NONE, said as such", r["state"] == "none" and "NO REFERENCE for gizmo-racer" in r["why"])
    drive(card[:MiB], nbytes=MiB // 2)
    r = refcheck("sdb", "widget-wars")
    check("a drive too small for every reference: NONE, with why each was left out",
          r["state"] == "none" and all("bigger than this drive" in k["why"] or "didn't pass" in k["why"] for k in r["skipped"]))
    drive(card)
    try:
        G.refcheck("sdb", "widget-wars", {}, work(), expect={"model": "ANOTHER", "serial": "X", "bytes": 1})
        got = None
    except G.Stop as e:
        got = e.what
    check("a drive that isn't the one picked is refused", got and "different drive" in got)

    print("the disk job (as gatbox-web queues it) and the terminal")
    spool = f"{T}/spool"
    os.makedirs(spool)
    env = F.env(GATBOX_MAME_ROMS=rp, GATBOX_DISK_SWEEP_STATE=state)

    def job(req):
        json.dump(req, open(f"{spool}/request.json", "w"))
        subprocess.run([sys.executable, TOOL, "--job", f"{spool}/request.json", "--status", f"{spool}/status.json"], env=env,
                       capture_output=True, timeout=60, check=False)
        return json.load(open(f"{spool}/status.json"))

    ident = next(x for x in G.disks() if x["name"] == "sdb")["identity"]
    st = job({"op": "refcheck", "id": "r1", "device": "sdb", "identity": ident, "machine": "widget-wars",
              "disks": C.mame_disks(roms, "widget-wars")})
    check("op refcheck: done, with the answer in the status", st["state"] == "done" and st["refcheck"]["state"] == "match"
          and st["op"] == "refcheck" and not os.path.exists(f"{spool}/running.json"))
    st = job({"op": "reference", "id": "r2", "image": os.path.join(store, other), "mark": True, "note": "spare, ran the game"})
    check("op reference: marked, and the status says so", st["state"] == "done" and st["reference"]["note"] == "spare, ran the game"
          and side(other)["reference"]["note"] == "spare, ran the game")
    st = job({"op": "reference", "id": "r3", "image": os.path.join(store, other), "mark": False})
    check("op reference with mark false: unmarked", st["state"] == "done" and st["reference"] is None and "reference" not in side(other))
    r = subprocess.run([sys.executable, TOOL, "refcheck", "-d", "sdb", "-m", "widget-wars"], env=env, capture_output=True, text=True, timeout=60)
    check("gatbox-disk refcheck from the terminal: MATCH, and what was left out", r.returncode == 0 and "REFERENCES: MATCH" in r.stdout
          and "left out: DAMAGED" in r.stdout)
    r = subprocess.run([sys.executable, TOOL, "reference", "-i", other, "--note", "bench spare"], env=env, capture_output=True, text=True, timeout=60)
    check("gatbox-disk reference from the terminal", r.returncode == 0 and side(other)["reference"]["note"] == "bench spare")

    print("refs.py on its own")
    a = {"kind": "image", "key": "a.img", "bytes": 10, "sha256": "x"}
    b = {"kind": "image", "key": "b.img", "bytes": 20, "sha256": "y"}
    check("nearest: the drive's own size first, else the biggest that fits", RF.nearest([a, b], 20) is b and RF.nearest([a, b], 15) is a
          and RF.nearest([a], 5) is None)
    check("a CHD chdman can't read is distrusted with chdman's words", RF.distrust({"kind": "chd", "key": "x.chd", "error": "bad header"}, {})
          == "chdman can't read it: bad header")
    check("a reference the sweep hasn't checked yet is trusted", RF.distrust(a, {}) is None)


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(T, ignore_errors=True)
    print(f"disk references: {passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)

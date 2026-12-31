#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""M7: gatbox-dump against stand-ins for minipro and MAME (tests/fake-minipro, tests/fake-mame): no programmer, no
chip, temp dirs only. Every rule from the spec: exact part names (search, refusal), label rules, pin check (ok /
not supported / bad), two reads compared (flaky = stop), chip-ID mismatch (stop with minipro's suggestion; only
--ignore-id passes -y), blank all-FF / all-00, the non-JEDEC 27C1000 confirmation, MATCH / NO MATCH, the archive
(sidecar, never overwrite, same SHA-1 = already archived), --json. Plus one real `mame -romident` run on random
bytes (NO MATCH), when MAME is installed. The IC17 rules (2026-12-16): SHA-256, the T48 firmware pin, the minipro
option allowlist, burn profiles (the write allowlist), the expected image, the preimage, byte order, run folders and
their events, read-only archive files.
    python3 tests/test-dump.py
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMP = os.path.join(REPO, "tools/gatbox-dump")
T = tempfile.mkdtemp(prefix="gatbox-dump-test-")
passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")


def dump(*args, **env):
    e = dict(os.environ, GATBOX_MINIPRO=os.path.join(REPO, "tests/fake-minipro"), GATBOX_MAME=os.path.join(REPO, "tests/fake-mame"),
             GATBOX_ROMS=f"{T}/roms", GATBOX_API="http://127.0.0.1:9", FAKE_ROM=f"{T}/rom.bin", FAKE_COUNTER=f"{T}/count",
             GATBOX_BURN_PROFILES=f"{T}/profiles.json")
    e.update({k: str(v) for k, v in env.items()})
    if os.path.exists(f"{T}/count"):
        os.remove(f"{T}/count")
    r = subprocess.run(["python3", DUMP] + list(args), capture_output=True, text=True, env=e, timeout=60)
    return r.returncode, r.stdout + r.stderr


def set_profiles(path=None, **ps):
    """The burn profiles a test runs with: id = (part, the image it expects[, fields that differ]). Complete by
    default: the package from the part name, adapter none, bytes as read, the image's SHA-256 expected."""
    out = {}
    for pid, spec in ps.items():
        part, data = spec[0], spec[1]
        out[pid] = dict({"part": part, "package": part.partition("@")[2], "adapter": "none", "byte_order": "as-read",
                         "expect": {"sha256": hashlib.sha256(data).hexdigest()}}, **(spec[2] if len(spec) > 2 else {}))
    json.dump({"profiles": out}, open(path or f"{T}/profiles.json", "w"))


def files(machine):
    d = f"{T}/roms/{machine}"
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def main():
    rom = os.urandom(262144)
    open(f"{T}/rom.bin", "wb").write(rom)
    sha = hashlib.sha1(rom).hexdigest()
    open(f"{T}/ff.bin", "wb").write(b"\xff" * 65536)
    open(f"{T}/00.bin", "wb").write(b"\x00" * 65536)

    print("part names:")
    code, out = dump("--search", "27C020")
    check("--search lists every 27C020 variant", code == 0 and {"27C020@DIP32", "TMS27C020@DIP32", "AM27C020@DIP32",
          "TMS27C020@TSOP32", "TMS27C020@PLCC32"} <= set(out.split()))
    code, out = dump("-p", "27C999@DIP32", "-l", "X")
    check("an unknown part is refused", code == 2 and "isn't a T48 part name" in out)
    code, out = dump("-p", "27C02", "-l", "X")
    check("... with the near names listed", code == 2 and "TMS27C020@DIP32" in out)
    code, out = dump("-p", "27C020@DIP32", "-l", "bad label")
    check("a label with a space is refused", code == 2 and "label:" in out)

    print("a good read:")
    code, out = dump("-p", "27C020@DIP32", "-l", "EPR-15781C", "-m", "sonic-test", FAKE_MAME_MATCH="epr-15781c.ic18 sonic SegaSonic The Hedgehog (Japan, rev. C)")
    check("MATCH printed with set/rom", code == 0 and "MATCH: sonic/epr-15781c.ic18 (SegaSonic The Hedgehog (Japan, rev. C))" in out)
    check("archived as <label>_<sha1:8>.bin + .json", files("sonic-test") == [f"EPR-15781C_{sha[:8]}.bin", f"EPR-15781C_{sha[:8]}.json"])
    side = json.load(open(f"{T}/roms/sonic-test/EPR-15781C_{sha[:8]}.json"))
    check("the archived bytes are the chip's", open(f"{T}/roms/sonic-test/EPR-15781C_{sha[:8]}.bin", "rb").read() == rom)
    check("sidecar: part, size, sha1, crc32, reads, pin/id checks, programmer",
          side["part"] == "27C020@DIP32" and side["size"] == 262144 and side["sha1"] == sha and len(side["crc32"]) == 8
          and side["reads_compared"] == 2 and side["identical"] and side["pin_check"] == "ok" and side["id_check"] == "ok"
          and side["programmer"]["minipro"] == "0.7.4" and side["romident"]["matches"][0]["set"] == "sonic")
    check("no gatbox-web: machine from -m, clock 'unknown'", side["machine"] == "sonic-test" and side["clock"] == "unknown")
    code, out = dump("-p", "27C020@DIP32", "-l", "AGAIN", "-m", "sonic-test")
    check("the same chip again: already archived, nothing new", code == 0 and "already archived" in out and len(files("sonic-test")) == 2)
    code, out = dump("-p", "27C020@DIP32", "-l", "NOMAME", "-m", "m0", GATBOX_MAME=f"{T}/no-such-mame")
    side0 = f"{T}/roms/m0/NOMAME_{sha[:8]}.json"
    check("MAME missing: archived anyway, identification null + the error",
          code == 0 and "MAME couldn't run" in out and json.load(open(side0))["romident"]["match"] is None)
    code, out = dump("-p", "27C020@DIP32", "-l", "NOMAME", "-m", "m0", FAKE_MAME_MATCH="epr-15781c.ic18 sonic SegaSonic")
    s0 = json.load(open(side0))
    check("the same chip again with MAME: the sidecar gets the MATCH (the .bin untouched)",
          code == 0 and "identified now" in out and s0["romident"]["match"] and "identified" in s0 and len(files("m0")) == 2
          and open(f"{T}/roms/m0/NOMAME_{sha[:8]}.bin", "rb").read() == rom)
    code, out = dump("-p", "27C020@DIP32", "-l", "X1", FAKE_MAME_MATCH="")
    check("no -m and no gatbox-web: 'unassigned', NO MATCH", code == 0 and "NO MATCH" in out and len(files("unassigned")) == 2)

    print("what stops a dump:")
    code, out = dump("-p", "27C020@DIP32", "-l", "FLAKY", "-m", "m1", FAKE_FLAKY=1)
    check("the two reads differ: STOPPED, reseat, nothing archived",
          code == 2 and "the two reads differ (1 bytes)" in out and "reseat" in out and files("m1") == [])
    code, out = dump("-p", "27C020@DIP32", "-l", "ID", "-m", "m2", FAKE_ID="mismatch")
    check("chip ID mismatch: STOPPED with minipro's message and its suggestion",
          code == 2 and "Invalid Chip ID: expected 0x8934, got 0x9732" in out and "-p TMS27C020@DIP32" in out and files("m2") == [])
    code, out = dump("-p", "27C020@DIP32", "-l", "ID", "-m", "m2", "--ignore-id", FAKE_ID="mismatch")
    side = json.load(open(f"{T}/roms/m2/" + [f for f in files("m2") if f.endswith(".json")][0]))
    check("--ignore-id reads (-y) and the sidecar says so", code == 0 and side["id_check"].startswith("ignored (--ignore-id)"))
    code, out = dump("-p", "TMS27C020@TSOP32", "-l", "PKG", "-m", "m2b", FAKE_ID="unknown")
    check("a TSOP pick for a DIP chip (0xFEFF, unknown): the adapter note, and the DIP version to use",
          code == 2 and "got 0xFEFF (unknown)" in out and "needs a socket adapter" in out
          and "-p TMS27C020@DIP32" in out and "--ignore-id" not in out and files("m2b") == [])
    code, out = dump("-p", "OLD2716", "-l", "NOID", "-m", "m2b", FAKE_ID="unknown")
    check("no known ID from a DIP part: check the seating; --ignore-id only for a part with no ID",
          code == 2 and "seated" in out and "--ignore-id" in out and files("m2b") == [])
    code, out = dump("-p", "27C020@DIP32", "-l", "PIN", "-m", "m3", FAKE_PIN="bad")
    check("bad pin contact: STOPPED before reading", code == 2 and "pin check" in out and "reseat" in out and files("m3") == [])
    code, out = dump("-p", "27C020@DIP32", "-l", "PIN", "-m", "m3", FAKE_PIN="unsupported")
    side = json.load(open(f"{T}/roms/m3/" + [f for f in files("m3") if f.endswith(".json")][0]))
    check("pin test not supported for the part: carries on, noted", code == 0 and side["pin_check"] == "not supported for this part")
    code, out = dump("-p", "27C020@DIP32", "-l", "BLANK", "-m", "m4", FAKE_ROM=f"{T}/ff.bin")
    check("all 0xFF: STOPPED (blank, or no contact), not archived", code == 2 and "all 0xFF" in out and files("m4") == [])
    code, out = dump("-p", "27C020@DIP32", "-l", "ZERO", "-m", "m4", FAKE_ROM=f"{T}/00.bin")
    check("all 0x00: STOPPED", code == 2 and "all 0x00" in out and files("m4") == [])
    code, out = dump("-p", "27C020@DIP32", "-l", "BLANK", "-m", "m4", "--keep-blank", FAKE_ROM=f"{T}/ff.bin")
    check("--keep-blank archives it, marked blank", code == 0 and json.load(open(f"{T}/roms/m4/" + [f for f in files("m4") if f.endswith(".json")][0]))["blank"].startswith("all 0xFF"))
    code, out = dump("-p", "27C1000@DIP32", "-l", "NJ", "-m", "m5")
    check("27C1000: non-JEDEC warning, needs --yes", code == 2 and "non-JEDEC" in out and "--yes" in out and files("m5") == [])
    code, out = dump("-p", "27C1000@DIP32", "-l", "NJ", "-m", "m5", "--yes")
    check("... and reads with --yes", code == 0 and len(files("m5")) == 2)
    code, out = dump("-p", "27C020@DIP32", "-l", "NOCHIP", "-m", "m6", FAKE_ROM=f"{T}/missing.bin")
    check("a failed read: STOPPED, minipro's words shown", code == 2 and "read 1 failed" in out and "IO error" in out)
    os.makedirs(f"{T}/roms/m7")
    open(f"{T}/roms/m7/TAKEN_{sha[:8]}.bin", "wb").write(b"something else")
    code, out = dump("-p", "27C020@DIP32", "-l", "TAKEN", "-m", "m7")
    check("never overwrites: a different file with that name stops it",
          code == 2 and "already exists" in out and open(f"{T}/roms/m7/TAKEN_{sha[:8]}.bin", "rb").read() == b"something else")

    print("--json:")
    code, out = dump("-p", "27C020@DIP32", "-l", "J", "-m", "m8", "--json")
    j = json.loads(out.strip().splitlines()[-1])
    check("one JSON object: state done, steps, archived path", code == 0 and j["state"] == "done" and j["archived"]["new"]
          and [s["step"] for s in j["steps"]][:3] == ["pin check", "read 1 of 2", "read 2 of 2"])
    code, out = dump("-p", "27C020@DIP32", "-l", "J", "-m", "m9", "--json", FAKE_FLAKY=1)
    j = json.loads(out.strip().splitlines()[-1])
    check("... and for a stop: state stopped, error, hint", code == 2 and j["state"] == "stopped" and "differ" in j["error"] and j["hint"])

    burn_cli()

    print("job mode (gatbox-dump.service):")
    sp = f"{T}/spool"
    os.makedirs(sp)
    json.dump({"id": "j1", "part": "TMS27C020@DIP32", "label": "JOB-1", "machine": "m10"}, open(f"{sp}/request.json", "w"))
    code, out = dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json", FAKE_MAME_MATCH="epr-x.ic1 sonic SegaSonic")
    st = json.load(open(f"{sp}/status.json"))
    check("the request is claimed and gone; status done, MATCH, archived",
          code == 0 and not os.path.exists(f"{sp}/request.json") and not os.path.exists(f"{sp}/running.json")
          and st["state"] == "done" and st["romident"]["match"] and st["job"] == "j1" and len(files("m10")) == 2)
    side = lambda label: json.load(open(__import__("glob").glob(f"{T}/roms/m10/{label}_*.json")[0]))
    check("a dump made for no order has no order in its sidecar", "order" not in side("JOB-1"))
    open(f"{T}/rom2.bin", "wb").write(os.urandom(262144))                          # a different chip: a new dump
    json.dump({"id": "j1b", "part": "TMS27C020@DIP32", "label": "JOB-ORD", "machine": "m10", "order": 412},
              open(f"{sp}/request.json", "w"))
    code, out = dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json", FAKE_ROM=f"{T}/rom2.bin",
                     FAKE_MAME_MATCH="epr-x.ic1 sonic SegaSonic")
    check("a dump made for an order carries it into its sidecar (the hub lists it on that order)",
          code == 0 and json.load(open(f"{sp}/status.json"))["state"] == "done" and side("JOB-ORD")["order"] == 412)
    json.dump({"id": "j1c", "part": "TMS27C020@DIP32", "label": "JOB-AGAIN", "machine": "m10", "order": 413},
              open(f"{sp}/request.json", "w"))
    code, out = dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json", FAKE_ROM=f"{T}/rom2.bin",
                     FAKE_MAME_MATCH="epr-x.ic1 sonic SegaSonic")
    st = json.load(open(f"{sp}/status.json"))
    check("the same chip read again for another order says it can't be linked, and the archive is untouched",
          st["state"] == "done" and st["archived"]["new"] is False and "not linked to order #413" in str(st["steps"])
          and side("JOB-ORD")["order"] == 412 and not __import__("glob").glob(f"{T}/roms/m10/JOB-AGAIN_*"))
    for n, bad in enumerate(("412", True, 0, -3, 4.5)):
        json.dump({"id": f"j1x{n}", "part": "TMS27C020@DIP32", "label": f"JOB-X{n}", "machine": "m10", "order": bad},
                  open(f"{sp}/request.json", "w"))
        open(f"{T}/rom-x{n}.bin", "wb").write(os.urandom(262144))
        dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json", FAKE_ROM=f"{T}/rom-x{n}.bin",
             FAKE_MAME_MATCH="epr-x.ic1 sonic SegaSonic")
    check("an order that isn't a positive whole number is never written into a sidecar",
          all("order" not in side(f"JOB-X{n}") for n in range(5)))
    json.dump({"id": "j2", "part": "27C020@DIP32", "label": "JOB-2", "machine": "m10"}, open(f"{sp}/request.json", "w"))
    code, out = dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json", FAKE_ID="mismatch")
    st = json.load(open(f"{sp}/status.json"))
    check("a stop is a result (exit 0): state stopped, error, the suggested part",
          code == 0 and st["state"] == "stopped" and "Invalid Chip ID" in st["error"] and "TMS27C020@DIP32" in st["hint"])
    json.dump({"id": "j3", "part": "27C020@DIP32", "label": "../x", "machine": "m10"}, open(f"{sp}/request.json", "w"))
    code, out = dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json")
    check("a bad request (label) never reaches the programmer", code == 0 and json.load(open(f"{sp}/status.json"))["state"] == "stopped")
    code, out = dump("--job", f"{sp}/request.json")
    check("no request: nothing to do", code == 0)
    burn_jobs(sp)
    ic17(sp)

    web_side()

    print("data/eproms.json vs the real minipro:")
    if shutil.which("minipro"):
        real = subprocess.run(["minipro", "-q", "T48", "-l"], capture_output=True, text=True, timeout=60).stdout.split()
        fams = json.load(open(os.path.join(REPO, "data/eproms.json")))["families"]
        empty = [t for f in fams for t in f["search"]
                 if not any(t.lower() in n.lower() and ("@" not in n or "@DIP" in n.upper()) for n in real)]
        check(f"every family's search terms match DIP parts ({sum(len(f['search']) for f in fams)} terms)", empty == [])
    else:
        print("  skip  (minipro not installed)")

    print("real MAME:")
    if shutil.which("mame"):
        sys.path.insert(0, os.path.join(REPO, "tools"))
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("gdump", DUMP)
        spec = importlib.util.spec_from_loader("gdump", loader)
        mod = importlib.util.module_from_spec(spec)
        os.environ["GATBOX_MAME"] = "mame"
        loader.exec_module(mod)
        r = mod.romident(os.urandom(4096))
        check("mame -romident on random bytes: NO MATCH, parsed", r == {"match": False, "matches": []})
    else:
        print("  skip  (mame not installed)")
    print(f"dump: {passed} passed, {failed} failed")


def burn(*args, inp="", **env):
    """gatbox-dump --burn against the fake chip (FAKE_CHIP), the part name typed on stdin."""
    e = dict(os.environ, GATBOX_MINIPRO=os.path.join(REPO, "tests/fake-minipro"), GATBOX_MAME=os.path.join(REPO, "tests/fake-mame"),
             GATBOX_ROMS=f"{T}/roms", GATBOX_API="http://127.0.0.1:9", FAKE_CHIP=f"{T}/chip.bin", FAKE_COUNTER=f"{T}/count",
             GATBOX_BURN_PROFILES=f"{T}/profiles.json")
    e.update({k: str(v) for k, v in env.items()})
    if os.path.exists(f"{T}/count"):
        os.remove(f"{T}/count")
    r = subprocess.run(["python3", DUMP] + list(args), capture_output=True, text=True, env=e, timeout=60, input=inp)
    return r.returncode, r.stdout + r.stderr


def burns():
    p = f"{T}/roms/burns.jsonl"
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def burn_cli():
    """Burning a chip from the terminal: every stop leaves the chip as it was; the part name is typed to confirm."""
    print("burn (CLI):")
    img = os.urandom(262144)
    open(f"{T}/img.bin", "wb").write(img)
    open(f"{T}/small.bin", "wb").write(os.urandom(131072))
    blank = b"\xff" * 262144
    img1m, img4 = os.urandom(131072), os.urandom(524288)
    set_profiles(p020=("27C020@DIP32", img), p1000=("27C1000@DIP32", img1m), p4096=("AM27C4096@DIP40", img4))

    def chip(data=blank):
        open(f"{T}/chip.bin", "wb").write(data)

    def chip_now():
        return open(f"{T}/chip.bin", "rb").read()

    chip()
    code, out = burn("--burn", f"{T}/small.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n")
    check("an image the wrong size for the part: stopped before the chip is touched",
          code == 2 and "131,072 bytes" in out and "262,144" in out and chip_now() == blank)
    chip(img)
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n")
    check("a chip that isn't blank: stopped (UV-erase it first), chip unchanged",
          code == 2 and "not blank" in out and "UV" in out and chip_now() == img)
    chip()
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C010@DIP32\n")
    check("the part name mistyped at the prompt: nothing written",
          code == 2 and "not burned" in out and chip_now() == blank)
    check("... logged with the terminal's go-ahead not given and nothing written (WRITES)",
          burns()[-1]["armed"] == {"by": "terminal", "typed": False} and burns()[-1]["written"] is False)
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", "-m", "sonic-test", inp="27C020@DIP32\n")
    check("a good burn: blank check, write, minipro's verify, 2 read-backs = the image: VERIFIED",
          code == 0 and "VERIFIED" in out and chip_now() == img)
    last = burns()[-1]
    check("... logged in burns.jsonl: image, its SHA-1, part, VPP, verified",
          last["state"] == "verified" and last["sha1"] == hashlib.sha1(img).hexdigest() and last["part"] == "27C020@DIP32"
          and last["image"] == f"{T}/img.bin" and last["vpp"] == "12.5V" and last["machine"] == "sonic-test")
    check("... with how it was let go (the part name typed) and that the chip was written",
          last["armed"] == {"by": "terminal", "typed": True} and last["written"] is True)
    chip()
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n", FAKE_WRITE_FAIL=1)
    check("minipro's verify fails after the write: FAILED, with its address, logged",
          code == 2 and "Verification failed" in out and burns()[-1]["state"] == "stopped" and burns()[-1]["written"] is True)
    chip()
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n", FAKE_FLAKY=1)
    check("the read-backs disagree: FAILED (reseat and read it again)", code == 2 and "read-back" in out and "VERIFIED" not in out)
    chip()
    open(f"{T}/img1m.bin", "wb").write(img1m)
    code, out = burn("--burn", f"{T}/img1m.bin", "-p", "27C1000@DIP32", inp="27C1000@DIP32\n")
    check("a non-JEDEC part needs --yes: stopped, nothing written", code == 2 and "non-JEDEC" in out and chip_now() == blank)
    chip()
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n", FAKE_ID="mismatch")
    check("a chip-ID complaint: stopped with minipro's suggestion, nothing written",
          code == 2 and "TMS27C020@DIP32" in out and chip_now() == blank)
    code, out = burn("--burn", f"{T}/nope.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n")
    check("an image that isn't there: refused", code == 2 and "nope.bin" in out)
    # a 16-bit part: minipro 0.7.4 gives its size in words ("Memory: 262144 Words" = 524,288 bytes, read off this Pi)
    wide = dict(FAKE_PARTS="27C020@DIP32,AM27C4096@DIP40,ATF16V8B", FAKE_ORG="AM27C4096@DIP40=Words,ATF16V8B=Bits",
                FAKE_SIZES="27C020@DIP32=262144,AM27C4096@DIP40=524288,ATF16V8B=2194")
    open(f"{T}/img4m.bin", "wb").write(img4)
    chip(b"\xff" * 524288)
    code, out = burn("--burn", f"{T}/img4m.bin", "-p", "AM27C4096@DIP40", inp="AM27C4096@DIP40\n", **wide)
    check("a 16-bit part (minipro: 'Memory: 262144 Words'): words x 2 = the image's 524,288 bytes, VERIFIED",
          code == 0 and "VERIFIED" in out and chip_now() == img4)
    chip()
    code, out = burn("--burn", f"{T}/img.bin", "-p", "ATF16V8B", inp="ATF16V8B\n", **wide)
    check("a part minipro sizes in bits (a PLD, not an EPROM): refused, nothing written",
          code == 2 and "bits" in out.lower() and "EPROM" in out and chip_now() == blank)
    # anything unexpected once the write has started still ends as a logged stop that says the chip was written
    chip()
    n0 = len(burns())
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n", FAKE_WRITE_JUNK=1)
    check("an unexpected error after the write starts: STOPPED (no traceback), the chip was written, logged",
          code == 2 and "STOPPED" in out and "Traceback" not in out and "written" in out
          and len(burns()) == n0 + 1 and burns()[-1]["state"] == "stopped")
    # the burn log can't be written: the result still stands
    log = f"{T}/roms/burns.jsonl"
    os.rename(log, log + ".keep")
    os.makedirs(log)
    chip()
    code, out = burn("--burn", f"{T}/img.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n")
    check("the burn log can't be written: still VERIFIED, and it says the log wasn't written",
          code == 0 and "VERIFIED" in out and "Traceback" not in out and "log" in out.lower() and chip_now() == img)
    os.rmdir(log)
    os.rename(log + ".keep", log)


def burn_jobs(sp):
    """The dashboard's BLANK CHECK and BURN, as gatbox-dump.service runs them: op blank / op burn requests."""
    import time
    print("burn jobs (gatbox-dump.service):")
    os.makedirs(f"{T}/roms/_images", exist_ok=True)
    img = os.urandom(262144)
    open(f"{T}/roms/_images/diag.bin", "wb").write(img)
    image, blank = f"{T}/roms/_images/diag.bin", b"\xff" * 262144
    set_profiles(diag=("27C020@DIP32", img))

    def job(req, **env):
        json.dump(req, open(f"{sp}/request.json", "w"))
        code, _ = burn("--job", f"{sp}/request.json", "--status", f"{sp}/status.json", **env)
        return code, json.load(open(f"{sp}/status.json"))

    def chip(data=blank):
        open(f"{T}/chip.bin", "wb").write(data)

    chip()
    code, st = job({"id": "b1", "op": "blank", "image": image, "part": "27C020@DIP32", "machine": "m10"})
    check("op blank on a blank chip: done, blank_ok, with the image's SHA-1 and the part",
          code == 0 and st["op"] == "blank" and st["state"] == "done" and st["blank_ok"] is True
          and st["sha1"] == hashlib.sha1(img).hexdigest() and st["part"] == "27C020@DIP32" and st["image"] == image
          and not os.path.exists(f"{sp}/request.json"))
    chip(img)
    code, st = job({"id": "b2", "op": "blank", "image": image, "part": "27C020@DIP32"})
    check("op blank on a programmed chip: stopped, blank_ok false", st["state"] == "stopped" and st["blank_ok"] is False)
    chip()
    code, st = job({"id": "b3", "op": "burn", "image": image, "part": "27C020@DIP32"})
    check("op burn with no arm: stopped, nothing written", st["state"] == "stopped" and "arm" in st["error"]
          and open(f"{T}/chip.bin", "rb").read() == blank)
    now = time.time()
    code, st = job({"id": "b4", "op": "burn", "image": image, "part": "27C020@DIP32",
                    "armed": {"by": "screen", "at": now - 60, "until": now - 30}})
    check("op burn with an expired arm: stopped, nothing written", st["state"] == "stopped" and "expired" in st["error"]
          and open(f"{T}/chip.bin", "rb").read() == blank)
    code, st = job({"id": "b5", "op": "burn", "image": f"{T}/img.bin", "part": "27C020@DIP32",
                    "armed": {"by": "screen", "at": now, "until": now + 30}})
    check("op burn with an image outside the archive: stopped, nothing written", st["state"] == "stopped"
          and "archive" in st["error"] and open(f"{T}/chip.bin", "rb").read() == blank)
    code, st = job({"id": "b6", "op": "burn", "image": image, "part": "27C020@DIP32", "machine": "m10",
                    "armed": {"by": "screen", "at": now, "until": now + 30}})
    check("op burn, armed: done, verified; the chip holds the image", code == 0 and st["op"] == "burn" and st["state"] == "done"
          and st["verified"] is True and open(f"{T}/chip.bin", "rb").read() == img)
    check("... logged with who armed it", burns()[-1]["state"] == "verified" and burns()[-1]["armed"]["by"] == "screen"
          and burns()[-1]["machine"] == "m10")
    check("... and the request is used up (claimed once)", not os.path.exists(f"{sp}/request.json")
          and not os.path.exists(f"{sp}/running.json"))
    check("a burn made for no order has no order in its log line", "order" not in burns()[-1])
    chip()
    now = time.time()
    code, st = job({"id": "b6o", "op": "burn", "image": image, "part": "27C020@DIP32", "machine": "m10", "order": 7,
                    "armed": {"by": "screen", "at": now, "until": now + 30}})
    check("a burn made for an order carries it into its log line", st["state"] == "done" and burns()[-1]["order"] == 7)
    chip()
    now = time.time()
    code, st = job({"id": "b7", "op": "burn", "image": image, "part": "27C020@DIP32",
                    "armed": {"by": "screen", "at": now, "until": now + 30}}, FAKE_FLAKY=1)
    check("a stop after the write (the read-backs disagree): the status says the chip was written",
          st["state"] == "stopped" and st.get("written") is True)
    log = f"{T}/roms/burns.jsonl"
    os.rename(log, log + ".keep")
    os.makedirs(log)
    code, st = job({"id": "b8", "op": "burn", "image": image, "part": "27C020@DIP32",
                    "armed": {"by": "screen", "at": now - 60, "until": now - 30}})
    check("the burn log can't be written: the job still ends with its result, the log's error beside it; not written",
          code == 0 and st["state"] == "stopped" and "expired" in st["error"] and st.get("log_error")
          and not st.get("written"))
    os.rmdir(log)
    os.rename(log + ".keep", log)


def swap16(b):
    x = bytearray(b)
    x[0::2], x[1::2] = b[1::2], b[0::2]
    return bytes(x)


def load_dump_module(**env):
    """tools/gatbox-dump as a module (it reads its environment when it loads)."""
    import importlib.machinery
    import importlib.util
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        loader = importlib.machinery.SourceFileLoader("gdump_ic17", DUMP)
        spec = importlib.util.spec_from_loader("gdump_ic17", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def ic17(sp):
    """The SegaSonic IC17 rules (2026-12-16, the owner): SHA-256 everywhere, the T48's firmware pinned to 00.1.32, only
    the minipro options gatbox-dump needs, a burn profile per part (the write allowlist) with the image it expects (a
    mismatch refused), the chip's own read before the write all 0xFF, byte order from MAME, a run folder for every job
    (stopped ones too) with the bench's words, events appended after, and the archive's files read-only."""
    import stat
    print("IC17 rules (SHA-256, firmware pin, allowlist, expected image, preimage, runs):")
    mode = lambda path: stat.S_IMODE(os.stat(path).st_mode)
    run_of = lambda rid: json.load(open(f"{T}/roms/_runs/{rid}/run.json"))
    events = lambda rid: [json.loads(l) for l in open(f"{T}/roms/_runs/{rid}/events.jsonl")] \
        if os.path.exists(f"{T}/roms/_runs/{rid}/events.jsonl") else []
    sidecar = lambda m: json.load(open(f"{T}/roms/{m}/" + next(f for f in files(m) if f.endswith(".json"))))
    rom = open(f"{T}/rom.bin", "rb").read()

    # SHA-256 and read-only files for a dump, and its run
    code, out = dump("-p", "27C020@DIP32", "-l", "S256", "-m", "i1", "--operator", "Tech A", "--board-rev", "837-8076")
    side = sidecar("i1")
    binf = f"{T}/roms/i1/" + next(f for f in files("i1") if f.endswith(".bin"))
    check("a dump's sidecar has its SHA-256 beside the SHA-1, and the output prints it",
          code == 0 and side["sha256"] == hashlib.sha256(rom).hexdigest() and side["sha256"] in out)
    check("... the archived .bin and .json are read-only (0444)", mode(binf) == 0o444 and mode(binf[:-4] + ".json") == 0o444)
    rid = side.get("run", "")
    r = run_of(rid) if rid else {}
    check("... it has a run folder: run.json once, read-only, the outcome, the hashes and the bench's words",
          re.search(r"_dump(_\d+)?$", rid) and mode(f"{T}/roms/_runs/{rid}/run.json") == 0o444 and r["state"] == "done"
          and r["sha256"] == side["sha256"] and r["operator"] == "Tech A" and r["board_rev"] == "837-8076"
          and r["op"] == "dump" and r["firmware"] == "00.1.32" and f"_runs/{rid}" in out)
    had = set(os.listdir(f"{T}/roms/_runs"))
    code, out = dump("-p", "27C020@DIP32", "-l", "FLAKY", "-m", "i1b", FAKE_FLAKY=1)
    new = sorted(set(os.listdir(f"{T}/roms/_runs")) - had)
    check("a stopped dump keeps its run (state stopped, the error) and archives nothing",
          code == 2 and files("i1b") == [] and len(new) == 1 and run_of(new[0])["state"] == "stopped"
          and "differ" in run_of(new[0])["error"])

    # the firmware pin
    n0 = len(os.listdir(f"{T}/roms/_runs"))
    code, out = dump("-p", "27C020@DIP32", "-l", "FW", "-m", "i2", FAKE_FIRMWARE="00.1.03 (0x103)")
    check("T48 firmware 00.1.03: the dump stops (pinned to 00.1.32), nothing archived, the run kept",
          code == 2 and "00.1.03" in out and "pinned to 00.1.32" in out and files("i2") == []
          and len(os.listdir(f"{T}/roms/_runs")) == n0 + 1)
    code, out = dump("-p", "27C020@DIP32", "-l", "FW", "-m", "i2", FAKE_FIRMWARE="none")
    check("minipro naming no firmware: stops too (it can't be checked)", code == 2 and "didn't name" in out and files("i2") == [])
    ic = dict(FAKE_PARTS="27C020@DIP32,AM27C1024@DIP40", FAKE_ORG="AM27C1024@DIP40=Words",
              FAKE_SIZES="27C020@DIP32=262144,AM27C1024@DIP40=131072")
    img = os.urandom(131072)
    open(f"{T}/ic17.bin", "wb").write(img)
    blank = b"\xff" * 131072

    def chip(data=blank):
        open(f"{T}/chip.bin", "wb").write(data)

    def chip_now():
        return open(f"{T}/chip.bin", "rb").read()

    P = "AM27C1024@DIP40"
    set_profiles(ic17=(P, img))
    chip()
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", FAKE_FIRMWARE="00.1.03 (0x103)", **ic)
    check("T48 firmware 00.1.03: the burn stops before the write, chip untouched, logged stopped",
          code == 2 and "pinned to 00.1.32" in out and chip_now() == blank and burns()[-1]["state"] == "stopped"
          and burns()[-1]["written"] is False)

    # minipro's options: only the ones gatbox-dump needs
    mod = load_dump_module(GATBOX_MINIPRO=f"{T}/no-such-minipro", GATBOX_ROMS=f"{T}/roms")
    refused = []
    for bad in (["-F", f"{T}/UpdateT48.dat"], ["-p", P, "-E"], ["--update", "x.dat"], ["-p", P, "-u"], ["-p", P, "-w", "-x"]):
        try:
            mod.run(bad)
            refused.append(False)
        except mod.Stop as e:
            refused.append("refused" in e.what)
        except OSError:
            refused.append(False)                    # minipro would have been started
    check("a firmware update (-F, --update), an erase (-E), any other option: refused before minipro starts", all(refused))
    check("the pin is 00.1.32, and only the job's own options are allowed",
          mod.T48_FIRMWARE == "00.1.32" and not ({"-F", "-E", "-e", "-u", "-P", "-T"} & mod.MINIPRO_FLAGS))
    os.makedirs(f"{T}/roms/_runs/x", exist_ok=True)
    open(f"{T}/roms/_runs/x/img.bin", "wb").write(img)
    check("a file in a run folder is never an image the dashboard may burn",
          not mod.in_archive(f"{T}/roms/_runs/x/img.bin") and mod.in_archive(f"{T}/roms/_images/diag.bin"))

    # the allowlist: a burn profile for the part
    set_profiles(other=("27C020@DIP32", img))
    chip()
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", **ic)
    check("no burn profile for the part: refused (not on the allowlist), chip untouched, logged",
          code == 2 and "allowlist" in out and chip_now() == blank and burns()[-1]["state"] == "stopped")
    set_profiles(ic17=(P, img, {"adapter": None, "byte_order": None}))
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", **ic)
    check("an incomplete profile (adapter, byte order unset): refused, saying what it needs",
          code == 2 and "isn't complete" in out and "adapter" in out and "byte_order" in out and chip_now() == blank)
    set_profiles(ic17=(P, img, {"package": "PLCC44"}))
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", **ic)
    check("a profile whose package isn't the part's: refused", code == 2 and "package" in out and chip_now() == blank)
    set_profiles(ic17=(P, img), ic17b=(P, img))
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", **ic)
    check("two profiles name the part: refused until one is chosen", code == 2 and "which one" in out and chip_now() == blank)
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, "--profile", "nope", inp=P + "\n", **ic)
    check("an unknown --profile: refused", code == 2 and "no burn profile 'nope'" in out and chip_now() == blank)

    # the expected image: a mismatch is refused
    set_profiles(ic17=(P, os.urandom(131072)))
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", **ic)
    check("the image isn't the profile's expected one (SHA-256): refused, chip untouched",
          code == 2 and "isn't the one profile ic17 expects" in out and chip_now() == blank
          and burns()[-1]["expected"][0]["ok"] is False)
    xml = f"{T}/listxml.xml"

    def mame_xml(sha1, rom="epr-15787c.ic17"):
        open(xml, "w").write('<?xml version="1.0"?>\n<mame build="0.276 (mame0276)">\n<machine name="sonic">'
                             f'<description>x</description><rom name="{rom}" size="131072" crc="00000000" sha1="{sha1}"/>'
                             '</machine>\n</mame>\n')
    by_mame = {"expect": {"mame": "sonic", "rom": "epr-15787c.ic17"}}
    mame_xml(hashlib.sha1(swap16(img)).hexdigest())
    set_profiles(ic17=(P, img, by_mame))
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", FAKE_MAME_XML=xml, **ic)
    check("MAME lists the chip byte-swapped, the profile says as-read: refused, and it says the order is the other one",
          code == 2 and "other order" in out and "byte_order" in out and chip_now() == blank)
    mame_xml(hashlib.sha1(img).hexdigest(), rom="epr-15787b.ic17")
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", FAKE_MAME_XML=xml, **ic)
    check("MAME has no such chip: refused (the expected hash can't be known)",
          code == 2 and "MAME has no hash for sonic/epr-15787c.ic17" in out and chip_now() == blank)
    set_profiles(w=("27C020@DIP32", rom, {"byte_order": "swapped"}))
    chip(b"\xff" * 262144)
    open(f"{T}/rom27.bin", "wb").write(rom)
    code, out = burn("--burn", f"{T}/rom27.bin", "-p", "27C020@DIP32", inp="27C020@DIP32\n", **ic)
    check("byte_order swapped on a byte-wide part: refused", code == 2 and "byte-wide" in out)

    # the preimage: the chip's own read must be all 0xFF, whatever the blank check said
    set_profiles(ic17=(P, img))
    other = os.urandom(131072)
    chip(other)
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", FAKE_BLANK_LIES=1, **ic)
    check("the blank check says blank but the chip's own read isn't all 0xFF: refused, chip untouched, its SHA-256 logged",
          code == 2 and "isn't all 0xFF" in out and chip_now() == other
          and burns()[-1]["preimage_sha256"] == hashlib.sha256(other).hexdigest() and burns()[-1]["written"] is False)

    # good burns: as read, and with MAME's byte-swapped hash
    mame_xml(hashlib.sha1(img).hexdigest())
    set_profiles(ic17=(P, img, by_mame))
    chip()
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, "--operator", "Tech A", "--board-rev", "837-8076",
                     "--video-at", "clip 2 at 03:10", "--notes", "IC17 replacement", inp=P + "\n", FAKE_MAME_XML=xml, **ic)
    last = burns()[-1]
    sha256 = hashlib.sha256(img).hexdigest()
    check("the IC17 burn: profile, MAME's hash as read, blank, preimage, write, 2 read-backs: VERIFIED",
          code == 0 and "VERIFIED" in out and chip_now() == img and last["state"] == "verified")
    check("... logged: the image's SHA-256, both read-backs' SHA-256, the preimage's, the profile, MAME's check, the firmware",
          last["sha256"] == sha256 and last["readback_sha256"] == [sha256, sha256]
          and last["preimage_sha256"] == hashlib.sha256(blank).hexdigest() and last["profile"] == "ic17"
          and last["expected"][0]["ok"] is True and "MAME sonic/epr-15787c.ic17" in last["expected"][0]["what"]
          and last["firmware"] == "00.1.32")
    rid = last.get("run", "")
    r = run_of(rid) if rid else {}
    check("... its run: run.json read-only, verified, the hashes, the profile and the bench's words",
          re.search(r"_burn(_\d+)?$", rid) and mode(f"{T}/roms/_runs/{rid}/run.json") == 0o444 and r["state"] == "done"
          and r["verified"] is True and r["readback_sha256"] == [sha256, sha256] and r["profile"]["id"] == "ic17"
          and r["operator"] == "Tech A" and r["board_rev"] == "837-8076" and r["video_at"] == "clip 2 at 03:10"
          and r["notes"] == "IC17 replacement" and [x["step"] for x in r["steps"]][:3] == ["image", "profile", "expected image"])
    mame_xml(hashlib.sha1(swap16(img)).hexdigest())
    set_profiles(ic17=(P, img, dict(by_mame, byte_order="swapped")))
    chip()
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp=P + "\n", FAKE_MAME_XML=xml, **ic)
    check("byte_order swapped: MAME's hash checked against the image swapped; the file is written as it is",
          code == 0 and "VERIFIED" in out and chip_now() == img)

    # events after the job: power-on, warm reset, notes; appended, never rewritten
    before = open(f"{T}/roms/_runs/{rid}/run.json", "rb").read()
    code, out = dump("--note", rid, "--event", "power-on", "--result", "works", "--video-at", "clip 2 at 05:42",
                     "--notes", "boots to the title")
    code2, _ = dump("--note", rid, "--event", "warm-reset", "--result", "fails", "--notes", "hangs on the Sega logo")
    ev = events(rid)
    check("--note: a power-on and a warm reset, appended to events.jsonl with the result, the video time and the words",
          code == 0 and code2 == 0 and [(e["event"], e["result"]) for e in ev] == [("power-on", "works"), ("warm-reset", "fails")]
          and ev[0]["video_at"] == "clip 2 at 05:42" and ev[1]["notes"] == "hangs on the Sega logo")
    check("... run.json is untouched", open(f"{T}/roms/_runs/{rid}/run.json", "rb").read() == before)
    bad = [dump("--note", "../x", "--event", "note", "--notes", "x")[0], dump("--note", "20990101T000000Z_burn", "--event", "note",
                                                                             "--notes", "x")[0],
           dump("--note", rid, "--event", "note")[0]]
    check("--note refuses a bad run name, a run that isn't there, and a note with no words", bad == [2, 2, 2] and len(events(rid)) == 2)
    st_before = open(f"{sp}/status.json", "rb").read()
    json.dump({"id": "n1", "op": "note", "run": rid, "event": "warm-reset", "result": "works",
               "fields": {"notes": "fine after the reset", "video_at": "clip 3"}}, open(f"{sp}/request.json", "w"))
    code, _ = dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json")
    note = json.load(open(f"{sp}/note.json"))
    check("the job's note op: one more event, note.json says done, status.json (the last dump or burn) untouched",
          code == 0 and note["state"] == "done" and note["run"] == rid and len(events(rid)) == 3
          and events(rid)[-1]["notes"] == "fine after the reset" and open(f"{sp}/status.json", "rb").read() == st_before
          and not os.path.exists(f"{sp}/request.json"))
    json.dump({"id": "n2", "op": "note", "run": "nope", "event": "power-on"}, open(f"{sp}/request.json", "w"))
    dump("--job", f"{sp}/request.json", "--status", f"{sp}/status.json")
    check("... a note for no such run: note.json says stopped, nothing appended",
          json.load(open(f"{sp}/note.json"))["state"] == "stopped" and len(events(rid)) == 3)

    # the dashboard's jobs keep runs too, with the bench's words from the request
    chip()
    now = __import__("time").time()
    json.dump({"id": "r1", "op": "burn", "image": f"{T}/roms/_images/diag.bin", "part": "27C020@DIP32",
               "armed": {"by": "screen", "at": now - 60, "until": now - 30}, "run": {"operator": "  Tech   B ", "notes": 7}},
              open(f"{sp}/request.json", "w"))
    burn("--job", f"{sp}/request.json", "--status", f"{sp}/status.json")
    st = json.load(open(f"{sp}/status.json"))
    r = run_of(st["run"]) if st.get("run") else {}
    check("a dashboard burn that stops (the arm expired) keeps its run: stopped, the operator (spaces folded), no non-text",
          st["state"] == "stopped" and re.search(r"_burn(_\d+)?$", st["run"]) and r.get("state") == "stopped"
          and r.get("operator") == "Tech B" and "notes" not in r)

    # byte order, from a 16-bit dump
    code, out = dump("-p", P, "-l", "EPR-15787C", "-m", "i5a", FAKE_ROM=f"{T}/ic17.bin", FAKE_MAME_MATCH="epr-15787c.ic17 sonic SegaSonic",
                     FAKE_MAME_SHA1=hashlib.sha1(img).hexdigest(), **ic)
    check("a 16-bit dump MAME knows as read: byte_order_seen as-read", code == 0 and sidecar("i5a")["byte_order_seen"] == "as-read")
    code, out = dump("-p", P, "-l", "EPR-15787C", "-m", "i5b", FAKE_ROM=f"{T}/ic17.bin", FAKE_MAME_MATCH="epr-15787c.ic17 sonic SegaSonic",
                     FAKE_MAME_SHA1=hashlib.sha1(swap16(img)).hexdigest(), **ic)
    s5 = sidecar("i5b")
    check("a 16-bit dump MAME knows only byte-swapped: byte_order_seen swapped, the match kept, and it says so",
          code == 0 and s5["romident"]["match"] is False and s5["byte_order_seen"] == "swapped"
          and s5["romident_swapped"]["matches"][0]["rom"] == "epr-15787c.ic17" and "swapped" in out)

    # the shipped profile file: it loads, and IC17 names minipro's part. The owner's change of 2026-12-17/18: this board is a
    # desuicided conversion, so IC17 expects the repaired image's frozen SHA-256 (no MAME keys: every key in expect must
    # match, and MAME's stock epr-15787c.ic17 would refuse the right image), as read, from her IC8 read.
    sys.path.insert(0, os.path.join(REPO, "backend"))
    from gatboxlib import burnprofiles
    shipped = burnprofiles.load(os.path.join(REPO, "data", burnprofiles.FILE))
    pid, p = burnprofiles.pick(shipped, "AM27C1024@DIP40", "segasonic-ic17")
    IC17_SHA256 = "2850d4f23d0ade3104a7a82e3b412752f7d542f190e52816b4d42a54818c1a2b"
    check("data/gatbox-burn-profiles.json: segasonic-ic17 is AM27C1024@DIP40, DIP40, no adapter, as read, expecting only the "
          "repaired image's SHA-256, and complete",
          pid == "segasonic-ic17" and p["expect"] == {"sha256": IC17_SHA256}
          and (p["package"], p["adapter"], p["byte_order"]) == ("DIP40", "none", "as-read")
          and burnprofiles.gaps("AM27C1024@DIP40", p, True) == []
          and [x["complete"] for x in burnprofiles.listing(shipped) if x["id"] == "segasonic-ic17"] == [True])
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, "--profile", "segasonic-ic17", inp="AM27C1024@DIP40\n",
                     GATBOX_BURN_PROFILES=os.path.join(REPO, "data", burnprofiles.FILE), **ic)
    check("... and any other image (MAME's stock one included) is refused before the chip is touched",
          code == 2 and "isn't the one profile segasonic-ic17 expects" in out and "sha256" in out
          and IC17_SHA256[:16] in out)

    # IC17 with stage select (2026-12-29): the same socket and part, another image, so its own profile. Each takes only its own.
    pid, p = burnprofiles.pick(shipped, "AM27C1024@DIP40", "segasonic-ic17-stage-select")
    IC17_SS_SHA256 = "e3ab831a384e11f42f0081b35cd34ec6f018dd33de7c364ffcc4f34241f698d3"
    check("data/gatbox-burn-profiles.json: segasonic-ic17-stage-select is AM27C1024@DIP40, DIP40, no adapter, as read, "
          "expecting only the stage select image's SHA-256, and complete",
          pid == "segasonic-ic17-stage-select" and p["expect"] == {"sha256": IC17_SS_SHA256}
          and (p["package"], p["adapter"], p["byte_order"]) == ("DIP40", "none", "as-read")
          and burnprofiles.gaps("AM27C1024@DIP40", p, True) == [])
    open(f"{T}/chip.bin", "wb").write(b"\xff" * 131072)
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, "--profile", "segasonic-ic17-stage-select", inp="AM27C1024@DIP40\n",
                     GATBOX_BURN_PROFILES=os.path.join(REPO, "data", burnprofiles.FILE), **ic)
    check("... and any other image is refused before the chip is touched",
          code == 2 and "isn't the one profile segasonic-ic17-stage-select expects" in out and IC17_SS_SHA256[:16] in out
          and open(f"{T}/chip.bin", "rb").read() == b"\xff" * 131072)

    # Its second version (2026-12-31): another image again, so another profile. The first version's image is refused here.
    pid, p = burnprofiles.pick(shipped, "AM27C1024@DIP40", "segasonic-ic17-stage-select-v2")
    IC17_SS2_SHA256 = "c98647520ccd2a8816214c396b8f497ec6dc80c72b50e016c915028e489dd8ec"
    check("data/gatbox-burn-profiles.json: segasonic-ic17-stage-select-v2 is AM27C1024@DIP40, DIP40, no adapter, as read, "
          "expecting only the second stage select image's SHA-256, and complete",
          pid == "segasonic-ic17-stage-select-v2" and p["expect"] == {"sha256": IC17_SS2_SHA256}
          and (p["package"], p["adapter"], p["byte_order"]) == ("DIP40", "none", "as-read")
          and burnprofiles.gaps("AM27C1024@DIP40", p, True) == [])
    open(f"{T}/chip.bin", "wb").write(b"\xff" * 131072)
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, "--profile", "segasonic-ic17-stage-select-v2", inp="AM27C1024@DIP40\n",
                     GATBOX_BURN_PROFILES=os.path.join(REPO, "data", burnprofiles.FILE), **ic)
    check("... and any other image is refused before the chip is touched",
          code == 2 and "isn't the one profile segasonic-ic17-stage-select-v2 expects" in out and IC17_SS2_SHA256[:16] in out
          and open(f"{T}/chip.bin", "rb").read() == b"\xff" * 131072)

    # IC8 (2026-12-18): bent pins, so it gets a new chip. Like IC17 it is the conversion's chip, so its profile expects the
    # owner's own read of it (2026-12-17, SHA-256 a2933f98…), on the same part as IC17: a burn names which profile.
    pid, p = burnprofiles.pick(shipped, "AM27C1024@DIP40", "segasonic-ic8")
    IC8_SHA256 = "a2933f98d4869b349ec813af9c07646c614bb5ab429bf81f80aa5c40476e09ea"
    check("data/gatbox-burn-profiles.json: segasonic-ic8 is AM27C1024@DIP40, DIP40, no adapter, as read, expecting only the "
          "owner's IC8 read's SHA-256, and complete",
          pid == "segasonic-ic8" and p["expect"] == {"sha256": IC8_SHA256}
          and (p["package"], p["adapter"], p["byte_order"]) == ("DIP40", "none", "as-read")
          and burnprofiles.gaps("AM27C1024@DIP40", p, True) == [])
    try:
        burnprofiles.pick(shipped, "AM27C1024@DIP40")
        which = None
    except burnprofiles.ProfileError as e:
        which = str(e)
    check("... four profiles name AM27C1024@DIP40 (IC8 and three for IC17), so a burn must say which",
          which is not None and "segasonic-ic8" in which and "segasonic-ic17" in which and "which one?" in which)
    open(f"{T}/chip.bin", "wb").write(b"\xff" * 131072)
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, inp="AM27C1024@DIP40\n",
                     GATBOX_BURN_PROFILES=os.path.join(REPO, "data", burnprofiles.FILE), **ic)
    check("... a burn of AM27C1024@DIP40 with no profile named is refused, the blank chip untouched",
          code == 2 and "which one?" in out and open(f"{T}/chip.bin", "rb").read() == b"\xff" * 131072)
    code, out = burn("--burn", f"{T}/ic17.bin", "-p", P, "--profile", "segasonic-ic8", inp="AM27C1024@DIP40\n",
                     GATBOX_BURN_PROFILES=os.path.join(REPO, "data", burnprofiles.FILE), **ic)
    check("... and under segasonic-ic8, any image but the IC8 read is refused before the chip is touched",
          code == 2 and "isn't the one profile segasonic-ic8 expects" in out and IC8_SHA256[:16] in out
          and open(f"{T}/chip.bin", "rb").read() == b"\xff" * 131072)

    # IC9 (2026-12-18): the original EPR-15780C lost a pin, so it gets a new AM27C020. Its shipped profile is complete,
    # and the burn still takes only the image MAME lists for sonic/epr-15780c.ic9.
    pid, p = burnprofiles.pick(shipped, "AM27C020@DIP32")
    check("data/gatbox-burn-profiles.json: segasonic-ic9 is AM27C020@DIP32 (DIP32, no adapter, as read) against MAME "
          "sonic/epr-15780c.ic9, and complete",
          pid == "segasonic-ic9" and p["expect"] == {"mame": "sonic", "rom": "epr-15780c.ic9"}
          and (p["package"], p["adapter"], p["byte_order"]) == ("DIP32", "none", "as-read")
          and burnprofiles.gaps("AM27C020@DIP32", p, False) == []
          and {x["id"]: x["complete"] for x in burnprofiles.listing(shipped)}
          == {"segasonic-ic17": True, "segasonic-ic17-stage-select": True,
              "segasonic-ic17-stage-select-v2": True, "segasonic-ic8": True, "segasonic-ic9": True})
    ic9 = dict(FAKE_PARTS="AM27C020@DIP32", FAKE_SIZES="AM27C020@DIP32=262144",
               GATBOX_BURN_PROFILES=os.path.join(REPO, "data", burnprofiles.FILE))
    img9 = os.urandom(262144)
    open(f"{T}/ic9.bin", "wb").write(img9)

    def sonic_xml(sha1):
        """A one-set MAME list for this check: epr-15780c.ic9 with SHA1 (MAME 0.276's own is 54582c0d…)."""
        path = f"{T}/sonic-ic9.xml"
        open(path, "w").write('<?xml version="1.0"?><mame build="0.276 (mame0276)"><machine name="sonic">'
                              f'<rom name="epr-15780c.ic9" size="262144" crc="2db66fd2" sha1="{sha1}"/></machine></mame>')
        return path

    open(f"{T}/chip.bin", "wb").write(b"\xff" * 262144)
    code, out = burn("--burn", f"{T}/ic9.bin", "-p", "AM27C020@DIP32", inp="AM27C020@DIP32\n",
                     FAKE_MAME_XML=sonic_xml("54582c0d5977649a38fc3a2c0fe4d7b1959abc76"), **ic9)
    check("IC9: an image that isn't MAME's epr-15780c.ic9 is refused, the blank chip untouched",
          code == 2 and "epr-15780c.ic9" in out and open(f"{T}/chip.bin", "rb").read() == b"\xff" * 262144
          and burns()[-1]["written"] is False)
    code, out = burn("--burn", f"{T}/ic9.bin", "-p", "AM27C020@DIP32", inp="AM27C020@DIP32\n",
                     FAKE_MAME_XML=sonic_xml(hashlib.sha1(img9).hexdigest()), **ic9)
    check("IC9: the image MAME lists goes onto a blank AM27C020 and is VERIFIED, under the profile segasonic-ic9",
          code == 0 and open(f"{T}/chip.bin", "rb").read() == img9 and burns()[-1]["state"] == "verified"
          and burns()[-1]["profile"] == "segasonic-ic9")


def burn_web(w, call, B):
    """gatbox-web's BURN API: the images it offers, BLANK CHECK, and the burn itself (the Pi's own screen only, after a
    recent blank check of the same image and part). The runner stands in for gatbox-dump.path."""
    import time
    import urllib.error
    import urllib.request
    print("gatbox-web's BURN API:")
    os.makedirs(f"{w}/roms/segasonic-the-hedgehog", exist_ok=True)
    os.makedirs(f"{w}/roms/_images", exist_ok=True)
    img = os.urandom(262144)
    sha = hashlib.sha1(img).hexdigest()
    open(f"{w}/roms/segasonic-the-hedgehog/EPR-15781C_{sha[:8]}.bin", "wb").write(img)
    set_profiles(f"{w}/data/gatbox-burn-profiles.json", ic18=("27C020@DIP32", img))
    json.dump({"label": "EPR-15781C", "sha1": sha, "size": 262144,
               "romident": {"match": True, "matches": [{"set": "sonic", "rom": "epr-15781c.ic18", "description": "x"}]}},
              open(f"{w}/roms/segasonic-the-hedgehog/EPR-15781C_{sha[:8]}.json", "w"))
    diag = os.urandom(131072)
    open(f"{w}/roms/_images/diag-rom.bin", "wb").write(diag)
    os.symlink("/etc/hostname", f"{w}/roms/_images/escape.bin")
    open(f"{w}/chip.bin", "wb").write(b"\xff" * 262144)
    code, r = call("GET", "/api/burn/images")
    got = {x["image"]: x for x in r.get("images", [])} if code == 200 else {}
    rel = f"segasonic-the-hedgehog/EPR-15781C_{sha[:8]}.bin"
    check("images: the archive's (with SHA-1 + MAME match) and _images/ (SHA-1 computed); nothing outside the archive",
          code == 200 and {rel, "_images/diag-rom.bin"} <= set(got) and "_images/escape.bin" not in got
          and all(k.split("/")[0] in ("segasonic-the-hedgehog", "_images") for k in got) and got[rel]["sha1"] == sha
          and got[rel]["matches"] == ["sonic/epr-15781c.ic18"] and got["_images/diag-rom.bin"]["size"] == 131072
          and got["_images/diag-rom.bin"]["sha1"] == hashlib.sha1(diag).hexdigest())
    bad = [call("POST", "/api/burn/blank", b)[0] for b in ({"image": "../../etc/passwd", "part": "27C020@DIP32"},
                                                             {"image": "_images/escape.bin", "part": "27C020@DIP32"},
                                                             {"image": rel, "part": "27C999@DIP32"})]
    check("blank check: an image not in the list or an unknown part -> 400", bad == [400, 400, 400])
    code, r = call("POST", "/api/burn", {"image": rel, "part": "27C020@DIP32"})
    # _queue checks the T48 before it runs the blank-check guard, so off the Pi the
    # refusal is the right code for the other reason. Assert whichever applies.
    want = "blank" if t48_present() else "t48"
    check(f"burn with no blank check first -> 409 ({want})",
          code == 409 and want in r["error"].lower())
    lan = next((a for a in _lan_addrs() if "." in a), None)
    if lan:
        req = urllib.request.Request(B.replace("127.0.0.1", lan) + "/api/burn", method="POST",
                                     data=json.dumps({"image": rel, "part": "27C020@DIP32"}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check("burn from the network (a phone) -> 403: only the Pi's own screen arms", code == 403)

    # the burn profiles (the allowlist): gatbox-web checks before it queues, with the job's own rules
    code, r = call("GET", "/api/burn/profiles")
    check("profiles: listed with what each lacks (ic18 complete)",
          code == 200 and r["error"] is None and [(x["id"], x["complete"], x["gaps"]) for x in r["profiles"]] == [("ic18", True, [])])
    pf = f"{w}/data/gatbox-burn-profiles.json"
    good = open(pf).read()
    d = json.loads(good)
    d["profiles"]["ic19"] = dict(d["profiles"]["ic18"], part="AM27C020@DIP32", adapter=None, byte_order=None)
    json.dump(d, open(pf, "w"))
    code, r = call("GET", "/api/burn/profiles")
    ic19 = next((x for x in r.get("profiles", []) if x["id"] == "ic19"), {})
    check("... an incomplete one says which fields", ic19.get("complete") is False and len(ic19.get("gaps", [])) == 2)
    res = [call("POST", "/api/burn/blank", b) for b in ({"image": rel, "part": "TMS27C020@DIP32"},
                                                         {"image": rel, "part": "27C020@DIP32", "profile": "nope"},
                                                         {"image": rel, "part": "AM27C020@DIP32"},
                                                         {"image": rel, "part": "27C020@DIP32", "profile": "ic19"})]
    check("blank check: a part with no profile, an unknown profile, an incomplete one, another part's -> 409 each, saying why",
          [c for c, _ in res] == [409] * 4 and "allowlist" in res[0][1]["error"] and "no burn profile" in res[1][1]["error"]
          and "isn't complete" in res[2][1]["error"] and "is for AM27C020@DIP32" in res[3][1]["error"])
    open(pf, "w").write(good)
    res = [call("POST", "/api/burn/blank", dict({"image": rel, "part": "27C020@DIP32"}, run=x))[0]
           for x in ("Tech A", {"who": "x"}, {"operator": 5})]
    check("blank check: run must be an object of the four fields, text only -> 400 each", res == [400, 400, 400])
    os.remove(pf)
    code, r = call("GET", "/api/burn/profiles")
    code2, r2 = call("POST", "/api/burn/blank", {"image": rel, "part": "27C020@DIP32"})
    check("no profiles file: the listing says so (200), and a blank check is refused (409)",
          code == 200 and r["profiles"] == [] and "no burn profiles" in r["error"] and code2 == 409)
    open(pf, "w").write(good)

    # a run, read back, and the bench's events after it (the job appends them; the T48 isn't needed)
    rid = "20261216T120000Z_burn"
    os.makedirs(f"{w}/roms/_runs/{rid}")
    json.dump({"op": "burn", "state": "done", "operator": "Tech A", "sha256": "ab" * 32}, open(f"{w}/roms/_runs/{rid}/run.json", "w"))
    code, r = call("GET", f"/api/dump/run/{rid}")
    codes = [call("GET", p)[0] for p in ("/api/dump/run/..%2Fetc", "/api/dump/run/20261216T120001Z_burn")]
    check("GET /api/dump/run/<id>: run.json and no events yet; a bad name -> 400, none there -> 404",
          code == 200 and r["run"]["operator"] == "Tech A" and r["events"] == [] and codes == [400, 404])
    bad = [call("POST", "/api/dump/note", b)[0] for b in ({"run": "x", "event": "power-on"}, {"run": rid, "event": "boot"},
                                                           {"run": rid, "event": "power-on", "result": "maybe"},
                                                           {"run": rid, "event": "note"}, {"run": rid, "event": "note", "notes": 3})]
    check("note: a bad run, event, result, a note with no words, words not text -> 400 each", bad == [400] * 5)
    code, r = call("POST", "/api/dump/note", {"run": rid, "event": "power-on", "result": "works", "video_at": "clip 4 at 01:10",
                                              "notes": "  boots,   attract mode "})
    note = None
    for _ in range(100):
        _, st = call("GET", "/api/dump")
        note = st.get("note")
        if note and note.get("state") in ("done", "stopped") and not st["busy"]:
            break
        time.sleep(0.1)
    code2, r2 = call("GET", f"/api/dump/run/{rid}")
    ev = r2["events"][-1] if r2.get("events") else {}
    check("note: 202, queued without the T48, the job appends it, /api/dump's note says done, the run lists it",
          code == 202 and r["op"] == "note" and note and note["state"] == "done" and len(r2["events"]) == 1
          and (ev["event"], ev["result"], ev["video_at"], ev["notes"]) == ("power-on", "works", "clip 4 at 01:10", "boots, attract mode"))
    if lan:
        req = urllib.request.Request(B.replace("127.0.0.1", lan) + "/api/dump/note", method="POST",
                                     data=json.dumps({"run": rid, "event": "note", "notes": "x"}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        check("a note from the network (a phone) -> 403: notes are made on the Pi's own screen", code == 403)
    if not t48_present():
        print("  skip  (the T48 isn't plugged in: blank checks and burns are refused without it)")
        return

    def wait():
        for _ in range(150):
            c, st = call("GET", "/api/dump")
            if not st["busy"] and st["status"] and st["status"].get("state") in ("done", "stopped"):
                return st["status"]
            time.sleep(0.2)
    code, r = call("POST", "/api/burn/blank", {"image": rel, "part": "27C020@DIP32", "machine": "segasonic-the-hedgehog"})
    st = wait()
    check("BLANK CHECK -> 202, the job says blank", code == 202 and st["op"] == "blank" and st["blank_ok"] is True)
    code, r = call("POST", "/api/burn", {"image": rel, "part": "TMS27C020@DIP32"})
    code2, r = call("POST", "/api/burn", {"image": "_images/diag-rom.bin", "part": "27C020@DIP32"})
    check("burn another part, or another image, than the blank check's -> 409 each", code == 409 and code2 == 409)
    t0 = time.time()
    code, r = call("POST", "/api/burn", {"image": rel, "part": "27C020@DIP32", "machine": "segasonic-the-hedgehog"})
    check("burn after the blank check, on the Pi -> 202, armed by the screen for 30 s",
          code == 202 and r["op"] == "burn" and r["armed"]["by"] == "screen" and abs(r["armed"]["until"] - (t0 + 30)) < 3)
    st = wait()
    check("... the job burns and verifies: the chip holds the image", st["op"] == "burn" and st["state"] == "done"
          and st["verified"] is True and open(f"{w}/chip.bin", "rb").read() == img)
    code, r = call("POST", "/api/burn", {"image": rel, "part": "27C020@DIP32"})
    check("burn again without a new blank check -> 409 (the last job was a burn)", code == 409)


def _lan_addrs():
    """This host's addresses. `hostname -I` is not present everywhere (Arch ships it
    in inetutils), so fall back to the kernel's own view before giving up."""
    try:
        return subprocess.run(["hostname", "-I"], capture_output=True, text=True).stdout.split()
    except (FileNotFoundError, OSError):
        pass
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"],
                             capture_output=True, text=True).stdout
        return [ln.split()[3].split("/")[0] for ln in out.splitlines() if len(ln.split()) > 3]
    except (FileNotFoundError, OSError, IndexError):
        return []


def t48_present():
    import glob as g
    return any(open(p).read().strip() == "a466" for p in g.glob("/sys/bus/usb/devices/*/idVendor"))


def web_side():
    """gatbox-web's DUMP API with a runner thread standing in for gatbox-dump.path + .service."""
    import socket
    import threading
    import time
    import urllib.error
    import urllib.request
    print("gatbox-web's DUMP API:")
    port, B = 8099, "http://127.0.0.1:8099"
    with socket.socket() as so:
        if so.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"port {port} is in use")
    w = f"{T}/web"
    for d in ("log", "run", "ctrl", "cache", "data", "spool", "roms"):
        os.makedirs(f"{w}/{d}")
    for f in ("profiles.json", "gatbox-machine-specs.json", "eproms.json"):
        shutil.copy(os.path.join(REPO, "data", f), f"{w}/data/")
    json.dump({"meta": {}, "video_games": [{"slug": "segasonic-the-hedgehog", "name": "SegaSonic The Hedgehog", "platform": "x"}],
               "pinball": []}, open(f"{w}/data/gatbox-barcade-roster.json", "w"))
    fake = dict(os.environ, FAKE_PARTS="27C020@DIP32,TMS27C020@DIP32,AM27C020@DIP32,M27C801,M27C801@PLCC32")
    names = subprocess.run([os.path.join(REPO, "tests/fake-minipro"), "-q", "T48", "-l"], capture_output=True, text=True, env=fake).stdout
    open(f"{w}/parts.txt", "w").write("# minipro 0.7.4 T48\n" + names)
    env = dict(os.environ, GATBOX_WEB_PORT=str(port), GATBOX_SYNC_STATE=f"{w}/no-hub", STATE_DIRECTORY=f"{w}/ctrl", CACHE_DIRECTORY=f"{w}/cache",
               GATBOX_LOGDIR=f"{w}/log", GATBOX_RUNDIR=f"{w}/run", GATBOX_DATA=f"{w}/data", GATBOX_DUMP_SPOOL=f"{w}/spool",
               GATBOX_ROMS=f"{w}/roms", GATBOX_MINIPRO_PARTS=f"{w}/parts.txt", MPLCONFIGDIR=f"{w}/cache/mpl")
    web = subprocess.Popen(["python3", os.path.join(REPO, "backend/gatbox-web")], env=env, stdout=open(f"{w}/web.log", "w"),
                           stderr=subprocess.STDOUT)
    stop = threading.Event()

    def runner():                                   # gatbox-dump.path: a request appears → gatbox-dump --job
        while not stop.is_set():
            if os.path.exists(f"{w}/spool/request.json"):
                try:                                 # blank checks and burns get the fake chip, dumps the fake ROM
                    op = json.load(open(f"{w}/spool/request.json")).get("op")
                except (OSError, ValueError):
                    op = None
                chip = {"FAKE_CHIP": f"{w}/chip.bin"} if op in ("blank", "burn") else {}
                subprocess.run(["python3", DUMP, "--job", f"{w}/spool/request.json", "--status", f"{w}/spool/status.json"],
                               env=dict(fake, GATBOX_MINIPRO=os.path.join(REPO, "tests/fake-minipro"),
                                        GATBOX_MAME=os.path.join(REPO, "tests/fake-mame"), GATBOX_ROMS=f"{w}/roms",
                                        GATBOX_API=B, FAKE_ROM=f"{T}/rom.bin", FAKE_MAME_MATCH="epr-15781c.ic18 sonic SegaSonic",
                                        GATBOX_BURN_PROFILES=f"{w}/data/gatbox-burn-profiles.json", **chip),
                               capture_output=True, timeout=60)
            time.sleep(0.2)
    threading.Thread(target=runner, daemon=True).start()

    def call(method, path, body=None):
        req = urllib.request.Request(B + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"} if body is not None else {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"null")
    try:
        for _ in range(50):
            try:
                call("GET", "/kiosk/state")
                break
            except OSError:
                time.sleep(0.1)
        code, r = call("GET", "/api/dump/parts")
        check("families from data/eproms.json (14)", code == 200 and len(r["families"]) == 14 and r["installed"])
        code, r = call("GET", "/api/dump/parts?family=27C080")
        check("a family lists minipro's names, DIP first (M27C801 has no @)", r["parts"] == ["M27C801", "M27C801@PLCC32"])
        code, r = call("GET", "/api/dump/parts?q=tms27")
        check("free search", r["parts"] == ["TMS27C020@DIP32"])
        bad = [call("POST", "/api/dump", b)[0] for b in (
            {"part": "27C999@DIP32", "label": "X"}, {"part": "TMS27C020@DIP32", "label": "../x"},
            {"part": "TMS27C020@DIP32", "label": "X", "machine": "nope"})]
        check("bad part / label / machine -> 400 / 400 / 404", bad == [400, 400, 404])
        if t48_present():
            code, r = call("POST", "/api/dump", {"part": "TMS27C020@DIP32", "label": "EPR-15781C", "machine": "segasonic-the-hedgehog"})
            check("a good request -> 202, queued", code == 202 and r["part"] == "TMS27C020@DIP32")
            for _ in range(100):
                code, st = call("GET", "/api/dump")
                if not st["busy"] and st["status"] and st["status"].get("state") in ("done", "stopped"):
                    break
                time.sleep(0.2)
            check("the job ran: GET /api/dump says done, MATCH", st["status"]["state"] == "done" and st["status"]["romident"]["match"])
            code, r = call("GET", "/api/dumps?machine=segasonic-the-hedgehog")
            check("GET /api/dumps lists it", code == 200 and len(r["dumps"]) == 1 and r["dumps"][0]["match"]
                  and r["dumps"][0]["label"] == "EPR-15781C")
            open(f"{w}/spool/running.json", "w").write("{}")
            code, r = call("POST", "/api/dump", {"part": "TMS27C020@DIP32", "label": "X2"})
            check("one at a time: 409 while a dump runs", code == 409)
            os.remove(f"{w}/spool/running.json")
        else:
            print("  skip  (the T48 isn't plugged in: requests are refused without it)")
        burn_web(w, call, B)
        check("server log: no errors", "Traceback" not in open(f"{w}/web.log").read())
    finally:
        stop.set()
        web.terminate()
        web.wait(10)


try:
    main()
finally:
    shutil.rmtree(T, ignore_errors=True)
sys.exit(1 if failed else 0)

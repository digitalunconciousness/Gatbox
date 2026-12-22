#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The LOGIC capture job (tools/gatbox-logic) against tests/fake-sigrok-cli: no analyzer, temp dirs only, invented
machines. The request -> running -> status files as gatbox-logic.service runs them; captures filed, flagged short,
refused (no firmware, busy, empty, hung, bad requests); scans; edits and moves that never overwrite; the lock; and
`gatbox-logic import` of the laptop tool's captures (checked, never twice, the source left as it was); and
`gatbox-logic report`, the cross-check that reads captures and writes nothing.
    python3 tests/test-logic.py        (bash tests/test-logic.sh runs it with the logic.py unit tests)
"""
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "tools/gatbox-logic")
FIX = os.path.join(REPO, "tests/fixtures/logic")
T = tempfile.mkdtemp(prefix="gatbox-logic-job-")
ROOT, SPOOL, DATA, LOG = f"{T}/logic", f"{T}/spool", f"{T}/data", f"{T}/sigrok.log"
JOBTMP = f"{T}/tmp"                 # the job's own /tmp (PrivateTmp on the Pi): a capture lands here first
passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")


def env(**kw):
    os.makedirs(JOBTMP, exist_ok=True)
    e = dict(os.environ, GATBOX_LOGIC=ROOT, GATBOX_LOGIC_SPOOL=SPOOL, GATBOX_DATA=DATA, GATBOX_API="http://127.0.0.1:9",
             GATBOX_SIGROK=os.path.join(REPO, "tests/fake-sigrok-cli"), FAKE_SIGROK_LOG=LOG, TMPDIR=JOBTMP)
    e.update({k: str(v) for k, v in kw.items()})
    return e


def job(req, **kw):
    """A request as gatbox-web writes it, then the job as gatbox-logic.path starts it."""
    with open(f"{SPOOL}/request.json", "w") as f:
        json.dump(dict({"id": "t" + str(passed + failed), "at": 0}, **req), f)
    if os.path.exists(LOG):
        os.remove(LOG)
    r = subprocess.run(["python3", TOOL, "--job", f"{SPOOL}/request.json", "--status", f"{SPOOL}/status.json"],
                       capture_output=True, text=True, env=env(**kw), timeout=60)
    with open(f"{SPOOL}/status.json") as f:
        st = json.load(f)
    return r.returncode, st


def calls():
    with open(LOG) as f:
        return [json.loads(l) for l in f]


def tree():
    out = []
    for d, _, files in os.walk(ROOT):
        out += [os.path.relpath(os.path.join(d, f), ROOT) for f in files]
    return sorted(out)


def sidecar(rel):
    with open(os.path.join(ROOT, rel)) as f:
        return json.load(f)


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def report_section(real):
    """`gatbox-logic report` on three captures made by tests/logic_t2.py, each clipped as one of the T2 record's Dec 9
    captures was, with the laptop tool's sidecar (the generic preset's names, which didn't match the clips). It must
    give the record's answers once the names are the clips' (--names), and write nothing."""
    sys.path.insert(0, os.path.join(REPO, "tests"))
    import logic_t2 as t2
    src = f"{T}/dec9"
    os.makedirs(src)
    wrong = {"D0": "/CS", "D1": "/WR", "D2": "/RD", "D3": "/INTR", "D4": "DB0", "D5": "DB1", "D6": "DB2", "D7": "DB3"}
    layouts = {"20261209_000100": {"D0": "/WR", "D1": "/CS", "D2": "/RD", "D3": "/INTR", "D4": "DB7"},     # five pins, still
               "20261209_000200": {"D0": "/WR", "D1": "DB6", "D2": "DB4", "D3": "DB2"},                  # still
               "20261209_000300": {"D0": "DB0", "D1": "DB5", "D2": "DB3", "D3": "DB1"}}                  # no /WR, no /RD
    for cid, clip in layouts.items():
        with open(f"{src}/{cid}.sr", "wb") as f:
            f.write(t2.sr_bytes(t2.capture(24_000_000, 250, clip, t2.dead)))
        with open(f"{src}/{cid}.json", "w") as f:
            json.dump({"id": cid, "samplerate": 24_000_000, "preset": "adc0844", "channels": wrong, "source": "laptop"}, f)
    sums = {f: sha(f"{src}/{f}") for f in os.listdir(src)}
    e = env(GATBOX_SIGROK=real)

    def rep(*args):
        r = subprocess.run(["python3", TOOL, "report", *args], capture_output=True, text=True, env=e, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def names(clip):
        return ",".join("%s=%s" % kv for kv in clip.items())
    code, out = rep(f"{src}/20261209_000100.sr", "--names", names(layouts["20261209_000100"]),
                    "--preset", "adc0844-t2", "--preset", "adc0844-t2-readings", "--json")
    r = json.loads(out)[0] if code == 0 else {}
    conv = (r.get("checks") or [{}])[0]
    res = (r.get("readings") or [{}])[0]
    db7 = next((b for b in res.get("bits") or [] if b["signal"] == "DB7"), {})
    check("12:33:59's clips, named as clipped: the handshake checks PASS by name, conversion 29.5 us, DB7 = 0 in all 56 readings",
          code == 0 and all(c.get("fail") == 0 and c.get("pass", 0) > 0 for c in r["checks"]) and conv["map"] == {"/WR": "D0", "/INTR": "D3", "/CS": "D1"}
          and 29.3e-6 < conv["lat"]["min"] <= conv["lat"]["max"] < 29.7e-6
          and res["n"] == 56 and db7.get("n0") == 56 and db7.get("stuck") == 0 and res["partial"] and res["missing_weight"] == 127)
    code, out = rep(f"{src}/20261209_000100.sr", "--preset", "adc0844-t2")
    check("... with the sidecar's names instead (/CS and /WR swapped), the report says so by judging other channels",
          code == 0 and "judged on /WR=D1" in out)
    code, out = rep(f"{src}/20261209_000200.sr", "--names", names(layouts["20261209_000200"]),
                    "--preset", "adc0844-t2-readings", "--preset", "adc0844", "--json")
    r = json.loads(out)[0] if code == 0 else {"readings": []}
    by = {x["name"]: {b["signal"]: b for b in x["bits"]} for x in r["readings"] if not x["error"]}
    check("13:28:02's clips: DB6, DB4 and DB2 = 0 at every /WR fall, and MA2 (DB2) = 1 at every /WR rise",
          code == 0 and all(by["Result"][b]["stuck"] == 0 and by["Result"][b]["n0"] == 56 for b in ("DB6", "DB4", "DB2"))
          and by["Channel select"]["DB2"]["stuck"] == 1 and by["Channel select"]["DB2"]["n1"] == 56)
    code, out = rep(f"{src}/20261209_000300.sr", "--names", names(layouts["20261209_000300"]),
                    "--preset", "adc0844-t2-readings", "--preset", "adc0844")
    check("13:32:07's clips (no /WR, no /RD): READINGS says there's no reference edge, and reads nothing",
          code == 0 and "Result: at each /WR fall, before it: no reference edge: /WR isn't clipped" in out
          and "Channel select: at each /WR rise, before it: no reference edge: /WR isn't clipped" in out
          and "readings," not in out)
    code, out = rep(src, "--preset", "adc0844-t2-readings")
    check("a folder: every .sr in it, in name order", code == 0 and [ln.split()[1] for ln in out.splitlines() if ln.startswith("== ")]
          == ["20261209_000100.sr", "20261209_000200.sr", "20261209_000300.sr"])
    check("... and nothing written: the folder holds the same files, byte for byte",
          {f: sha(f"{src}/{f}") for f in os.listdir(src)} == sums)
    bad = [rep(f"{src}/20261209_000100.sr", *a)[0] for a in (["--names", "D9=/WR"], ["--names", "D0"], ["--preset", "nope"])]
    check("--names with a channel that isn't one, or no name, and an unknown preset: refused (2)", bad == [2, 2, 2])


def hunt_section(real):
    """HUNT with the fake handing back a different capture each time: two healthy T2 captures then a dead ADC."""
    ok, dead = f"{FIX}/20261206_000000_EXAMPLE-t2-healthy.sr", f"{FIX}/20261206_000001_EXAMPLE-t2-dead-adc.sr"
    clips = {"D0": "/CS", "D1": "/WR", "D2": "/RD", "D3": "/INTR"}
    base = {"op": "hunt", "preset": "adc0844", "channels": clips, "rate": 24_000_000, "ms": 250, "machine": "",
            "label": "hunt test", "stop_on": ["check", "expect"]}
    counter, jt = f"{T}/fake-count", f"{T}/hunt-tmp"

    def run(req, seq, **kw):
        if os.path.exists(counter):
            os.remove(counter)
        os.makedirs(jt, exist_ok=True)
        before = set(tree())
        code, st = job(req, FAKE_SIGROK_REAL=real, FAKE_SIGROK_SEQ=",".join(seq), FAKE_SIGROK_COUNTER=counter, TMPDIR=jt, **kw)
        new = sorted(set(tree()) - before)
        return st, [sidecar(x) for x in new if x.endswith(".json")], new

    st, metas, new = run(base, [ok, ok, dead])
    h = (st.get("result") or {}).get("hunt") or {}
    roles = {m["hunt"]["role"]: m for m in metas}
    check("a dead ADC on the 3rd capture stops it: done, 3 captures, 2 passed, stopped by the fault",
          st["state"] == "done" and (h.get("n"), h.get("passes"), h.get("stopped_by"), h.get("kind")) == (3, 2, "fault", "check_fail"))
    check("... files 2 captures: the one that stopped it and the one before it, each naming the other",
          len(new) == 4 and set(roles) == {"before", "fault"} and roles["fault"]["hunt"]["pair"] == roles["before"]["id"]
          and roles["before"]["hunt"]["pair"] == roles["fault"]["id"] and roles["fault"]["hunt"]["capture_n"] == 3)
    check("... the result opens the one that stopped it, and its reason is the check's",
          st["result"]["id"] == roles["fault"]["id"] and "FAIL" in h.get("reason", ""))
    check("... the blind time between captures is measured", isinstance((h.get("blind_ms") or {}).get("avg"), float))
    check("... and the rest went with the job's /tmp", os.listdir(jt) == [])

    st, metas, new = run(dict(base, max_n=3), [ok])
    h = st["result"]["hunt"]
    check("500's cap, here 3: ends after 3 good captures and files the last one alone",
          st["state"] == "done" and (h["n"], h["stopped_by"]) == (3, "cap") and [m["hunt"]["role"] for m in metas] == ["last"])

    st, metas, new = run(base, [ok], GATBOX_LOGIC_HUNT_MAX_S=0.001)
    check("the time cap ends it too", st["state"] == "done" and st["result"]["hunt"]["stopped_by"] == "cap")

    st, metas, new = run(base, [ok], FAKE_SIGROK_STOP_AT=f"2:{SPOOL}/stop.json")
    h = st["result"]["hunt"]
    check("STOP (stop.json) ends it after the capture it is on, and files that one",
          (h["stopped_by"], h["n"]) == ("stop", 2) and len(metas) == 1 and not os.path.exists(f"{SPOOL}/stop.json"))

    st, metas, new = run(dict(base, trigger={"ch": "D1", "edge": "fall", "pre": 25, "wait_s": 5}), [ok],
                         FAKE_SIGROK_TRIGGER="never", GATBOX_LOGIC_TIMEOUT=1)
    check("NOTHING TRIGGERED on the first capture: stopped, nothing filed", st["state"] == "stopped"
          and "NOTHING TRIGGERED" in st["error"] and new == [])

    with open(f"{SPOOL}/.lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st, metas, new = run(base, [ok])
        check("another LOGIC job holds the analyzer: HUNT is refused", st["state"] == "stopped" and "busy" in st["error"]
              and new == [])

    if os.path.exists(counter):
        os.remove(counter)
    before = set(tree())
    r = subprocess.run(["python3", TOOL, "hunt", "--preset", "adc0844", "--rate", "24000000", "--ms", "250", "--stop-on", "check",
                        "--max", "5", "--label", "from a terminal"], capture_output=True, text=True, timeout=120,
                       env=env(FAKE_SIGROK_REAL=real, FAKE_SIGROK_SEQ=",".join([ok, dead]), FAKE_SIGROK_COUNTER=counter, TMPDIR=jt))
    new = sorted(set(tree()) - before)
    check("`gatbox-logic hunt` in a terminal: the same HUNT, its progress printed, the two captures filed",
          r.returncode == 0 and "CAUGHT: 2 captures, 1 as expected" in r.stdout and r.stdout.count("  filed ") == 2
          and len(new) == 4 and "capture 1: as expected" in r.stdout)
    r = subprocess.run(["python3", TOOL, "hunt", "--rate", "24000000", "--ms", "250", "--stop-on", "nope"],
                       capture_output=True, text=True, timeout=60, env=env())
    check("... a stop that isn't one: refused, nothing run", r.returncode == 2 and "STOPPED" in r.stderr)

    st, metas, new = run(dict(base, stop_on=["compare"], ref="20990101_000000"), [ok])
    check("COMPARE with no such known-good capture: stopped, says so", st["state"] == "stopped"
          and "known-good" in st["error"])


def main():
    for d in (ROOT, SPOOL, DATA):
        os.makedirs(d)
    shutil.copy(os.path.join(REPO, "data/gatbox-logic-presets.json"), DATA)
    with open(f"{DATA}/gatbox-barcade-roster.json", "w") as f:       # invented machines only
        json.dump({"meta": {}, "video_games": [{"slug": "widget-wars"}, {"slug": "gizmo-galaxy"}], "pinball": [],
                   "retired": []}, f)

    print("a capture:")
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "label": "Gun X", "machine": "widget-wars",
                    "preset": "adc0844"})
    cid = (st.get("result") or {}).get("id", "")
    check("done, exit 0, the result names the capture", code == 0 and st["state"] == "done" and cid.endswith("_gun-x"))
    check("filed as widget-wars/<id>.sr + .json, nothing else left", tree() == [f"widget-wars/{cid}.json", f"widget-wars/{cid}.sr"])
    check("the request was claimed and the claim removed", not os.path.exists(f"{SPOOL}/request.json")
          and not os.path.exists(f"{SPOOL}/running.json"))
    m = sidecar(f"widget-wars/{cid}.json")
    check("sidecar: source gatbox, clock unverified (no gatbox-web to ask), machine, samples",
          m["source"] == "gatbox" and m["clock"] == "unverified" and m["machine"] == "widget-wars"
          and m["samples"] == m["samples_requested"] == 400_000 and "short" not in m)
    check("sidecar: the preset's channel names, checks and decoder", m["channels"]["D3"] == "/INTR" and len(m["checks"]) == 2
          and m["preset"] == "adc0844")
    pr = json.load(open(os.path.join(REPO, "data/gatbox-logic-presets.json"), encoding="utf-8"))["adc0844"]
    check("... and its readings, pins and expectations, copied like the checks (C3)",
          (m["readings"], m["pins"], m["expect"]) == (pr["readings"], {}, pr["expect"]))
    c = calls()
    cap = next(a for a in c if "-o" in a)
    check("sigrok-cli got argv items, and wrote into the job's own /tmp (RAM on the Pi), not the archive (Task 0: "
          "the SD card cut long captures short)",
          cap[:6] == ["-d", "fx2lafw", "--config", "samplerate=4000000", "--samples", "400000"]
          and os.path.dirname(os.path.dirname(cap[-1])) == JOBTMP and os.path.basename(cap[-1]) == f"{cid}.sr")
    check("the .sr is the analyzer's bytes, copied into the archive; nothing left in /tmp",
          sha(f"{ROOT}/widget-wars/{cid}.sr") == sha(f"{FIX}/20261206_222102.sr") and os.listdir(JOBTMP) == [])
    check("status: the capturing step said how long to expect, then the copy into the archive",
          [s["step"] for s in st["steps"]][-3:] == ["capturing", "checking", "filing"] and st.get("expect_s") == 1.6)

    code, st2 = job({"op": "capture", "rate": 4_000_000, "ms": 100, "label": "Gun X", "machine": "widget-wars"})
    cid2 = st2["result"]["id"]
    check("the same label in the same second gets a new id, never the old file", cid2 != cid
          and sha(f"{ROOT}/widget-wars/{cid}.sr") == sha(f"{FIX}/20261206_222102.sr") and len(tree()) == 4)

    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 250, "label": "", "machine": ""})
    cid3 = st["result"]["id"]
    m = sidecar(f"_unassigned/{cid3}.json")
    check("a short capture is filed and flagged, never passed off as whole",
          st["state"] == "done" and st["result"]["short"] and m["samples"] == 400_000 and m["samples_requested"] == 1_000_000
          and "got 400000 of 1000000" in m["short"])
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 10000, "label": "sweep", "machine": ""})
    m = sidecar(f"_unassigned/{st['result']['id']}.json")
    check("4 MHz for 10 s is asked for (C4: a gun sweep), and filed as asked",
          st["state"] == "done" and m["duration_ms"] == 10000 and m["samples_requested"] == 40_000_000
          and calls()[0][4:6] == ["--samples", "40000000"])
    check("no machine: _unassigned", m["machine"] == "" and os.path.exists(f"{ROOT}/_unassigned/{cid3}.sr"))
    trig = {"ch": "D2", "edge": "fall", "pre": 25, "wait_s": 5}
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "label": "", "machine": "",
                    "channels": {"D2": "/INTR"}, "trigger": trig})
    m = sidecar(f"_unassigned/{st['result']['id']}.json")
    check("TRIGGER (v3): sigrok-cli waits for /INTR to fall, 25 % before it: captureratio and --triggers as argv items",
          st["state"] == "done" and calls()[0][2:4] == ["--config", "samplerate=4000000:captureratio=25"]
          and calls()[0][6:8] == ["--triggers", "D2=f"] and m["trigger"] == dict(trig, signal="/INTR")
          and "--triggers D2=f" in m["command"])
    before = tree()
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "label": "", "machine": "", "channels": {"D2": "/INTR"},
                    "trigger": trig}, FAKE_SIGROK_TRIGGER="never", GATBOX_LOGIC_TIMEOUT=1)
    check("... no edge in time: NOTHING TRIGGERED names the line and the edge, CLIP CHECK in the hint, nothing filed",
          st["state"] == "stopped" and st["error"] == "NOTHING TRIGGERED: /INTR didn't fall within 5 s"
          and "CLIP CHECK" in st["hint"] and tree() == before and os.listdir(JOBTMP) == [])
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": "", "trigger": {"ch": "D9", "edge": "rise"}})
    check("... a trigger that isn't one: stopped, nothing run", st["state"] == "stopped" and "trigger" in st["error"]
          and not os.path.exists(LOG))

    print("a capture that fails:")
    before = tree()
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": ""}, FAKE_SIGROK_CAPTURE="nofw")
    check("no firmware: stopped, the hint names sigrok-firmware-fx2lafw", code == 0 and st["state"] == "stopped"
          and "sigrok-firmware-fx2lafw" in st["hint"])
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": ""}, FAKE_SIGROK_CAPTURE="busy")
    check("claimed by something else: 'close PulseView'", st["state"] == "stopped" and "PulseView" in st["hint"])
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": ""}, FAKE_SIGROK_CAPTURE="empty")
    check("no file: stopped", st["state"] == "stopped" and "no file" in st["error"])
    code, st = job({"op": "capture", "rate": 24_000_000, "ms": 1000, "machine": ""}, FAKE_SIGROK_CAPTURE="empty")
    check("... at 24 MHz, where Task 0 saw it happen in the first second: capture again, or 16 MHz",
          st["state"] == "stopped" and "16 MHz" in (st["hint"] or ""))
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": ""}, FAKE_SIGROK_CAPTURE="hang",
                   GATBOX_LOGIC_TIMEOUT=1)
    check("a hung sigrok-cli: stopped after the timeout, told to replug", st["state"] == "stopped"
          and "didn't finish" in st["error"] and "unplug" in st["hint"])
    check("... and none of those left a file or a part file, in the archive or in /tmp", tree() == before
          and os.listdir(JOBTMP) == [])
    for bad, why in (({"rate": 3_000_000, "ms": 100}, "rate"), ({"rate": 4_000_000, "ms": 7}, "duration"),
                     ({"rate": 24_000_000, "ms": 5000}, "24 MHz holds 2 s at most"),
                     ({"rate": 24_000_000, "ms": 2000, "machine": "../roms"}, "machine")):
        code, st = job(dict({"op": "capture", "machine": ""}, **bad))
        check(f"bad request ({why}): stopped, nothing run", st["state"] == "stopped" and why in st["error"]
              and not os.path.exists(LOG))
    code, st = job({"op": "format"})
    check("an unknown op: stopped", st["state"] == "stopped" and "op" in st["error"])
    with open(f"{SPOOL}/request.json", "w") as f:
        f.write("{not json")
    subprocess.run(["python3", TOOL, "--job", f"{SPOOL}/request.json", "--status", f"{SPOOL}/status.json"], env=env(),
                   capture_output=True, timeout=30)
    st = json.load(open(f"{SPOOL}/status.json"))
    check("a damaged request: stopped, claim removed", st["state"] == "stopped" and not os.path.exists(f"{SPOOL}/running.json"))
    r = subprocess.run(["python3", TOOL, "--job", f"{SPOOL}/request.json", "--status", f"{SPOOL}/status.json"], env=env(),
                       capture_output=True, timeout=30)
    check("no request (the path unit fired late): exit 0, nothing done", r.returncode == 0)

    print("the lock:")
    with open(f"{SPOOL}/.lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": ""})
        check("analyzer busy with another LOGIC job: stopped, nothing run", st["state"] == "stopped"
              and "busy" in st["error"] and not os.path.exists(LOG))
        code, st = job({"op": "meta", "capture": cid, "label": "while locked"})
        check("an edit doesn't need the analyzer: done while it is busy", st["state"] == "done")

    print("scan:")
    code, st = job({"op": "scan"})
    sc = json.load(open(f"{SPOOL}/scan.json"))
    check("ready: scan.json says so with sigrok's line", st["state"] == "done" and sc["state"] == "ready"
          and sc["text"].startswith("fx2lafw:conn=1.3 - Saleae Logic"))
    code, st = job({"op": "scan"}, FAKE_SIGROK_SCAN="nofw")
    sc = json.load(open(f"{SPOOL}/scan.json"))
    check("listed but its firmware failed (the Pi, Task 0): not ready, and says why", sc["state"] == "error"
          and "sigrok-firmware-fx2lafw" in sc["hint"] and st["state"] == "stopped")
    code, st = job({"op": "scan"}, FAKE_SIGROK_SCAN="none")
    check("nothing plugged in: none", json.load(open(f"{SPOOL}/scan.json"))["state"] == "none")
    job({"op": "scan"})
    code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": "gizmo-galaxy"})
    m = sidecar(f"gizmo-galaxy/{st['result']['id']}.json")
    check("... the sidecar names the analyzer sigrok found", (m["device"] or "").startswith("fx2lafw:conn=1.3 - Saleae Logic"))

    print("clip check (C6):")
    real = shutil.which("sigrok-cli")
    if not real:
        print("  skip  (no sigrok-cli to read the clip check back: apt install sigrok-cli)")
    else:
        tmp = f"{T}/tmp"
        os.makedirs(tmp, exist_ok=True)
        before = tree()
        code, st = job({"op": "clipcheck", "preset": "adc0844-t2"}, FAKE_SIGROK_REAL=real, TMPDIR=tmp)
        cc = json.load(open(f"{SPOOL}/clipcheck.json"))
        cap = next(a for a in calls() if "-o" in a)
        check("100 ms at 4 MHz, into the job's own /tmp, then gone; nothing in the archive",
              st["state"] == "done" and cap[:6] == ["-d", "fx2lafw", "--config", "samplerate=4000000", "--samples",
                                                    "400000"]
              and cap[-1].startswith(tmp + "/") and os.listdir(tmp) == [] and tree() == before)
        check("each line: D0 moves (the Pi's PWM), the rest read HIGH (nothing on them)",
              cc["lines"]["D0"]["state"] == "moving" and {cc["lines"]["D%d" % i]["state"] for i in range(1, 8)} == {"high"}
              and cc["quiet"] is False and st["result"]["lines"] == cc["lines"])
        check("the preset's expectations: /RD and /INTR should move, /CS sit LOW; each says what to look at",
              [i["text"] for i in cc["issues"]] == [
                  "/RD should move but is stuck HIGH: hook off its leg?",
                  "/INTR should move but is stuck HIGH: hook off its leg?",
                  "/CS should sit LOW but is stuck HIGH: hook off its leg?"])
        code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": "gizmo-galaxy", "preset": "adc0844-t2",
                        "sweep": True})
        m = sidecar(f"gizmo-galaxy/{st['result']['id']}.json")
        check("a capture within 10 minutes of it says what the clip check found (the owner's Q2), and SWEEP",
              m["clipcheck"]["lines"]["D0"] == "moving" and m["clipcheck"]["age_s"] < 60
              and len(m["clipcheck"]["issues"]) == 3 and m["sweep"] is True)
        cc["epoch"] -= 700
        json.dump(cc, open(f"{SPOOL}/clipcheck.json", "w"))
        code, st = job({"op": "capture", "rate": 4_000_000, "ms": 100, "machine": "gizmo-galaxy"})
        m = sidecar(f"gizmo-galaxy/{st['result']['id']}.json")
        check("... one older than that doesn't; SWEEP not asked for is false", "clipcheck" not in m and m["sweep"] is False)
        code, st = job({"op": "clipcheck", "preset": ""}, FAKE_SIGROK_CAPTURE="busy")
        check("a clip check that can't open the analyzer stops like a capture", st["state"] == "stopped"
              and "PulseView" in st["hint"])

    print("edits and moves:")
    code, st = job({"op": "meta", "capture": cid, "label": "Gun X axis", "notes": "after the cap swap",
                    "channels": {"D0": "/CS", "D9": "nope"}})
    m = sidecar(f"widget-wars/{cid}.json")
    check("label, notes and channel names saved (D9 dropped), id unchanged", st["state"] == "done"
          and (m["label"], m["notes"], m["channels"], m["id"]) == ("Gun X axis", "after the cap swap", {"D0": "/CS"}, cid))
    code, st = job({"op": "meta", "capture": cid, "preset": "i2c"})
    m = sidecar(f"widget-wars/{cid}.json")
    check("a preset brings its decoder, checks and names", m["decoder"] == "i2c:scl=D1:sda=D0" and m["checks"] == []
          and (m["readings"], m["pins"], m["expect"]) == ([], {}, {}))
    clip = {"D0": "/WR", "D1": "/CS", "D2": "/INTR", "D3": "/RD"}
    code, st = job({"op": "meta", "capture": cid, "preset": "adc0844-t2", "channels": clip})
    m = sidecar(f"widget-wars/{cid}.json")
    check("a preset with channel names in the same request keeps the names (a relabel survives)",
          st["state"] == "done" and m["channels"] == clip and m["preset"] == "adc0844-t2" and m["pins"]["/WR"] == 19)
    code, st = job({"op": "meta", "capture": cid, "sweep": True})
    check("SWEEP can be set after the capture", st["state"] == "done" and sidecar(f"widget-wars/{cid}.json")["sweep"] is True)
    code, st = job({"op": "meta", "capture": cid, "sweep": "yes"})
    check("... and only to true or false", st["state"] == "stopped" and "sweep" in st["error"])
    code, st = job({"op": "meta", "capture": cid, "reference": True})
    m = sidecar(f"widget-wars/{cid}.json")
    check("KNOWN GOOD (v3): marked, with when", st["state"] == "done" and m["reference"] is True
          and m["reference_at"] == m["edited"])
    code, st = job({"op": "meta", "capture": cid, "label": "Gun X axis, good board"})
    m2 = sidecar(f"widget-wars/{cid}.json")
    check("... another edit keeps the mark and its time", m2["reference"] is True and m2["reference_at"] == m["reference_at"])
    code, st = job({"op": "meta", "capture": cid, "reference": "yes"})
    check("... only true or false", st["state"] == "stopped" and "reference" in st["error"])
    code, st = job({"op": "meta", "capture": cid, "reference": False})
    m = sidecar(f"widget-wars/{cid}.json")
    check("... and unmarked, the time cleared", m["reference"] is False and m["reference_at"] is None)
    code, st = job({"op": "meta", "capture": cid, "machine": "gizmo-galaxy"})
    check("FILE UNDER: the pair moves, the id stays, the sidecar follows", st["state"] == "done"
          and os.path.exists(f"{ROOT}/gizmo-galaxy/{cid}.sr") and not os.path.exists(f"{ROOT}/widget-wars/{cid}.sr")
          and sidecar(f"gizmo-galaxy/{cid}.json")["machine"] == "gizmo-galaxy"
          and not os.path.exists(f"{ROOT}/widget-wars/{cid}.json"))
    code, st = job({"op": "meta", "capture": cid, "machine": ""})
    check("... and back to no machine", os.path.exists(f"{ROOT}/_unassigned/{cid}.sr"))
    os.makedirs(f"{ROOT}/widget-wars", exist_ok=True)
    shutil.copy(f"{ROOT}/_unassigned/{cid}.sr", f"{ROOT}/widget-wars/{cid}.sr")
    before = sha(f"{ROOT}/_unassigned/{cid}.sr")
    code, st = job({"op": "meta", "capture": cid, "machine": "widget-wars"})
    check("a move onto a file of the same id is refused, nothing overwritten", st["state"] == "stopped"
          and os.path.exists(f"{ROOT}/_unassigned/{cid}.sr") and sha(f"{ROOT}/_unassigned/{cid}.sr") == before)
    os.remove(f"{ROOT}/widget-wars/{cid}.sr")
    for bad, why in (({"capture": "../../etc/passwd"}, "bad request"), ({"capture": "20991231_000000"}, "no capture"),
                     ({"capture": cid, "machine": "../x"}, "bad request"), ({"capture": cid, "preset": "nope"}, "bad request"),
                     ({"capture": cid, "label": 5}, "bad request")):
        code, st = job(dict({"op": "meta"}, **bad))
        check(f"meta refused: {json.dumps(bad)[:48]}", st["state"] == "stopped" and why in st["error"])

    print("import (the laptop's captures):")
    src = f"{T}/laptop"
    os.makedirs(src)
    for f in os.listdir(FIX):
        shutil.copy(os.path.join(FIX, f), src)
    n = sum(f.endswith(".sr") for f in os.listdir(FIX))                   # every fixture is a laptop capture
    with open(f"{src}/20261206_000000_EXAMPLE-t2-healthy.json") as f:      # the laptop tool wrote its own machine
        j = json.load(f)
    j["machine"] = "a-machine-this-pi-lacks"
    with open(f"{src}/20261206_000000_EXAMPLE-t2-healthy.json", "w") as f:
        json.dump(j, f)
    with open(f"{src}/20261207_101010_junk.sr", "wb") as f:
        f.write(b"not a capture")
    shutil.copy(f"{FIX}/20261206_222102.sr", f"{src}/my capture.sr")
    sums = {f: sha(f"{src}/{f}") for f in os.listdir(src)}
    mtimes = {f: os.stat(f"{src}/{f}").st_mtime_ns for f in os.listdir(src)}

    def imp(*a):
        r = subprocess.run(["python3", TOOL, "import", src] + list(a), capture_output=True, text=True, env=env(), timeout=60)
        return r.returncode, r.stdout + r.stderr

    before = tree()
    code, out = imp("--dry-run")
    check("--dry-run says what it would do and copies nothing", "would import 20261206_222102 -> _unassigned" in out
          and tree() == before)
    code, out = imp()
    check(f"{n} imported, the junk one BAD (exit 1), the non-id name skipped", code == 1 and f"{n} imported" in out
          and "BAD      20261207_101010_junk" in out and "my capture.sr: not a capture id" in out)
    check("widget-wars examples filed under it (a roster slug)", os.path.exists(f"{ROOT}/widget-wars/20261206_000001_EXAMPLE-t2-dead-adc.sr"))
    m = sidecar("_unassigned/20261206_000000_EXAMPLE-t2-healthy.json")
    check("a machine this Pi's roster lacks: _unassigned, said, and kept as laptop_machine",
          m["machine"] == "" and m["laptop_machine"] == "a-machine-this-pi-lacks" and "isn't in this Pi's roster" in out)
    m = sidecar("_unassigned/20261206_222102.json")
    check("sidecar: source laptop, the laptop's clock kept, its notes kept, the import recorded",
          m["source"] == "laptop" and m["clock"] == "host" and m["notes"].startswith("Real, 12-06") and m["imported"]["at"])
    check("the bytes are the laptop's", sha(f"{ROOT}/_unassigned/20261206_222102.sr") == sha(f"{FIX}/20261206_222102.sr"))
    check("no part files left behind", not [p for p in tree() if p.endswith(".part")])
    code, out = imp()
    check("again: every one skipped as already in the archive", "0 imported" in out
          and out.count("already in the archive") == n)
    check("the source files are exactly as they were", {f: sha(f"{src}/{f}") for f in os.listdir(src)} == sums
          and {f: os.stat(f"{src}/{f}").st_mtime_ns for f in os.listdir(src)} == mtimes and len(sums) == len(os.listdir(src)))
    src2 = f"{T}/laptop2"
    os.makedirs(src2)
    shutil.copy(f"{FIX}/20261206_221855.sr", f"{src2}/20261208_120000.sr")        # an .sr with no sidecar
    code, out = subprocess.run(["python3", TOOL, "import", src2, "--machine", "gizmo-galaxy"], capture_output=True,
                               text=True, env=env(), timeout=60).returncode, ""
    m = sidecar("gizmo-galaxy/20261208_120000.json")
    check("--machine files them under it; an .sr with no sidecar gets one from the file", code == 0
          and m["samplerate"] == 4_000_000 and m["samples"] == 400_000 and m["source"] == "laptop")
    r = subprocess.run(["python3", TOOL, "import", src2, "--machine", "not-on-the-roster"], capture_output=True, text=True,
                       env=env(), timeout=60)
    check("--machine that isn't on the roster: refused", r.returncode == 2 and "isn't in the roster" in r.stderr)

    print("report (Task 7's cross-check, on synthetic captures clipped as the owner's Dec 9 ones were):")
    real = shutil.which("sigrok-cli")
    if not real:
        print("  skip  (no sigrok-cli to read the captures: apt install sigrok-cli)")
    else:
        report_section(real)

    print("HUNT (LOGIC v4b, P1; real sigrok-cli reads each capture back):")
    if not real:
        print("  skip  (no sigrok-cli to read the captures)")
    else:
        hunt_section(real)

    print(f"\n{passed} passed, {failed} failed")
    shutil.rmtree(T, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

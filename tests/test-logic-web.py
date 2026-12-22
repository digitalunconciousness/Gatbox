#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""gatbox-web's LOGIC API (backend/gatboxweb/logic.py) against a real gatbox-web on a spare port, tools/gatbox-logic as
the job (a runner thread stands in for gatbox-logic.path), tests/fake-sigrok-cli for the analyzer and a fake sysfs
for its USB presence. No analyzer, temp dirs only, invented machines.
    python3 tests/test-logic-web.py        (bash tests/test-logic.sh runs it)
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(REPO, "tests/fixtures/logic")
FAKE = os.path.join(REPO, "tests/fake-sigrok-cli")
T = tempfile.mkdtemp(prefix="gatbox-logic-web-")
ROOT, SPOOL, DATA, USB = f"{T}/logic", f"{T}/spool", f"{T}/data", f"{T}/usb"
REAL = shutil.which("sigrok-cli")
PORT = 8094
B = f"http://127.0.0.1:{PORT}"
HEALTHY, DEAD, I2C, PWM, SCAN = ("20261206_000000_EXAMPLE-t2-healthy", "20261206_000001_EXAMPLE-t2-dead-adc",
                                 "20261206_000002_EXAMPLE-i2c", "20261206_222102", "20261206_222425")
CYC_OK, CYC_DEAD = "20261209_000000_EXAMPLE-t2-cycle-healthy", "20261209_000001_EXAMPLE-t2-cycle-dead"
FLAT = "20261206_221855"          # the 12-06 bring-up before the PWM started: not one edge on any channel
passed = failed = 0


def check(name, ok):
    global passed, failed
    passed, failed = (passed + 1, failed) if ok else (passed, failed + 1)
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}")


def call(method, path, body=None, base=B, headers=None, raw=False):
    hd = dict({"Content-Type": "application/json"} if body is not None else {}, **(headers or {}))
    req = urllib.request.Request(base + path, method=method, headers=hd,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read()
            return r.status, (data if raw else json.loads(data)), dict(r.headers)
    except urllib.error.HTTPError as e:
        data = e.read()
        try:
            return e.code, json.loads(data or b"null"), dict(e.headers)
        except ValueError:
            return e.code, data, dict(e.headers)


def plug(present=True, firmware=True):
    """The analyzer in the fake sysfs, as the Pi showed it before and after sigrok loaded fx2lafw (Task 0b)."""
    d = f"{USB}/1-1"
    shutil.rmtree(d, ignore_errors=True)
    if present:
        os.makedirs(d)
        for k, v in (("idVendor", "0925"), ("idProduct", "3881")) + (
                (("manufacturer", "sigrok"), ("product", "fx2lafw")) if firmware else ()):
            open(f"{d}/{k}", "w").write(v + "\n")


def lan_addr():
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"], capture_output=True, text=True).stdout
        return next((ln.split()[3].split("/")[0] for ln in out.splitlines() if len(ln.split()) > 3), None)
    except (FileNotFoundError, OSError):
        return None


def setup():
    for d in (ROOT + "/widget-wars", ROOT + "/_unassigned", SPOOL, DATA, USB, f"{T}/ctrl", f"{T}/cache", f"{T}/log",
              f"{T}/run", f"{T}/dump", f"{T}/disk"):
        os.makedirs(d, exist_ok=True)
    for f in ("profiles.json", "gatbox-machine-specs.json", "eproms.json", "gatbox-logic-presets.json"):
        shutil.copy(os.path.join(REPO, "data", f), DATA)
    json.dump({"meta": {}, "video_games": [{"slug": "widget-wars", "name": "Widget Wars", "platform": "x"},
                                           {"slug": "gizmo-galaxy", "name": "Gizmo Galaxy", "platform": "x"}],
               "pinball": []}, open(f"{DATA}/gatbox-barcade-roster.json", "w"))
    for cid, folder in ((HEALTHY, "widget-wars"), (DEAD, "widget-wars"), (I2C, "_unassigned"), (PWM, "_unassigned"),
                        (SCAN, "_unassigned"), (CYC_OK, "widget-wars"), (CYC_DEAD, "widget-wars"), (FLAT, "_unassigned")):
        for ext in (".sr", ".json"):
            shutil.copy(os.path.join(FIX, cid + ext), os.path.join(ROOT, folder))
    os.symlink("/etc/hostname", f"{ROOT}/_unassigned/20260101_000000_out.sr")     # a link out of the archive
    plug()


def main():
    if not REAL:
        # The analyzer is faked, but reading a capture is sigrok-cli's work (libsigrok's input modules and decoders), and
        # the waveform, checks and decodes are what these tests are about. CI installs it (.github/workflows/tests.yml).
        print("skip  (no sigrok-cli on this host: apt install sigrok-cli)")
        sys.exit(0)
    with socket.socket() as so:
        if so.connect_ex(("127.0.0.1", PORT)) == 0:
            raise SystemExit(f"port {PORT} is in use")
    setup()
    env = dict(os.environ, GATBOX_WEB_PORT=str(PORT), GATBOX_SYNC_STATE=f"{T}/no-hub", STATE_DIRECTORY=f"{T}/ctrl",
               CACHE_DIRECTORY=f"{T}/cache", GATBOX_LOGDIR=f"{T}/log", GATBOX_RUNDIR=f"{T}/run", GATBOX_DATA=DATA,
               GATBOX_DUMP_SPOOL=f"{T}/dump", GATBOX_DISK_SPOOL=f"{T}/disk", GATBOX_LOGIC=ROOT, GATBOX_LOGIC_SPOOL=SPOOL,
               GATBOX_SIGROK=FAKE, FAKE_SIGROK_REAL=REAL or "", GATBOX_SYS_USB=USB, MPLCONFIGDIR=f"{T}/cache/mpl",
               GATBOX_WEB_HEARTBEAT="1", GATBOX_DISK_SEND_STATE=f"{T}/send")
    web = subprocess.Popen(["python3", os.path.join(REPO, "backend/gatbox-web")], env=env,
                           stdout=open(f"{T}/web.log", "w"), stderr=subprocess.STDOUT)
    stop, hold = threading.Event(), threading.Event()

    def runner():                                   # gatbox-logic.path: a request appears -> gatbox-logic --job
        while not stop.is_set():
            if not hold.is_set() and os.path.exists(f"{SPOOL}/request.json"):
                subprocess.run(["python3", os.path.join(REPO, "tools/gatbox-logic"), "--job", f"{SPOOL}/request.json",
                                "--status", f"{SPOOL}/status.json"],
                               env=dict(env, GATBOX_API=B), capture_output=True, timeout=60)
            time.sleep(0.1)
    threading.Thread(target=runner, daemon=True).start()

    def settle():
        for _ in range(150):
            code, st, _ = call("GET", "/api/logic/status")
            if not st["busy"] and st["status"] and st["status"].get("state") in ("done", "stopped"):
                return st
            time.sleep(0.1)
        return st

    try:
        for _ in range(80):
            try:
                call("GET", "/kiosk/state")
                break
            except OSError:
                time.sleep(0.1)

        print("status, presets, the list:")
        code, st, _ = call("GET", "/api/logic/status")
        check("status: the lengths measured on the Pi per rate (10 s up to 16 MHz, 2 s at 24 MHz), the analyzer seen in sysfs",
              code == 200 and max(st["rates"]) == 24_000_000 and max(st["durations_ms"]) == 10000
              and st["max_ms"] == {"1000000": 10000, "2000000": 10000, "4000000": 10000, "8000000": 10000,
                                   "12000000": 10000, "16000000": 10000, "24000000": 2000}
              and st["max_samples"] == 160_000_000 and st["usb"] == {"present": True, "usb_id": "0925:3881",
                                                                      "product": "fx2lafw", "firmware": True})
        check("... no scan yet, nothing queued, sigrok-cli's version, the spool there",
              st["scan"] is None and st["device"] is None and not st["busy"] and st["sigrok"] == "sigrok-cli 0.7.2"
              and st["spool"])
        code, p, _ = call("GET", "/api/logic/presets")
        check("presets from data/", code == 200 and {"adc0844", "i2c", "uart", "blank"} <= set(p))
        code, rows, _ = call("GET", "/api/logic/captures")
        check("every capture, newest first; the link out of the archive is not one",
              code == 200 and [r["id"] for r in rows] == [CYC_DEAD, CYC_OK, SCAN, PWM, FLAT, I2C, DEAD, HEALTHY])
        code, rows, _ = call("GET", "/api/logic/captures?machine=widget-wars")
        check("?machine=: that machine's only, the machine from its folder",
              [(r["id"], r["machine"]) for r in rows] == [(x, "widget-wars") for x in (CYC_DEAD, CYC_OK, DEAD, HEALTHY)])
        code, rows, _ = call("GET", "/api/logic/captures?machine=unassigned")
        check("?machine=unassigned: the ones filed under none", [r["id"] for r in rows] == [SCAN, PWM, FLAT, I2C])
        check("?machine=../x -> 400", call("GET", "/api/logic/captures?machine=../x")[0] == 400)

        print("reading a capture (gatbox-web runs sigrok-cli -i itself):")
        code, s, _ = call("GET", f"/api/logic/capture/{HEALTHY}")
        done = s["checks"][0]
        check("T2 healthy: 60 conversions, 60 PASS", code == 200 and (done["a_count"], done["pass"], done["fail"]) == (60, 60, 0))
        code, s, _ = call("GET", f"/api/logic/capture/{DEAD}")
        check("T2 dead ADC: 60 FAIL", code == 200 and (s["checks"][0]["pass"], s["checks"][0]["fail"]) == (0, 60))
        check("... and the preset's expectation says which line didn't move", s["quiet"] is False
              and [i["signal"] for i in s["issues"]] == ["/INTR"] and "/INTR should move but is stuck" in s["issues"][0]["text"])
        check("... and its READINGS, from its preset (a v1 sidecar has none): no data line on that clip, said so",
              [(r["name"], r["error"], r["n"]) for r in s["readings"]]
              == [("Result", "no data line is clipped", 0), ("Channel select", "no data line is clipped", 0)]
              and s["expect"]["/WR"] == "moves" and s["pins"] == {})
        c0 = s["checks"][0]
        check("v4a: the FAIL's next steps, the preset's own words first, then the table's; the limit's source in words",
              c0["kind"] == "check_fail" and c0["next"][0]["why"] == "" and len(c0["next"]) >= 2
              and "SNAS523D" in (c0.get("source_text") or "") and "page 4" in c0["source_text"])
        check("... the stuck line's next step names it, and the expectations say where they come from",
              "/INTR" in s["issues"][0]["next"][0]["do"] and s["expect_source_text"].startswith("a GATBOX default"))
        code, s, _ = call("GET", f"/api/logic/capture/{FLAT}")
        check("not one edge anywhere: quiet (the tab's banner: board off, or every hook off?)",
              code == 200 and s["quiet"] is True and {v["state"] for v in s["lines"].values()} == {"low", "high"})
        code, s, _ = call("GET", f"/api/logic/capture/{CYC_OK}")
        r = s["readings"][0] if code == 200 and s["readings"] else {}
        check("T2 cycle, a sweep on a working board: four named slots that move, DB0 left off (each value may be 1 more)",
              [x["name"] for x in r.get("slots", [])] == ["Gun 1 X", "Gun 1 Y", "Gun 2 X", "Gun 2 Y"]
              and all(x["spread"] > 50 for x in r["slots"]) and r["flags"] == [] and r["missing_weight"] == 1
              and s["pins"]["/WR"] == 19 and s["checks"] == [])
        code, s, _ = call("GET", f"/api/logic/capture/{CYC_DEAD}")
        check("T2 cycle, a dead ADC: ALL ZERO, every line STUCK 0",
              code == 200 and s["readings"][0]["flags"] == ["ALL ZERO"]
              and {b["stuck"] for b in s["readings"][0]["bits"]} == {0})
        code, s, _ = call("GET", f"/api/logic/capture/{PWM}")
        check("the Pi's PWM: 1000.3 Hz on D0, 400 000 samples, the laptop tool's shape",
              code == 200 and abs(s["measure"]["D0"]["freq"] - 1000.3) < 0.1 and s["nsamples"] == 400_000
              and {"meta", "samplerate", "nsamples", "duration_s", "order", "measure", "checks", "readings", "pins",
                   "expect"} <= set(s)
              and s["truncated"] is False)
        code, v, _ = call("GET", f"/api/logic/view/{PWM}?a=0&b=4000&px=500")
        check("view: a window of the waveform", code == 200 and isinstance(v, dict) and v)
        check("view: a, b that aren't numbers -> 400",
              [call("GET", f"/api/logic/view/{PWM}?a={x}")[0] for x in ("x", "nan", "inf")] == [400, 400, 400])
        check("an id that isn't one -> 400, an unknown one -> 404",
              [call("GET", f"/api/logic/capture/{x}")[0] for x in ("..%2F..%2Fetc", "20991231_000000")] == [400, 404])
        check("a .sr linked to outside the archive: not found", call("GET", "/api/logic/capture/20260101_000000_out")[0] == 404)

        print("decode:")
        code, d, _ = call("POST", f"/api/logic/decode/{I2C}", {"spec": "i2c:scl=D1:sda=D0"})
        check("the I2C example: writes to 40, 41, 70",
              code == 200 and [l["text"].split(": ")[-1] for l in d["lines"] if "Address" in l["text"]] == ["40", "41", "70"])
        code, d, _ = call("POST", f"/api/logic/decode/{SCAN}", {"spec": "i2c:scl=D1:sda=D0"})
        check("the real bus scan: 112 addresses, 112 NACKs",
              code == 200 and sum("Address" in l["text"] for l in d["lines"]) == 112
              and sum(l["text"].endswith("NACK") for l in d["lines"]) == 112)
        check("a spec that isn't one (a shell, an option) -> 400",
              [call("POST", f"/api/logic/decode/{I2C}", {"spec": s})[0] for s in ("i2c; rm -rf /", "-O", "")] == [400, 400, 400])
        code, d, _ = call("POST", f"/api/logic/decode/{I2C}", {"spec": "nosuchdecoder"})
        check("a decoder sigrok hasn't got -> 400 with sigrok's words", code == 400 and "decoder" in d["error"])

        print("the .sr for PulseView:")
        code, body, hd = call("GET", f"/logic/{PWM}.sr", raw=True)
        check("the file itself, as an attachment", code == 200 and body == open(os.path.join(FIX, PWM + ".sr"), "rb").read()
              and f'filename="{PWM}.sr"' in hd.get("Content-Disposition", ""))
        check("a link out of the archive, a bad id, an unknown id: never served",
              [call("GET", f"/logic/{x}.sr", raw=True)[0] for x in ("20260101_000000_out", "..%2Fx", "20991231_000000")]
              == [404, 400, 404])

        print("EXPORT: VCD and CSV (v4a B1):")
        code, body, hd = call("GET", f"/logic/{CYC_OK}.vcd", raw=True)
        txt = body.decode() if code == 200 else ""
        check("VCD: an attachment, the capture's UTC time for $date, a $comment naming the capture",
              code == 200 and f'filename="{CYC_OK}.vcd"' in hd.get("Content-Disposition", "")
              and txt.startswith("$date 2026-12-09T00:00:00 (no time zone recorded) $end") and f"capture: {CYC_OK}" in txt
              and "machine: widget-wars" in txt)
        check("... the signal names in the $var lines, sigrok's body as it was", "$var wire 1 ! /WR $end" in txt
              and "$var wire 1 ( DB7 $end" in txt and "\n#0 1! 1\" 1# 1$ 1% 1& 1' 1(\n" in txt)
        code, body, hd = call("GET", f"/logic/{CYC_OK}.vcd?names=0", raw=True)
        check("?names=0 keeps D0 to D7", code == 200 and b"$var wire 1 ! D0 $end" in body and b"/WR" not in body)
        code, body, hd = call("GET", f"/logic/{CYC_OK}.csv", raw=True)
        rows = [r for r in body.decode().splitlines() if not r.startswith("#")] if code == 200 else []
        check("CSV: a header row of the names, then the first row at sample 0 (sigrok's own CSV says 1 sample late)",
              code == 200 and hd.get("Content-Type", "").startswith("text/csv")
              and rows[:3] == ["sample,time_s,/WR,DB1,DB2,DB3,DB4,DB5,DB6,DB7", "0,0.000000000,1,1,1,1,1,1,1,1",
                               "58,0.000014500,1,0,0,1,1,1,0,0"])
        check("... one row per change: as many rows as the VCD has times with a change", len(rows) - 1 == sum(
            1 for l in txt.splitlines() if l.startswith("#") and len(l.split()) > 1))
        bad = os.path.join(ROOT, "_unassigned", "20261222_000000_damaged.sr")
        open(bad, "wb").write(b"not a capture")
        code, d, _ = call("GET", "/logic/20261222_000000_damaged.csv")
        os.unlink(bad)
        check("a file sigrok can't read: an error with sigrok's own words, not an empty download",
              code == 500 and "sigrok-cli couldn't read" in d.get("error", ""))
        check("a link out of the archive, a bad id, an unknown id: never exported",
              [call("GET", f"/logic/{x}.{e}", raw=True)[0] for x in ("20260101_000000_out", "..%2Fx", "20991231_000000")
               for e in ("vcd", "csv")] == [404, 404, 400, 400, 404, 404])

        print("KNOWN GOOD, COMPARE and a capture's RECORD (v3):")
        code, c, _ = call("GET", f"/api/logic/compare/{CYC_DEAD}")
        check("no known-good capture yet: nothing to compare with", code == 200 and c == {"ref": None, "refs": [], "result": None})
        code, r, _ = call("POST", f"/api/logic/meta/{CYC_OK}", {"reference": True})
        st = settle()
        check("KNOWN GOOD goes through the job (a meta edit)", code == 202 and st["status"]["state"] == "done")
        code, c, _ = call("GET", f"/api/logic/compare/{CYC_DEAD}?list=1")
        check("?list=1 names the reference and compares nothing", code == 200 and c["ref"]["id"] == CYC_OK
              and [x["id"] for x in c["refs"]] == [CYC_OK] and c["result"] is None)
        code, c, _ = call("GET", f"/api/logic/compare/{CYC_DEAD}")
        res = c.get("result") or {}
        check("the dead ADC against the healthy board: DIFFERS, ALL ZERO said once, the slots' ranges side by side",
              code == 200 and res.get("verdict") == "DIFFERS" and res.get("bad") == 1
              and any(f["text"].endswith("ALL ZERO here, not on the known-good board") for f in res.get("findings", []))
              and len(res.get("ranges") or []) == 4)
        code, c, _ = call("GET", f"/api/logic/compare/{CYC_OK}")
        check("a known-good capture isn't compared with itself", code == 200 and c["ref"] is None)
        check("?ref= that isn't a known-good capture -> 404; a bad id -> 400",
              [call("GET", f"/api/logic/compare/{x}")[0] for x in (f"{CYC_DEAD}?ref={HEALTHY}", "..%2Fx")] == [404, 400])
        code, rows, _ = call("GET", "/api/logic/captures")
        row = {r["id"]: r for r in rows}
        check("the list says which is known good, and no archive state means no ARCHIVED word at all",
              row[CYC_OK]["reference"] is True and not row[CYC_DEAD].get("reference") and row[CYC_OK]["archived"] is None)
        os.makedirs(f"{T}/send", exist_ok=True)
        json.dump({"result": "sent", "captures": {CYC_OK: {"stored": True, "sha256": "0" * 64},
                                                  CYC_DEAD: {"stored": False}}}, open(f"{T}/send/state.json", "w"))
        rows = {r["id"]: r for r in call("GET", "/api/logic/captures")[1]}
        check("gatbox-disk-send's state: ARCHIVED for the one the archive stored, not for the rest",
              (rows[CYC_OK]["archived"], rows[CYC_DEAD]["archived"], rows[HEALTHY]["archived"]) == (True, False, False))
        code, rec, _ = call("GET", f"/api/record?kind=logic&id={CYC_DEAD}")
        secs = {x["title"]: {r["label"]: r for r in x["rows"]} for x in rec.get("sections", [])} if code == 200 else {}
        check("RECORD: a capture's record, its sections in order",
              code == 200 and rec["kind"] == "logic" and [x["title"] for x in rec["sections"]][:2] == ["THE BOARD", "THE CAPTURE"]
              and list(secs)[-1] == "ON THE BENCH" and "READINGS" in secs and "KNOWN GOOD" in secs)
        kg = secs.get("KNOWN GOOD", {})
        check("... KNOWN GOOD names the reference and says DIFFERS", "Compared with" in kg and kg.get("Verdict", {}).get("value", "")
              .startswith("DIFFERS") and kg["Verdict"]["ok"] is False)
        cap = secs.get("THE CAPTURE", {})
        check("... the capture's facts: rate, the archive's word, no trigger", "4 MHz" in str(cap.get("Rate", {}).get("value"))
              and cap.get("Archive", {}).get("value") == "not on the archive yet"
              and str(cap.get("Trigger", {}).get("value", "")).startswith("none"))
        check("... and the bench's blanks are blanks", all(r["value"] is None for r in secs.get("ON THE BENCH", {}).values()))
        check("... and READINGS says how each set is read, and where that comes from", "  Read as" in secs.get("READINGS", {}))
        code, rec, _ = call("GET", f"/api/record?kind=logic&id={CYC_OK}")
        kg = {r["label"]: r for x in rec.get("sections", []) if x["title"] == "KNOWN GOOD" for r in x["rows"]}
        check("the known-good capture's own record says it is the reference", code == 200 and any(
            "this capture is the known-good one" in str(r.get("value")) for r in kg.values()))
        check("a record of a capture that isn't there -> 404, a bad id -> 400",
              [call("GET", f"/api/record?kind=logic&id={x}")[0] for x in ("20991231_000000", "..%2Fx")] == [404, 400])
        json.dump({"result": "off"}, open(f"{T}/send/state.json", "w"))
        check("an archive switched off: no ARCHIVED word", all(r["archived"] is None for r in call("GET", "/api/logic/captures")[1]))

        print("TRIGGER (v3):")
        code, st, _ = call("GET", "/api/logic/status")
        check("status lists the trigger's choices", (st.get("trigger_pre"), st.get("trigger_wait_s")) == ([0, 10, 25, 50], [5, 10, 30, 60]))
        bad = [call("POST", "/api/logic/capture", {"rate": 4_000_000, "ms": 100, "trigger": t})[0]
               for t in ({"ch": "D8", "edge": "rise"}, {"ch": "D0", "edge": "both"}, {"ch": "D0", "edge": "rise", "pre": 33}, "D0=r")]
        check("a trigger that isn't one -> 400 each, nothing queued", bad == [400] * 4 and not call("GET", "/api/logic/status")[1]["busy"])
        code, req, _ = call("POST", "/api/logic/capture", {"rate": 4_000_000, "ms": 100, "channels": {"D1": "/RD"},
                                                           "trigger": {"ch": "D1", "edge": "rise", "pre": 10, "wait_s": 30}})
        st = settle()
        tid = ((st["status"] or {}).get("result") or {}).get("id", "")
        check("a good one is queued with its trigger, named from the clip map, and the job files it",
              code == 202 and req["trigger"] == {"ch": "D1", "signal": "/RD", "edge": "rise", "pre": 10, "wait_s": 30}
              and st["status"]["state"] == "done" and tid)
        code, s, _ = call("GET", f"/api/logic/capture/{tid}")
        check("... its summary carries the trigger and where it is in the file (or None: the fake doesn't trigger)",
              code == 200 and s["meta"]["trigger"]["signal"] == "/RD" and "trigger_at" in s and "trigger_s" in s)
        code, rows, _ = call("GET", "/api/logic/captures")
        check("... and the list row says it was triggered", any(r["id"] == tid and r.get("trigger") for r in rows))
        code, rec, _ = call("GET", f"/api/record?kind=logic&id={tid}")
        trow = {r["label"]: r for x in rec.get("sections", []) if x["title"] == "THE CAPTURE" for r in x["rows"]}.get("Trigger", {})
        check("... and its RECORD says what it waited for", str(trow.get("value", "")).startswith("when /RD rises, 10 % before it"))

        print("HUNT, STOP, glitch search and the overlay (v4b):")
        code, st, _ = call("GET", "/api/logic/status")
        check("status lists HUNT's stops and caps", st["hunt"] == {"stops": ["check", "expect", "flags", "compare"],
                                                                   "max_min": 30, "max_n": 500, "stopping": False})
        bad = [call("POST", "/api/logic/hunt", dict({"rate": 4_000_000, "ms": 100}, **b))[0]
               for b in ({"stop_on": []}, {"stop_on": ["nope"]}, {"max_min": 31}, {"max_n": 0}, {"ms": 7})]
        check("a HUNT that isn't one -> 400 each, nothing queued", bad == [400] * 5 and not call("GET", "/api/logic/status")[1]["busy"])
        code, r, _ = call("POST", "/api/logic/hunt", {"rate": 4_000_000, "ms": 100, "stop_on": ["compare"], "ref": "20991231_000000"})
        check("COMPARE against a capture that isn't KNOWN GOOD -> 409", code == 409)
        check("STOP with no HUNT running -> 409", call("POST", "/api/logic/stop", {})[0] == 409)
        hold.set()
        code, req, _ = call("POST", "/api/logic/hunt", {"rate": 4_000_000, "ms": 100, "max_n": 2, "stop_on": ["check", "compare"]})
        check("a good HUNT is queued with its stops, its caps and the known-good capture COMPARE would use",
              code == 202 and req["op"] == "hunt" and req["stop_on"] == ["check", "compare"] and (req["max_min"], req["max_n"]) == (30, 2)
              and req["ref"] == CYC_OK)
        check("... and while it holds the analyzer, a capture is refused",
              call("POST", "/api/logic/capture", {"rate": 4_000_000, "ms": 100})[0] == 409)
        os.replace(f"{SPOOL}/request.json", f"{SPOOL}/running.json")            # as the job takes it
        code, r, _ = call("POST", "/api/logic/stop", {})
        check("STOP while it runs: 200, stop.json for the job, and status says it is stopping",
              code == 200 and os.path.exists(f"{SPOOL}/stop.json") and call("GET", "/api/logic/status")[1]["hunt"]["stopping"])
        os.remove(f"{SPOOL}/running.json")
        os.remove(f"{SPOOL}/stop.json")
        hold.clear()
        if REAL:
            code, req, _ = call("POST", "/api/logic/hunt", {"rate": 4_000_000, "ms": 100, "max_n": 2})
            st = settle()
            res = (st["status"] or {}).get("result") or {}
            check("a HUNT through the job: 2 good captures, the cap, the last one filed and its sidecar says so",
                  st["status"]["state"] == "done" and res.get("hunt", {}).get("stopped_by") == "cap"
                  and call("GET", f"/api/logic/capture/{res.get('id')}")[1]["meta"]["hunt"]["role"] == "last")
        if REAL:
            sys.path.insert(0, os.path.join(REPO, "backend"))
            from gatboxlib import logicio as LIO
            e = list(LIO.load(f"{ROOT}/_unassigned/{CYC_OK}.sr" if os.path.exists(f"{ROOT}/_unassigned/{CYC_OK}.sr")
                              else next(os.path.join(d, f) for d, _, fs in os.walk(ROOT) for f in fs if f == CYC_OK + ".sr")
                              ).channels["D0"]["edges"])
            widths = [b - a for a, b in zip(e, e[1:])]
            code, g, _ = call("GET", f"/api/logic/glitches/{CYC_OK}?ch=D0&under_ns=6e10")
            check("glitch search, wider than anything: every pulse between two edges of /WR, as the parsed capture has them",
                  code == 200 and g["signal"] == "/WR" and g["found"] == len(widths) and g["samplerate"] == 4_000_000)
            w = sorted(widths)[len(widths) // 2]
            code, g, _ = call("GET", f"/api/logic/glitches/{CYC_OK}?ch=D0&under_ns={w * 250}")
            check("... at a width: only the pulses shorter than it", g["found"] == sum(1 for x in widths if x < w))
            check("... narrower than one sample: none", call("GET", f"/api/logic/glitches/{CYC_OK}?ch=D0&under_ns=1")[1]["found"] == 0)
        check("glitches: a bad line or width -> 400, a capture that isn't there -> 404",
              [call("GET", f"/api/logic/glitches/{x}")[0] for x in (f"{CYC_OK}?ch=D9&under_ns=5", f"{CYC_OK}?ch=D0&under_ns=0",
                                                                    "20991231_000000?ch=D0&under_ns=5")] == [400, 400, 404])
        code, o, _ = call("GET", f"/api/logic/overlay/{CYC_DEAD}")
        check("overlay: the known-good capture, how they line up, and its lines under this one's by name",
              code == 200 and o["ref"]["id"] == CYC_OK and o["how"] in ("trigger", "edge", "start") and o["map"].get("D0") == "D0"
              and o["ref_rate"] == 4_000_000 and isinstance(o["offset_s"], float))
        check("overlay of the known-good capture itself, with no other one -> 404",
              call("GET", f"/api/logic/overlay/{CYC_OK}")[0] == 404)

        print("a capture through the job:")
        bad = [call("POST", "/api/logic/capture", b)[0] for b in (
            {"rate": 5_000_000, "ms": 100}, {"rate": 4_000_000, "ms": 3000}, {"rate": 4_000_000, "ms": 100, "preset": "nope"},
            {"rate": 4_000_000, "ms": 100, "machine": "nope"}, {"rate": 4_000_000, "ms": 100, "label": "x" * 81},
            {"rate": 4_000_000, "ms": 100, "channels": ["D0"]})]
        check("a rate or length off the list, an unknown preset, machine, a long label, bad channels -> 400s and a 404",
              bad == [400, 400, 400, 404, 400, 400])
        code, r, _ = call("POST", "/api/logic/capture", {"rate": 24_000_000, "ms": 5000})
        check("24 MHz for 5 s, past what the Pi returned whole at that rate -> 400, saying so (C5), nothing queued",
              code == 400 and "24 MHz holds 2 s at most" in r["error"] and not call("GET", "/api/logic/status")[1]["busy"])
        code, req, _ = call("POST", "/api/logic/capture", {"preset": "i2c", "rate": 4_000_000, "ms": 100, "label": "Gun X",
                                                           "machine": "gizmo-galaxy"})
        check("a good one -> 202, queued for the job", code == 202 and req["op"] == "capture" and req["machine"] == "gizmo-galaxy")
        st = settle()
        res = (st["status"] or {}).get("result") or {}
        check("the job filed it: status says done, with the new id", st["status"]["state"] == "done"
              and res.get("machine") == "gizmo-galaxy" and res.get("id", "").endswith("_gun-x"))
        cid = res.get("id", "")
        code, s, _ = call("GET", f"/api/logic/capture/{cid}")
        check("... and gatbox-web reads it: from the Pi, the preset's decoder and names",
              code == 200 and s["meta"]["source"] == "gatbox" and s["meta"]["decoder"] == "i2c:scl=D1:sda=D0"
              and s["meta"]["channels"].get("D0") == "SDA" and s["meta"]["machine"] == "gizmo-galaxy")
        code, rows, _ = call("GET", "/api/logic/captures?machine=gizmo-galaxy")
        check("... listed under its machine", [r["id"] for r in rows] == [cid])

        print("CLIP CHECK and the channel labels:")
        bad = [call("POST", "/api/logic/clipcheck", b)[0] for b in ({"preset": "nope"}, {"channels": ["D0"]}, [])]
        check("an unknown preset, bad channels, not an object -> 400", bad == [400, 400, 400])
        code, req, _ = call("POST", "/api/logic/clipcheck", {"preset": "adc0844-t2"})
        st = settle()
        cc = st.get("clipcheck") or {}
        check("CLIP CHECK -> 202; its result in the status: D0 moves, and /CS should sit LOW but reads HIGH",
              code == 202 and req["op"] == "clipcheck" and st["status"]["state"] == "done"
              and cc["lines"]["D0"]["state"] == "moving" and cc["lines"]["D3"]["state"] == "high"
              and "/CS should sit LOW but is stuck HIGH: hook off its leg?" in [i["text"] for i in cc["issues"]]
              and st["clipcheck_fresh_s"] == 600 and isinstance(cc.get("age_s"), int) and 0 <= cc["age_s"] < 60)
        check("... and nothing filed", [r["id"] for r in call("GET", "/api/logic/captures?machine=gizmo-galaxy")[1]] == [cid])
        check("the labels: 1 to 8 unless she says otherwise", call("GET", "/api/logic/status")[1]["labels"] == "1-8")
        code, r, _ = call("POST", "/api/logic/settings", {"labels": "0-7"})
        check("... 0 to 7, kept by gatbox-web (its state dir, not the browser)", code == 200 and r == {"labels": "0-7"}
              and call("GET", "/api/logic/status")[1]["labels"] == "0-7"
              and json.load(open(f"{T}/ctrl/logic-settings.json")) == {"labels": "0-7"})
        check("... anything else -> 400",
              [call("POST", "/api/logic/settings", b)[0] for b in ({"labels": "2-9"}, {}, [])] == [400, 400, 400])
        call("POST", "/api/logic/settings", {"labels": "1-8"})

        hold.set()
        c1 = call("POST", "/api/logic/capture", {"rate": 4_000_000, "ms": 100, "machine": "unassigned"})[0]
        c2, r2, _ = call("POST", "/api/logic/capture", {"rate": 4_000_000, "ms": 100})
        c3 = call("POST", "/api/logic/scan", {})[0]
        c4 = call("POST", f"/api/logic/meta/{cid}", {"notes": "x"})[0]
        check("one job at a time: a second capture, a scan, an edit -> 409 while one is queued",
              (c1, c2, c3, c4) == (202, 409, 409, 409) and "already" in r2["error"])
        hold.clear()
        settle()

        plug(False)
        code, r, _ = call("POST", "/api/logic/capture", {"rate": 4_000_000, "ms": 100})
        check("no analyzer in sysfs: a capture is refused at once, saying so", code == 409 and "plugged in" in r["error"])
        check("... a scan too", call("POST", "/api/logic/scan", {})[0] == 409)
        code, req, _ = call("POST", f"/api/logic/meta/{cid}", {"label": "Gun X axis", "notes": "after the cap swap",
                                                               "machine": "widget-wars"})
        check("... an edit doesn't need it: 202", code == 202 and req["op"] == "meta" and req["machine"] == "widget-wars")
        st = settle()
        code, s, _ = call("GET", f"/api/logic/capture/{cid}")
        check("the job moved it and saved the words; the id stayed",
              st["status"]["state"] == "done" and code == 200 and s["meta"]["machine"] == "widget-wars"
              and s["meta"]["label"] == "Gun X axis" and s["meta"]["notes"] == "after the cap swap"
              and not os.path.exists(f"{ROOT}/gizmo-galaxy/{cid}.sr"))
        bad = [call("POST", f"/api/logic/meta/{cid}", b)[0] for b in (
            {"preset": "nope"}, {}, {"machine": "nope"}, {"label": 7})]
        check("an edit with an unknown preset, nothing in it, an unknown machine, a label that isn't text -> 400 400 404 400",
              bad == [400, 400, 404, 400])
        check("an edit of a capture that isn't there -> 404",
              call("POST", "/api/logic/meta/20991231_000000", {"notes": "x"})[0] == 404)

        print("a scan through the job:")
        plug(True, firmware=False)
        code, st, _ = call("GET", "/api/devices")
        check("/api/devices: the analyzer plugged in, its firmware not running yet",
              code == 200 and st["logic"] == {"present": True, "usb_id": "0925:3881", "product": None, "firmware": False})
        code, _, _ = call("POST", "/api/logic/scan", {})
        st = settle()
        check("SCAN: ready, sigrok's own line for the analyzer (the demo device left out)",
              code == 202 and st["scan"]["state"] == "ready" and st["device"].startswith("fx2lafw:conn=1.3 - Saleae Logic"))

        print("from a phone, and from another site's page:")
        lan = lan_addr()
        if lan:
            base = B.replace("127.0.0.1", lan)
            check("a phone may decode (PHONE_WRITES)",
                  call("POST", f"/api/logic/decode/{I2C}", {"spec": "i2c:scl=D1:sda=D0"}, base=base)[0] == 200)
            code, r, _ = call("POST", f"/api/logic/decode/{I2C}", {"spec": "i2c:scl=D1:sda=D0"}, base=base,
                              headers={"Origin": "http://elsewhere.example"})
            check("... but not when another site's page sends it", code == 403)
        else:
            print("  skip  (this host has no network address to stand in for a phone)")

        print("the live stream:")
        got = []

        def listen():
            try:
                with urllib.request.urlopen(B + "/api/rail/live", timeout=10) as r:
                    for line in r:
                        got.append(line.decode().strip())
                        if got[-1] == "event: logic":
                            return
            except OSError:
                pass
        t = threading.Thread(target=listen, daemon=True)
        t.start()
        time.sleep(0.5)
        call("POST", "/api/logic/scan", {})
        t.join(10)
        settle()
        check("a 'logic' event when the job's spool changes", "event: logic" in got)
    finally:
        stop.set()
        web.terminate()
        web.wait(10)
    in_process()
    if failed:
        print(open(f"{T}/web.log").read()[-3000:])
    shutil.rmtree(T, ignore_errors=True)
    print(f"{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


def in_process():
    """The edge cap and the cache, with gatboxweb.logic imported here (the same archive)."""
    print("the edge cap and the cache:")
    os.environ.update(GATBOX_LOGIC=ROOT, GATBOX_LOGIC_SPOOL=SPOOL, GATBOX_SIGROK=FAKE, FAKE_SIGROK_REAL=REAL,
                      GATBOX_DATA=DATA, STATE_DIRECTORY=f"{T}/ctrl", CACHE_DIRECTORY=f"{T}/cache")
    sys.path.insert(0, os.path.join(REPO, "backend"))
    from gatboxweb import logic as W
    W.MAX_EDGES = 150                                # the PWM capture has 200 edges on D0
    s = W.summary(PWM)
    check("a capture past the cap: the part before it, flagged, every measurement over that part only",
          s["truncated"] is True and 0 < s["nsamples"] < 400_000 and s["measure"]["D0"]["edges"] <= 150)
    W.MAX_EDGES = 500_000
    W._cache.clear()
    first = W.load(HEALTHY)
    check("parsed once, then from the cache", W.load(HEALTHY) is first)
    W.load(DEAD)
    W.load(I2C)
    check("two kept: the oldest goes", list(W._cache) == [DEAD, I2C])
    W.load(DEAD)
    os.utime(f"{ROOT}/_unassigned/{I2C}.sr", (1, 1))
    check("a file that changed is read again", W.load(I2C) is not W._cache.get(DEAD, (0, None))[1]
          and W._cache[I2C][0][2] == 1_000_000_000)


if __name__ == "__main__":
    main()

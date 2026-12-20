#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""WRITES and RECORDS (docs/plans/2026-12-08-write-log-and-records.md): a real gatbox-web on a spare port over an invented burn
log, dump archive, image store and rail session. The merged log (newest first, the filter, a verify-only WRITE and broken lines
left out, the store unplugged), each kind's record with its blanks, the ids the hubs know a burn by, the refusals, and that a
phone reads both.
    python3 tests/test-writelog.py
"""
import hashlib
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))
sys.path.insert(0, os.path.join(REPO, "backend"))
from fakedisk import FakeDisks  # noqa: E402
from gatboxlib import records as R  # noqa: E402
from gatboxlib import writelog as W  # noqa: E402

T = tempfile.mkdtemp(prefix="gatbox-writelog-")
PORT = 8106
passed = failed = 0
procs = []


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok    {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}")


def jget(path, source=None):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60, source_address=(source, 0) if source else None)
    conn.request("GET", path)
    r = conn.getresponse()
    body = r.read()
    conn.close()
    try:
        return r.status, json.loads(body)
    except ValueError:
        return r.status, None


def rows(rec):
    """{section title: {label: row}} (a label that repeats keeps its last row; `all` has every row in order)."""
    out = {}
    for s in rec.get("sections", []):
        out[s["title"]] = {r["label"]: r for r in s["rows"]}
        out[s["title"]]["all"] = s["rows"]
    return out


def dump_sidecar(folder, label, data, **kw):
    sha1 = hashlib.sha1(data).hexdigest()
    name = f"{label}_{sha1[:8]}"
    os.makedirs(f"{T}/roms/{folder}", exist_ok=True)
    with open(f"{T}/roms/{folder}/{name}.bin", "wb") as f:
        f.write(data)
    side = {"part": "27C020@DIP32", "label": label, "machine": folder, "size": len(data), "sha1": sha1,
            "crc32": format(zlib.crc32(data) & 0xFFFFFFFF, "08x"),
            "romident": {"match": True, "matches": [{"rom": "ww-u10.bin", "set": "widgetw", "description": "Widget Wars (rev 2)"}]},
            "reads_compared": 2, "identical": True, "blank": False, "pin_check": "ok", "id_check": "ok",
            "date": "2026-11-01T10:00:00+00:00", "epoch": 1790000300.0, "clock": "ntp",
            "programmer": {"minipro": "0.7.4", "found": "Found T48 00.1.31 (0x13d)"}, "tool": "gatbox-dump"}
    side.update(kw)
    with open(f"{T}/roms/{folder}/{name}.json", "w") as f:
        json.dump(side, f)
    return f"{name}.bin", sha1


def rail_csv(path):
    """Fourteen readings a second apart: in the window, two over the alarm, a power-off, back; and a mark."""
    with open(path, "w") as f:
        f.write("iso_time,epoch,value,unit,flags,uptime_s\n# clock=rtc (RTC-held time; last set from NTP 2026-09-20T23:00:00)\n"
                "# mode=VDC\n# profile=rail-5v\n# window=4.9..5.1 source=machine:widget-wars\n# alarm_hi=5.61\n# machine=widget-wars\n")
        for i, v in enumerate((5.01, 5.01, 5.02, 5.01, 5.20, 6.10, 6.20, 5.02, 5.01, 0.01, 0.01, 5.01, 5.02, 5.01)):
            f.write(f"2026-09-21T00:00:{i:02d},{1790000000 + i},{v},V,DC AUTO,{100 + i}\n")
        f.write("# mark=2026-09-21T00:00:05,1790000005.0,105.0,scan,it just crashed\n")


def main():
    for d in ("log", "run", "ctrl", "cache", "data", "roms"):
        os.makedirs(os.path.join(T, d), exist_ok=True)
    for f in ("profiles.json", "gatbox-machine-specs.json"):
        shutil.copy(os.path.join(REPO, "data", f), f"{T}/data/")
    with open(f"{T}/data/gatbox-barcade-roster.json", "w") as f:
        json.dump({"meta": {}, "video_games": [{"slug": "widget-wars", "name": "Widget Wars", "platform": "x"}], "pinball": []}, f)
    u10, u10_sha1 = dump_sidecar("widget-wars", "U10", bytes(range(32)))
    # the IC17 rules (2026-12-16): a run folder per job, the bench's events after it, SHA-256 and byte order in the sidecar
    for rid, run, events in (("20261216T100000Z_dump", {"op": "dump", "state": "done", "operator": "Tech A", "board_rev": "837-8076"}, []),
                             ("20261216T110000Z_burn", {"op": "burn", "state": "done", "operator": "Tech A", "board_rev": "837-8076",
                                                        "video_at": "clip 2"},
                              [{"epoch": 1790000760.0, "event": "power-on", "result": "works", "video_at": "clip 2 at 05:42",
                                "notes": "boots to the title"},
                               {"epoch": 1790000790.0, "event": "warm-reset", "result": "fails", "notes": "hangs on the logo"}])):
        os.makedirs(f"{T}/roms/_runs/{rid}")
        json.dump(run, open(f"{T}/roms/_runs/{rid}/run.json", "w"))
        with open(f"{T}/roms/_runs/{rid}/events.jsonl", "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
    ic17_data = bytes(range(64))
    ic17, ic17_sha1 = dump_sidecar("widget-wars", "IC17", ic17_data, sha256=hashlib.sha256(ic17_data).hexdigest(),
                                   byte_order_seen="swapped", firmware="00.1.32", run="20261216T100000Z_dump")
    rail_csv(f"{T}/log/rail_20260921_000000.csv")

    burns = [
        {"date": "2026-11-02T10:00:00+00:00", "epoch": 1790000400.0, "state": "verified", "image": f"{T}/roms/widget-wars/{u10}",
         "sha1": u10_sha1, "size": 32, "part": "27C020@DIP32", "vpp": "12.5V", "machine": "widget-wars", "blank_ok": True,
         "armed": {"by": "screen", "at": 1790000390.0, "until": 1790000420.0}, "error": None, "written": True,
         "programmer": {"minipro": "0.7.4", "found": "Found T48 00.1.31 (0x13d)"}, "tool": "gatbox-dump --burn", "order": 412},
        {"epoch": 1790000500.5, "state": "stopped", "image": f"{T}/roms/widget-wars/{u10}", "sha1": u10_sha1, "size": 32,
         "part": "27C020@DIP32", "machine": "widget-wars", "blank_ok": True, "armed": {"by": "screen", "at": 1790000490.0, "until": 1790000520.0},
         "error": "the write failed: Verification failed at 0x0010", "written": True, "tool": "gatbox-dump --burn"},
        {"epoch": 1790000600.0, "state": "stopped", "image": f"{T}/roms/widget-wars/gone.bin", "sha1": None, "size": None,
         "part": "27C020@DIP32", "machine": "widget-wars", "armed": None, "error": "the T48 wasn't found", "tool": "gatbox-dump --burn"},
        {"epoch": 1790000700.0, "state": "verified", "image": f"{T}/roms/widget-wars/{u10}", "sha1": u10_sha1, "size": 32,
         "part": "27C020@DIP32", "machine": "unassigned", "blank_ok": True, "armed": {"by": "terminal", "typed": True}, "written": True,
         "tool": "gatbox-dump --burn"},
        {"epoch": 1790000750.0, "state": "verified", "image": f"{T}/roms/widget-wars/{ic17}", "sha1": ic17_sha1, "size": 64,
         "sha256": hashlib.sha256(ic17_data).hexdigest(), "readback_sha256": [hashlib.sha256(ic17_data).hexdigest()] * 2,
         "preimage_sha256": hashlib.sha256(b"\xff" * 64).hexdigest(), "profile": "segasonic-ic17", "firmware": "00.1.32",
         "expected": [{"what": "MAME sonic/epr-15787c.ic17", "expected": "8f173cd5c7c8", "image": "8f173cd5c7c8", "ok": True}],
         "part": "AM27C1024@DIP40", "machine": "widget-wars", "blank_ok": True, "armed": {"by": "screen", "at": 1790000740.0, "until": 1790000770.0},
         "written": True, "run": "20261216T110000Z_burn", "tool": "gatbox-dump --burn"},
    ]
    with open(f"{T}/roms/burns.jsonl", "w") as f:
        f.writelines(json.dumps(b) + "\n" for b in burns)
        f.write('{"epoch": 1790000800.0, "state": "verif')                       # a power cut mid-line

    FD = FakeDisks(f"{T}/fd")
    FD.mount_table(store=True)
    os.makedirs(f"{FD.store}/widget-wars")                 # the WRITE's image is still in the store; the RESTORE's isn't
    open(f"{FD.store}/widget-wars/cf-u10.img", "wb").write(b"\0" * 512)
    with open(f"{FD.store}/widget-wars/cf-u10.json", "w") as f:
        json.dump({"label": "cf-u10", "machine": "widget-wars", "sha1": "a" * 40, "bytes": 512}, f)
    card = {"vendor": "SanDisk", "model": "SDCFH-004G", "serial": "WW0001", "bytes": 4004511744, "logical": 512}
    store = [
        {"date": "x", "epoch": 1790001000.0, "state": "verified", "image": f"{FD.store}/widget-wars/cf-u10.img",   # as gatbox-disk logs it "sha1": "a" * 40, "bytes": 65536000,
         "target": card, "device": "sdb", "machine": "widget-wars", "ack": True, "armed": {"by": "screen", "at": 1790000990.0, "until": 1790001020.0},
         "contents": {"blank": False, "table": "dos", "partitions": [{}]}, "untouched_bytes": 3938975744, "written": True,
         "verify_only": False, "error": None, "restore": False, "restore_proof": None, "tool": "gatbox-disk"},
        {"epoch": 1790001100.0, "state": "verified", "image": "widget-wars/cf-u10.img", "sha1": "a" * 40, "target": card, "device": "sdb",
         "verify_only": True, "written": False, "tool": "gatbox-disk"},
        {"epoch": 1790001200.0, "state": "verified", "image": f"{FD.store}/widget-wars/old-card.img", "sha1": "b" * 40, "bytes": 65536000, "target": card,
         "device": "sdb", "machine": "widget-wars", "ack": True, "armed": {"by": "terminal", "typed": True}, "contents": {"blank": False, "fs": "vfat"},
         "written": True, "verify_only": False, "restore": True, "restore_proof": "serial", "tool": "gatbox-disk"},
        {"op": "format", "epoch": 1790001300.0, "state": "stopped", "device": "sdb", "target": card, "fs": "FAT32", "table": "dos",
         "label": "WIDGET", "ack": False, "armed": {"by": "screen", "at": 1790001290.0, "until": 1790001320.0},
         "contents": {"blank": True}, "has_image": True, "written": False, "error": "the drive was unplugged", "tool": "gatbox-disk"},
        {"op": "holes", "epoch": 1790001400.0, "state": "done", "images": [
            {"image": "widget-wars/cf-u10.img", "bytes": 65536000, "before": 65536000, "after": 1048576, "freed": 64487424, "ok": True},
            {"image": "unassigned/donor.img", "error": "this job can't write it (not its file): skipped"}], "freed": 64487424,
         "error": None, "tool": "gatbox-disk"},
        {"op": "holes", "epoch": 1790001500.0, "state": "stopped", "images": [], "freed": 0, "error": "gatbox-disk failed: KeyboardInterrupt()",
         "tool": "gatbox-disk"},
        {"op": "check", "epoch": 1790001600.0, "state": "done"},                     # an op this deck doesn't log as a write
    ]
    with open(f"{FD.store}/writes.jsonl", "w") as f:
        f.writelines(json.dumps(w) + "\n" for w in store)
        f.write("not json\n")

    env = FD.env(GATBOX_WEB_PORT=PORT, STATE_DIRECTORY=f"{T}/ctrl", CACHE_DIRECTORY=f"{T}/cache", GATBOX_LOGDIR=f"{T}/log",
                 GATBOX_RUNDIR=f"{T}/run", GATBOX_DATA=f"{T}/data", GATBOX_ROMS=f"{T}/roms", GATBOX_SYNC_STATE=f"{T}/sync",
                 GATBOX_DISK_SPOOL=f"{T}/dspool", MPLCONFIGDIR=f"{T}/cache/mpl",
                 GATBOX_REPORT=os.path.join(REPO, "tools/gatbox-rail-report"))
    with socket.socket() as so:
        if so.connect_ex(("127.0.0.1", PORT)) == 0:
            raise SystemExit(f"port {PORT} is in use")
    procs.append(subprocess.Popen(["python3", os.path.join(REPO, "backend/gatbox-web")], env=env,
                                  stdout=open(f"{T}/web.log", "w"), stderr=subprocess.STDOUT))
    for _ in range(100):
        try:
            jget("/kiosk/state")
            break
        except OSError:
            time.sleep(0.1)

    print("the pure parts:")
    check("a READ's time is said as the DISK record always said it", R.took(0, 59) == "59 s" and R.took(0, 4 * 3600) == "240 min 00 s"
          and R.took(10, 5) is None)
    check("a session's length has hours", R.duration(8 * 3600 + 125) == "8 h 02 min" and R.duration(None) is None)
    check("which disk job a line is", W.kind_of({}) == "write" and W.kind_of({"restore": True}) == "restore"
          and W.kind_of({"verify_only": True}) is None and W.kind_of({"op": "format"}) == "format"
          and W.kind_of({"op": "holes"}) == "holes" and W.kind_of({"op": "check"}) is None)
    check("a stopped job says whether it wrote, and says nothing when its line doesn't",
          "may be partly changed" in R.stopped_text("x", True, "the chip") and "nothing was written" in R.stopped_text("x", False, "the drive")
          and R.stopped_text("x", None, "the chip") == "stopped: x")

    print("WRITES:")
    code, body = jget("/api/writes")
    ws = body["writes"] if code == 200 else []
    check("200: the store is mounted, and the kinds it filters by", code == 200 and body["store"] is True
          and body["kinds"] == ["burn", "write", "restore", "format", "holes"])
    check("five burns and five disk jobs: the verify-only WRITE, the unknown op and the broken lines left out",
          len(ws) == 10 and sum(1 for w in ws if w["kind"] == "burn") == 5)
    check("newest first", [w["epoch"] for w in ws] == sorted((w["epoch"] for w in ws), reverse=True))
    by = {(w["kind"], w["epoch"]): w for w in ws}
    b = by.get(("burn", 1790000400.0), {})
    check("a verified burn: its image, the part, the machine by name, a hold on the Pi's screen",
          b.get("ok") is True and b.get("result") == "verified" and b.get("what") == f"{u10} → 27C020@DIP32"
          and b.get("machine") == "Widget Wars (widget-wars)" and b.get("armed") == "a hold on the Pi's own screen"
          and b.get("id") == f"burn:1790000400.000:{u10_sha1}")
    s = by.get(("burn", 1790000500.5), {})
    check("a burn that stopped after writing says the chip may be partly changed", s.get("ok") is False and s.get("written") is True
          and "Verification failed" in s["result"] and "partly changed" in s["result"])
    o = by.get(("burn", 1790000600.0), {})
    check("an older stopped line that doesn't say whether it wrote claims nothing", o.get("written") is None
          and o.get("result") == "stopped: the T48 wasn't found" and o.get("armed") is None)
    t = by.get(("burn", 1790000700.0), {})
    check("a terminal burn: the part name typed; no machine", t.get("armed") == "the part name typed at the terminal" and t.get("machine") is None)
    wr = by.get(("write", 1790001000.0), {})
    check("a WRITE: the image onto the drive (model, serial, size)", wr.get("ok") is True and wr.get("id") == "1790001000.000"
          and wr.get("what", "").startswith("cf-u10.img → SanDisk SDCFH-004G · serial WW0001 · 4,004,511,744 bytes"))
    check("a RESTORE is its own kind", by.get(("restore", 1790001200.0), {}).get("armed") == "the drive's model typed at the terminal")
    fm = by.get(("format", 1790001300.0), {})
    check("a stopped FORMAT: what it would have made, and that nothing was written", fm.get("ok") is False
          and fm.get("what", "").startswith("MBR FAT32 → SanDisk") and "nothing was written to the drive" in fm.get("result", ""))
    h = by.get(("holes", 1790001400.0), {})
    check("a HOLES pass: the store, how many images, the room freed", h.get("ok") is True and h.get("result") == "done"
          and h.get("what") == "the image store: 2 images, 64,487,424 bytes freed" and h.get("armed") is None)
    check("a stopped HOLES pass says why", "KeyboardInterrupt" in by.get(("holes", 1790001500.0), {}).get("result", ""))
    code, body = jget("/api/writes?kind=burn")
    check("the filter: only burns", code == 200 and len(body["writes"]) == 5 and {w["kind"] for w in body["writes"]} == {"burn"})
    code, body = jget("/api/writes?limit=2")
    check("the limit: the newest two, and how many there are in all", code == 200 and body["total"] == 10
          and [w["epoch"] for w in body["writes"]] == [1790001500.0, 1790001400.0])
    check("an unknown kind is refused", jget("/api/writes?kind=dump")[0] == 400)
    check("a limit that isn't a number is refused", jget("/api/writes?limit=lots")[0] == 400)
    code, sync = jget("/api/sync/burns")
    check("a burn's id is the key the hubs know it by", code == 200
          and {x["key"] for x in sync["burns"]} == {w["id"] for w in ws if w["kind"] == "burn"})

    print("RECORDS:")
    code, rec = jget(f"/api/record?kind=burn&id=burn:1790000400.000:{u10_sha1}")
    r = rows(rec or {})
    check("a burn's record", code == 200 and rec["title"] == "EPROM BURN · 27C020@DIP32" and rec["kind"] == "burn"
          and r["THE BURN"]["Result"]["ok"] is True and r["THE BURN"]["Result"]["at"] == 1790000400.0
          and r["THE BURN"]["Image"]["value"] == f"widget-wars/{u10}" and r["THE BURN"]["VPP"]["value"] == "12.5V"
          and r["THE BURN"]["Armed"]["at"] == 1790000390.0 and r["THE BURN"]["For order"]["value"] == "#412"
          and r["THE BURN"]["Programmer"]["value"] == "minipro 0.7.4 · Found T48 00.1.31 (0x13d)")
    check("its blanks: the socket, and whether the board ran", code == 200
          and [x["value"] for x in r["ON THE BOARD"]["all"]] == [None, None]
          and [x["label"] for x in r["ON THE BOARD"]["all"]] == ["The socket it went into", "Did the board run with it"])
    code, rec = jget("/api/record?kind=burn&id=burn:1790000600.000:None")
    check("a burn whose image is gone says so", code == 200
          and rows(rec)["THE BURN"]["Image"]["value"].endswith("gone.bin (no longer in the archive)"))
    code, rec = jget(f"/api/record?kind=dump&id=dump:widget-wars/{u10}")
    r = rows(rec or {})
    check("a dump's record: MAME's answer, two identical reads, the checks", code == 200 and rec["title"] == "ROM DUMP · U10"
          and r["THE READ"]["MAME"]["value"] == "widgetw/ww-u10.bin (Widget Wars (rev 2))" and r["THE READ"]["MAME"]["ok"] is True
          and r["THE READ"]["Read"]["value"] == "2 reads, identical" and r["THE READ"]["Pin check"]["ok"] is True
          and r["THE CHIP"]["Machine"]["value"] == "Widget Wars (widget-wars)")
    check("its blanks: where it sits, the label on the chip", code == 200 and r["THE CHIP"]["Where it sits on the board"]["value"] is None
          and r["THE CHIP"]["The label on the chip"]["value"] is None)
    code, rec = jget(f"/api/record?kind=burn&id=burn:1790000750.000:{ic17_sha1}")
    r = rows(rec or {})
    b = r.get("THE BURN", {})
    check("an IC17 burn's record: SHA-256 of the image and of the read-back, the profile, MAME's expected image, the firmware",
          code == 200 and b["Image SHA-256"]["value"] == hashlib.sha256(ic17_data).hexdigest() and b["Read-back SHA-256"]["ok"] is True
          and b["Read-back SHA-256"]["value"] == "2 read-backs, each " + hashlib.sha256(ic17_data).hexdigest()
          and b["Burn profile"]["value"] == "segasonic-ic17" and b["Expected (MAME sonic/epr-15787c.ic17)"]["ok"] is True
          and b["T48 firmware"]["value"] == "00.1.32")
    check("... the chip before the write: all 0xFF, read by the job", code == 200
          and b["The chip before the write"]["ok"] is True and "all 0xFF" in b["The chip before the write"]["value"])
    run = r.get("THE RUN", {})
    board = [(x["label"], x["value"], x["ok"]) for x in r.get("ON THE BOARD", {}).get("all", [])]
    check("... its run: the id, the tech, the board revision, the video", code == 200 and run["Run"]["value"] == "20261216T110000Z_burn"
          and run["Tech"]["value"] == "Tech A" and run["Board revision"]["value"] == "837-8076" and run["Video"]["value"] == "clip 2")
    check("... on the board: the socket blank, then the power-on and the warm reset with their results (no blank for 'did it run')",
          board == [("The socket it went into", None, None),
                    ("Power-on", "WORKS · boots to the title · video clip 2 at 05:42", True),
                    ("Warm reset", "FAILS · hangs on the logo", False)])
    code, rec = jget(f"/api/record?kind=dump&id=dump:widget-wars/{ic17}")
    r = rows(rec or {})
    check("an IC17 dump's record: SHA-256, the byte order MAME knows it in, the firmware, its run", code == 200
          and r["THE READ"]["SHA-256"]["value"] == hashlib.sha256(ic17_data).hexdigest()
          and r["THE READ"]["Byte order"]["value"].startswith("swapped") and r["THE READ"]["T48 firmware"]["value"] == "00.1.32"
          and r["THE RUN"]["Run"]["value"] == "20261216T100000Z_dump" and r["THE RUN"]["Board revision"]["value"] == "837-8076")
    code, rec = jget(f"/api/record?kind=dump&id=dump:widget-wars/{u10}")
    check("an older dump (no run): no THE RUN section", code == 200 and "THE RUN" not in rows(rec))
    code, rec = jget("/api/record?kind=session&id=rail_20260921_000000.csv")
    r = rows(rec or {})
    check("a session's record: the machine, the clock, the report's verdict", code == 200
          and rec["title"] == "RAIL SESSION · Widget Wars (widget-wars)" and r["THE SESSION"]["Started"]["value"] == "2026-09-21 00:00:00"
          and r["THE SESSION"]["Clock"]["value"].startswith("rtc") and r["THE RAIL"]["Verdict"]["ok"] is False
          and r["THE RAIL"]["Verdict"]["value"].startswith("OVER-VOLTAGE"))
    check("the window, the power cycle, the over-voltage and the mark", code == 200
          and r["THE RAIL"]["Window"]["value"] == "4.9 to 5.1 V, from machine:widget-wars" and r["THE RAIL"]["Power cycles"]["value"] == "1"
          and "peak 6.2 V" in r["THE RAIL"]["Over-voltage"]["value"] and r["MARKS"]["Mark (scan)"]["value"] == "it just crashed"
          and r["MARKS"]["Mark (scan)"]["at"] == 1790000005.0)
    check("its blanks: what was found, what was done, tech", code == 200
          and [(x["label"], x["value"]) for x in r["ON THE BENCH"]["all"]] == [("What was found", None), ("What was done", None), ("Tech", None)])
    code, rec = jget("/api/record?kind=write&id=1790001000.000")
    r = rows(rec or {})
    check("a WRITE's record: the image by its name in the store (its own job record's), the drive, what was on it", code == 200
          and rec["image"] == "widget-wars/cf-u10.img" and rows(rec)["THE WRITE"]["Image"]["value"] == "widget-wars/cf-u10.img" and r["THE WRITE"]["Result"]["ok"] is True
          and r["THE WRITE"]["On the drive before"]["value"] == "a dos partition table with 1 partition, overwrite acknowledged"
          and r["THE WRITE"]["Beyond the image, left as it was"]["value"] == "3,938,975,744 bytes")
    code, rec = jget("/api/record?kind=restore&id=1790001200.000")
    check("a RESTORE's record: how the drive was matched", code == 200
          and rows(rec)["THE RESTORE"]["The drive the image came from"]["value"] == "matched by its serial")
    check("... and an image deleted from the store since: said, and no link to a record that's gone", code == 200
          and rec["image"] is None and rows(rec)["THE RESTORE"]["Image"]["value"] == "widget-wars/old-card.img (no longer in the store)")
    code, rec = jget("/api/record?kind=format&id=1790001300.000")
    r = rows(rec or {})
    check("a FORMAT's record", code == 200 and r["THE FORMAT"]["Made"]["value"] == "MBR, one FAT32 partition labelled 'WIDGET'"
          and r["THE FORMAT"]["Result"]["ok"] is False and r["THE FORMAT"]["An image of it in the store"]["value"] == "yes")
    code, rec = jget("/api/record?kind=holes&id=1790001400.000")
    r = rows(rec or {})
    check("a HOLES record: a row per image, the one it couldn't change marked", code == 200 and rec["title"] == "HOLES · 2 images"
          and "1,048,576 of its 65,536,000" in r["THE PASS"]["widget-wars/cf-u10.img"]["value"]
          and r["THE PASS"]["unassigned/donor.img"]["ok"] is False)

    print("refused:")
    check("an unknown kind", jget("/api/record?kind=read&id=x")[0] == 400)
    check("no id", jget("/api/record?kind=burn")[0] == 400)
    check("a session that isn't there", jget("/api/record?kind=session&id=rail_20260101_000000.csv")[0] == 404)
    check("a name that isn't a session's", jget("/api/record?kind=session&id=../etc/passwd")[0] == 404)
    check("a dump key that climbs out of the archive", jget("/api/record?kind=dump&id=dump:../outside.bin")[0] == 400)
    check("a dump that isn't there", jget("/api/record?kind=dump&id=dump:widget-wars/nope.bin")[0] == 404)
    check("a burn that isn't in the log", jget("/api/record?kind=burn&id=burn:1.000:x")[0] == 404)
    check("a disk job that isn't in the log", jget("/api/record?kind=write&id=1790001300.000")[0] == 404)

    print("from a phone:")
    check("WRITES and a record read from a phone (not 127.0.0.1)", jget("/api/writes", source="127.0.0.2")[0] == 200
          and jget(f"/api/record?kind=dump&id=dump:widget-wars/{u10}", source="127.0.0.2")[0] == 200)

    print("the store unplugged:")
    FD.mount_table(store=False)
    code, body = jget("/api/writes")
    check("the burns still list, and the reply says the disk writes are on the store", code == 200 and body["store"] is False
          and len(body["writes"]) == 5)
    check("a disk job's record asks for the store", jget("/api/record?kind=write&id=1790001000.000")[0] == 409)


try:
    main()
finally:
    for p in procs:
        p.terminate()
        p.wait()
    if failed:
        print(open(f"{T}/web.log").read()[-3000:] if os.path.exists(f"{T}/web.log") else "")
    shutil.rmtree(T, ignore_errors=True)
print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)

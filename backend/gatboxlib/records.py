# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""RECORDS: a printable record for every procedure (docs/plans/2026-12-08-write-log-and-records.md).

A record is what the DISK tab's job record (the bench procedure's Appendix B) already is: a title and sections of rows, each row
{label, value, at, ok}, filled in from what the deck wrote down. A row the deck doesn't know has value None: a blank to write in
by hand, printed as a line. Times go out as epochs (`at`), for the browser to show in its own zone; a rail session's start and end
stay the CSV's own text, as everywhere else sessions are shown. Pure: the callers read the files and pass what they read
(gatboxweb/disk.py for an image's record, gatboxweb/writelog.py for the rest).
"""


def row(label, value=None, at=None, ok=None):
    return {"label": label, "value": value, "at": at, "ok": ok}


def took(start, end):
    """How long an image's READ took, as the DISK tab's job record has always said it."""
    if not (isinstance(start, (int, float)) and isinstance(end, (int, float))) or end < start:
        return None
    s = int(round(end - start))
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def duration(s):
    """A length of time in words, hours and all (a rail session runs all night)."""
    if not isinstance(s, (int, float)) or isinstance(s, bool) or s < 0:
        return None
    s = int(round(s))
    if s >= 3600:
        return f"{s // 3600} h {s % 3600 // 60:02d} min"
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def nbytes(n):
    return f"{n:,} bytes" if isinstance(n, int) and not isinstance(n, bool) else None


def drive_text(i):
    """A drive as the deck saw it: vendor and model, serial, size, sector size (from udev and sysfs), or the file it was imported from."""
    i = i or {}
    if i.get("imported"):
        return f"imported from a file: {i['imported']}"
    name = f"{i.get('vendor') or ''} {i.get('model') or ''}".strip()
    if not name:
        return None
    return " · ".join(x for x in (name, f"serial {i['serial']}" if i.get("serial") else None,
                                  f"{i['bytes']:,} bytes" if isinstance(i.get("bytes"), int) else None,
                                  f"{i['logical']}-byte sectors" if i.get("logical") else None) if x)


def contents_text(c):
    """What a drive held before a write, from its signatures (gatbox-disk's contents())."""
    if not isinstance(c, dict):
        return None
    if c.get("blank"):
        return "blank"
    if c.get("table"):
        n = len(c.get("partitions") or [])
        return f"a {c['table']} partition table with {n} partition{'' if n == 1 else 's'}"
    if c.get("fs"):
        return f"a {c['fs']} filesystem on the whole drive"
    return "no signatures, but not empty"


def armed(a, what):
    """How a write was let go: a hold on the Pi's own screen (Raspberry Pi Connect's screen sharing counts as that screen), or the
    WHAT (the part name, the drive's model) typed at the terminal. A line from before the terminal recorded its go-ahead has none."""
    if not isinstance(a, dict):
        return row("Armed")
    if a.get("by") == "screen":
        return row("Armed", "a hold on the Pi's own screen", a.get("at"))
    if a.get("by") == "terminal":
        return row("Armed", f"{what} typed at the terminal" if a.get("typed") else f"at the terminal: {what} not typed, so not armed",
                   ok=None if a.get("typed") else False)
    return row("Armed", str(a.get("by")))


def machine_text(slug, names=None):
    """A machine's roster name and slug; None (a blank) when the job wasn't for one."""
    if not slug or slug == "unassigned":
        return None
    name = (names or {}).get(slug)
    return f"{name} ({slug})" if name and name != slug else slug


def stopped_text(error, written, what):
    """A stopped job in words: why, and whether WHAT (the chip, the drive) was touched. WRITTEN None: an older line that didn't say."""
    s = "stopped" + (f": {error}" if error else "")
    if written is True:
        return s + f"; {what} was written, so it may be partly changed"
    if written is False:
        return s + f"; nothing was written to {what}"
    return s


def _num(x, fmt="g"):
    return format(x, fmt) if isinstance(x, (int, float)) and not isinstance(x, bool) else "?"


def _iso(s):
    return s.replace("T", " ") if isinstance(s, str) else None


BENCH = ("What was found", "What was done", "Tech")      # the owner's job-sheet blanks (2026-12-08)


# --- a T48 job's run folder (the IC17 rules, 2026-12-16): <roms>/_runs/<id>/run.json and events.jsonl ------------------------
EVENT_NAMES = {"power-on": "Power-on", "warm-reset": "Warm reset", "note": "Note"}
ORDER_WORDS = {"as-read": "as read: MAME knows the file in the order the chip gave it",
               "swapped": "swapped: MAME knows it with the two bytes of each 16-bit word the other way round"}


def run_rows(run):
    """The run's own rows (RUN, from gatboxweb.dump.run(): {id, run, events}): the bench's words. The operator is the Tech row,
    so PRIVACY covers the name as it does on a session's record."""
    if not run:
        return []
    r = run.get("run") or {}
    return [row("Run", run.get("id")), row("Tech", r.get("operator")), row("Board revision", r.get("board_rev")),
            row("Video", r.get("video_at")), row("Notes", r.get("notes"))]


def event_rows(run):
    """What the bench said happened after the job, in order: POWER-ON and WARM RESET with their result, and notes."""
    out = []
    for e in (run or {}).get("events") or []:
        res = e.get("result")
        words = " · ".join(x for x in (res.upper() if isinstance(res, str) else None, e.get("notes"),
                                       f"video {e['video_at']}" if e.get("video_at") else None) if x)
        out.append(row(EVENT_NAMES.get(e.get("event"), str(e.get("event"))), words or None, e.get("epoch"),
                       ok=True if res == "works" else False if res == "fails" else None))
    return out


# --- a rail session --------------------------------------------------------------------------------------------------------------
def session(J, name, names=None):
    """A rail session's record from gatbox-rail-report's JSON (J, with gatbox-web's verdict) for the CSV NAME. The report's own
    numbers, the marks, and three blanks for the bench."""
    if J.get("error"):
        return {"kind": "session", "id": name, "title": f"RAIL SESSION · {name}",
                "sections": [{"title": "THE SESSION", "rows": [row("File", name), row("Report", f"couldn't be made: {J['error']}", ok=False)]},
                             {"title": "ON THE BENCH", "rows": [row(b) for b in BENCH]}]}
    s, clock, prof = J.get("session") or {}, J.get("clock") or {}, J.get("profile") or {}
    mach = machine_text(J.get("machine"), names)
    rows = [row("Machine", mach), row("File", name),
            row("Started", _iso(s.get("start"))), row("Ended", _iso(s.get("end"))),
            row("Length", duration(s.get("duration_s"))),
            row("Samples", f"{s['samples']:,}" + (f" at {s['rate']:.1f} a second" if isinstance(s.get("rate"), (int, float)) else "")
                if isinstance(s.get("samples"), int) else None),
            row("Clock", (clock.get("note") or "").removeprefix("clock=") or clock.get("source"),
                ok=False if clock.get("source") == "unverified" else None),
            row("Meter modes", ", ".join(f"{m.get('label')} ({m.get('samples', 0):,})" for m in J.get("modes") or []) or None),
            row("Profile", prof.get("label"))]
    if J.get("phase"):
        rows.append(row("Phase", J["phase"]))
    w = J.get("window")
    v = J.get("verdict") or {}
    pw = J.get("powered") if isinstance(J.get("powered"), dict) else None
    rail = [row("Window", f"{_num(w.get('lo'))} to {_num(w.get('hi'))} {w.get('unit') or ''}".strip()
                + (f", from {w['source']}" if w.get("source") else "") if w else "none: a bench or free session"),
            row("Over-voltage limit", f"above {_num(J['alarm_hi'])} V" if isinstance(J.get("alarm_hi"), (int, float)) else None),
            row("Verdict", f"{v.get('title')}: {v.get('detail')}" if v else None,
                ok=True if v.get("state") == "held" else False if v else None),
            row("While powered", f"mean {_num(pw.get('mean'), '.3f')} · min {_num(pw.get('min'), '.3f')} · max {_num(pw.get('max'), '.3f')}"
                + (f" · {_num(pw['in_window_pct'])}% in the window" if pw.get("in_window_pct") is not None else "") if pw else None)]
    pcs = J.get("power_cycles") or []
    rail.append(row("Power cycles", str(len(pcs))))
    for p in pcs[:20]:
        rail.append(row("Power off", f"{_iso(p.get('off_at') or p.get('down_at'))} for {duration(p.get('duration_s')) or '?'}"
                        + (f", back {_iso(p['back_at'])}" if p.get("back_at") else ", not back by the end")))
    ov, exc = J.get("over_voltage") or [], J.get("excursions") or []
    if not ov and not exc and w:
        rail.append(row("Over-voltage and excursions", "none", ok=True))
    for o in ov[:20]:
        rail.append(row("Over-voltage", f"{_iso(o.get('start'))}: {o.get('samples')} reading{'' if o.get('samples') == 1 else 's'} over "
                        f"{duration(o.get('duration_s')) or '?'}, peak {_num(o.get('peak'))} V"
                        + (" (suspect: an autorange glitch, set aside)" if o.get("suspect") else ""),
                        ok=None if o.get("suspect") else False))
    for e in exc[:20]:
        rail.append(row("Excursion", f"{_iso(e.get('start'))}: outside the window for {duration(e.get('duration_s')) or '?'}, "
                        f"worst {_num(e.get('worst'))} V", ok=False))
    for g in (J.get("gaps") or [])[:20]:
        rail.append(row("Gap in the log", f"{duration(g.get('duration_s')) or '?'} without a reading, to {_iso(g.get('end'))}"))
    for wn in (J.get("warnings") or [])[:20]:
        rail.append(row("Meter flag", f"{wn.get('flag')}: {wn.get('samples')} reading(s) from {_iso(wn.get('first'))}"
                        + (f", {wn['effect']}" if wn.get("effect") else "")))
    marks = [row("Mark" + (f" ({m['source']})" if m.get("source") else "") + (", before the start" if m.get("before_start") else ""),
                 m.get("label") or "(no words)", m.get("epoch")) for m in (J.get("marks") or [])[:50]]
    return {"kind": "session", "id": name, "title": f"RAIL SESSION · {mach or name}",
            "sections": [{"title": "THE SESSION", "rows": rows}, {"title": "THE RAIL", "rows": rail},
                         {"title": "MARKS", "rows": marks or [row("Marks", "none")]},
                         {"title": "ON THE BENCH", "rows": [row(b) for b in BENCH]}]}


# --- a ROM dump (a read: it has a record, and no line in WRITES) -----------------------------------------------------------------
def dump(side, key, names=None, run=None):
    """A dump's record from its sidecar (<roms>/<machine>/<label>_<sha1:8>.json) and its key (dump:<folder>/<name>.bin).
    RUN: its run folder, read by the caller, when the sidecar names one."""
    folder, file = key[len("dump:"):].split("/", 1)
    ri, prog = side.get("romident") or {}, side.get("programmer") or {}
    if ri.get("match"):
        mame = row("MAME", "; ".join(f"{m.get('set')}/{m.get('rom')}" + (f" ({m['description']})" if m.get("description") else "")
                                     for m in ri.get("matches") or []), ok=True)
    elif ri.get("match") is False:
        mame = row("MAME", "NO MATCH: MAME doesn't know this ROM (a revision, a modified dump, or a bad read)", ok=False)
    else:
        mame = row("MAME", "not identified" + (f": {ri['error']}" if ri.get("error") else ""))
    reads, same = side.get("reads_compared"), side.get("identical")
    chip = [row("Machine", machine_text(side.get("machine") or folder, names)), row("Label (as typed)", side.get("label")),
            row("Part", side.get("part")), row("Size", nbytes(side.get("size"))),
            row("Where it sits on the board"), row("The label on the chip")]
    read = [row("Read", (f"{reads} reads, " + ("identical" if same else "they differ")) if isinstance(reads, int) else None,
                side.get("epoch"), ok=bool(same) if same is not None else None),
            row("Pin check", side.get("pin_check"), ok=True if side.get("pin_check") == "ok" else None),
            row("ID check", side.get("id_check"), ok=True if side.get("id_check") == "ok" else None),
            row("Blank", f"reads blank: {side['blank']}" if side.get("blank") else "no", ok=False if side.get("blank") else None),
            row("SHA-256", side.get("sha256")), row("SHA-1", side.get("sha1")), row("CRC32", side.get("crc32")), mame,
            row("Clock", side.get("clock"), ok=False if side.get("clock") == "unverified" else None),
            row("Programmer", " · ".join(x for x in (f"minipro {prog['minipro']}" if prog.get("minipro") else None, prog.get("found")) if x) or None),
            row("Archive file", f"{folder}/{file}")]
    if side.get("byte_order_seen"):
        read.insert(read.index(mame) + 1, row("Byte order", ORDER_WORDS.get(side["byte_order_seen"], side["byte_order_seen"])))
    if side.get("firmware"):
        read.append(row("T48 firmware", side["firmware"]))
    if side.get("order") is not None:
        read.append(row("For order", f"#{side['order']}"))
    sections = [{"title": "THE CHIP", "rows": chip}, {"title": "THE READ", "rows": read}]
    if run:
        sections.append({"title": "THE RUN", "rows": run_rows(run) + event_rows(run)})
    return {"kind": "dump", "id": key, "title": f"ROM DUMP · {side.get('label') or file}", "sections": sections}


# --- a burn (T48) ----------------------------------------------------------------------------------------------------------------
def burn(line, key, image=None, names=None, run=None):
    """A burn's record from its line in <roms>/burns.jsonl. IMAGE: the image's archive-relative path, when it is still there.
    RUN: its run folder, read by the caller, when the line names one."""
    ok = line.get("state") == "verified"
    prog = line.get("programmer") or {}
    blank = line.get("blank_ok")
    rows = [row("Result", "verified: minipro's verify OK, 2 read-backs identical to the image" if ok
                else stopped_text(line.get("error"), line.get("written"), "the chip"), line.get("epoch"), ok),
            row("Machine", machine_text(line.get("machine"), names)),
            row("Image", image or (f"{line['image']} (no longer in the archive)" if line.get("image") else None)),
            row("Image SHA-256", line.get("sha256")), row("Image SHA-1", line.get("sha1")), row("Image size", nbytes(line.get("size"))),
            row("Part", line.get("part")), row("VPP", line.get("vpp"))]
    if line.get("profile"):
        rows.append(row("Burn profile", line["profile"]))
    for e in line.get("expected") or []:
        rows.append(row(f"Expected ({e.get('what')})", f"{e.get('expected')}" + (f" · {e['note']}" if e.get("note") else ""),
                        ok=e.get("ok")))
    rows.append(row("Blank check", "blank" if blank else "not blank" if blank is False else None,
                    ok=True if blank else False if blank is False else None))
    pre = line.get("preimage_sha256")
    if pre:
        rows.append(row("The chip before the write", "all 0xFF (blank), read by the job" if pre == _ff256(line.get("size"))
                        else f"not all 0xFF: SHA-256 {pre}", ok=pre == _ff256(line.get("size"))))
    rb = line.get("readback_sha256")                    # gatbox-dump logs both read-backs' hashes
    rb = [rb] if isinstance(rb, str) else rb if isinstance(rb, list) else []
    if rb:
        same = line.get("sha256") and all(x == line["sha256"] for x in rb)
        rows.append(row("Read-back SHA-256", f"{len(rb)} read-back{'s' if len(rb) > 1 else ''}, each {rb[0]}" if len(set(rb)) == 1
                        else " · ".join(rb), ok=bool(same) if line.get("sha256") else None))
    rows += [armed(line.get("armed"), "the part name"),
             row("Programmer", " · ".join(x for x in (f"minipro {prog['minipro']}" if prog.get("minipro") else None, prog.get("found")) if x) or None)]
    if line.get("firmware"):
        rows.append(row("T48 firmware", line["firmware"]))
    if line.get("order") is not None:
        rows.append(row("For order", f"#{line['order']}"))
    events = event_rows(run)
    board = [row("The socket it went into")] + events
    if not any(e["label"] == "Power-on" for e in events):
        board.append(row("Did the board run with it"))
    sections = [{"title": "THE BURN", "rows": rows}, {"title": "ON THE BOARD", "rows": board}]
    if run:
        sections.insert(1, {"title": "THE RUN", "rows": run_rows(run)})
    return {"kind": "burn", "id": key, "title": f"EPROM BURN · {line.get('part') or '?'}", "sections": sections}


def _ff256(size):
    """The SHA-256 of a blank chip of SIZE bytes (every byte 0xFF)."""
    import hashlib
    return hashlib.sha256(b"\xff" * size).hexdigest() if isinstance(size, int) and 0 < size <= 1 << 26 else None


# --- a disk job from the store's writes.jsonl: WRITE, RESTORE, FORMAT, HOLES -------------------------------------------------------
def disk(line, kind, key, names=None, kept=True):
    """A disk job's record from its line in <store>/writes.jsonl. KIND: write, restore, format or holes (writelog.kind_of).
    KEPT: the image a WRITE or RESTORE put on the drive is still in the store (its own job record can be opened)."""
    ok = line.get("state") in ("verified", "done")
    if kind == "holes":
        imgs = line.get("images") or []
        freed = line.get("freed")
        rows = [row("Result", (f"done: {len(imgs)} image{'' if len(imgs) == 1 else 's'}, {freed:,} bytes freed on the store"
                               if isinstance(freed, int) else "done") if ok else stopped_text(line.get("error"), None, "the images"),
                    line.get("epoch"), ok),
                row("What it does", "the all-zero blocks of each image made holes: the bytes and the hashes don't change, only the room the image takes")]
        for i in imgs[:200]:
            rows.append(row(i.get("image") or "?", i["error"] if "error" in i else
                            f"takes {i.get('after', 0):,} of its {i.get('bytes', 0):,} bytes ({i.get('freed', 0):,} freed)"
                            + ("" if i.get("ok", True) else "; this filesystem can't make holes"),
                            ok=False if "error" in i else None))
        return {"kind": kind, "id": key, "title": f"HOLES · {len(imgs)} image{'' if len(imgs) == 1 else 's'}",
                "sections": [{"title": "THE PASS", "rows": rows}]}
    target = drive_text(line.get("target"))
    before = contents_text(line.get("contents"))
    if kind == "format":
        table = {"dos": "MBR", "gpt": "GPT"}.get(line.get("table"), line.get("table"))
        made = " ".join(x for x in (f"{table}, one" if table else None, line.get("fs"),
                                    f"partition labelled '{line['label']}'" if line.get("label") else "partition" if table else None) if x)
        rows = [row("Result", "verified: read back twice, and the drive shows the partition and filesystem written" if ok
                    else stopped_text(line.get("error"), line.get("written"), "the drive"), line.get("epoch"), ok),
                row("Drive", target), row("Device", line.get("device")), row("Made", made or None),
                row("On the drive before", (before + (", overwrite acknowledged" if line.get("ack") else "")) if before else None),
                row("An image of it in the store", "yes" if line.get("has_image") else "no" if line.get("has_image") is False else None),
                armed(line.get("armed"), "the drive's model")]
        return {"kind": kind, "id": key, "title": f"DISK FORMAT · {(line.get('target') or {}).get('model') or line.get('device') or '?'}",
                "sections": [{"title": "THE FORMAT", "rows": rows}]}
    image = line.get("image")
    rows = [row("Result", "verified: read back twice, both equal the image" if ok
                else stopped_text(line.get("error"), line.get("written"), "the drive"), line.get("epoch"), ok),
            row("Machine", machine_text(line.get("machine"), names)),
            row("Image", f"{image} (no longer in the store)" if image and not kept else image),
            row("Image SHA-1", line.get("sha1")), row("Image size", nbytes(line.get("bytes"))),
            row("Drive", target), row("Device", line.get("device")),
            row("On the drive before", (before + (", overwrite acknowledged" if line.get("ack") else "")) if before else None)]
    if kind == "restore":
        rows.append(row("The drive the image came from", f"matched by its {line['restore_proof']}" if line.get("restore_proof") else None))
    if isinstance(line.get("untouched_bytes"), int) and ok:
        rows.append(row("Beyond the image, left as it was", nbytes(line["untouched_bytes"])))
    rows.append(armed(line.get("armed"), "the drive's model"))
    return {"kind": kind, "id": key, "image": image if kept else None,
            "title": f"DISK {kind.upper()} · {image.rsplit('/', 1)[-1] if image else '?'}",
            "sections": [{"title": "THE " + kind.upper(), "rows": rows}]}


# --- a LOGIC capture (a read: it has a record, and no line in WRITES; docs/plans/2026-12-10-logic-v3.md, C2) ---------------------
def _hz(x):
    if not isinstance(x, (int, float)) or isinstance(x, bool):
        return None
    for div, unit in ((1e6, "MHz"), (1e3, "kHz"), (1, "Hz")):
        if x >= div or div == 1:
            return f"{x / div:g} {unit}"


def _secs(s):
    if not isinstance(s, (int, float)) or isinstance(s, bool):
        return None
    for div, unit in ((1, "s"), (1e-3, "ms"), (1e-6, "µs"), (1e-9, "ns")):
        if abs(s) >= div or unit == "ns":
            return f"{s / div:.4g} {unit}"


def capture(S, cmp=None, names=None, labels="1-8", preset_name=None, archived=None):
    """A capture's record from its summary (gatboxweb/logic.py summary(): the sidecar, the measurements, the checks and the
    readings) and its KNOWN GOOD comparison (logic.compare's {ref, result}, or None). LABELS: how the tab numbers the inputs
    ("1-8" as the analyzer's sticker, or "0-7"). ARCHIVED: True once the archive has it, False before, None when the deck
    has no archive."""
    m = S.get("meta") or {}
    cid = m.get("id") or ""
    mach = machine_text(m.get("machine") or "unassigned", names)
    first = 1 if labels == "1-8" else 0
    pins = S.get("pins") or {}
    clips = []
    for ch in S.get("order") or sorted((m.get("channels") or {}).keys()):
        sig = (m.get("channels") or {}).get(ch) or ""
        if not sig:
            continue
        pin = pins.get(sig)
        clips.append(row(f"Input {int(ch[1:]) + first} ({ch})", sig + (f", chip pin {pin}" if pin is not None else "")))
    board = [row("Machine", mach), row("Label", m.get("label") or None),
             row("Preset", preset_name or m.get("preset") or "none")] + (clips or [row("Clips", "no channel named")]) \
        + [row("Where on the board"), row("Notes", m.get("notes") or None)]
    trig = m.get("trigger") if isinstance(m.get("trigger"), dict) else None
    cc = m.get("clipcheck") if isinstance(m.get("clipcheck"), dict) else None
    n, req = S.get("nsamples"), m.get("samples_requested")
    ep = m.get("epoch") if isinstance(m.get("epoch"), (int, float)) and not isinstance(m.get("epoch"), bool) else None
    clk = m.get("clock")
    cap = [row("Capture", cid),
           # an epoch is shown in the browser's own zone; an imported capture may have only the laptop's text
           row("Taken", f"by the {clk} clock" if ep and clk else m.get("created") if not ep else None, ep,
               ok=False if clk == "unverified" else None),
           row("Rate", _hz(S.get("samplerate") or m.get("samplerate"))),
           row("Length", _secs(S.get("duration_s"))),
           row("Samples", (f"{n:,}" + (f" of {req:,} asked for" if isinstance(req, int) and req != n else "")) if isinstance(n, int) else None,
               ok=False if m.get("short") else None)]
    if m.get("short"):
        cap.append(row("Short", m["short"], ok=False))
    if trig:
        word = {"rise": "rises", "fall": "falls"}.get(trig.get("edge"), trig.get("edge"))
        cap.append(row("Trigger", f"when {trig.get('signal') or trig.get('ch')} {word}, {trig.get('pre', 0)} % before it, waited up to "
                       f"{trig.get('wait_s')} s" + (f"; the edge at {_secs(S['trigger_s'])}, worked out from the file (sigrok doesn't record where it "
                                                    "fired)" if isinstance(S.get("trigger_s"), (int, float)) else "; the edge not found in the file")))
    else:
        cap.append(row("Trigger", "none: it started when asked"))
    hunt = m.get("hunt") if isinstance(m.get("hunt"), dict) else None
    if hunt:                                      # LOGIC v4b, P1: a HUNT files the capture that stopped it and the one before
        role = {"fault": "the capture that stopped it", "before": "the last good capture before the one that stopped it",
                "last": "its last capture"}.get(hunt.get("role"), "one of its captures")
        b = hunt.get("blind_ms") or {}
        cap.append(row("HUNT", f"{role}: capture {hunt.get('capture_n')} of {hunt.get('n')} in {hunt.get('elapsed_s')} s. "
                       f"Stopped by: {hunt.get('reason')}." + (f" Blind time between captures: {b['avg']} ms on average, "
                                                                f"{b['max']} ms at most" + (" (with a trigger, its wait isn't "
                                                                "counted)" if hunt.get("trigger") else "") + "."
                                                                if b.get("avg") is not None else ""),
                       ok=False if hunt.get("role") == "fault" else None))
        if hunt.get("pair"):
            cap.append(row("Paired with", hunt["pair"]))
    if cc:
        cap.append(row("Clip check", f"{cc.get('age_s', '?')} s before: " + ("; ".join(cc.get("issues") or []) or "every line as the preset expects"),
                       ok=False if cc.get("issues") else True))
    if m.get("sweep"):
        cap.append(row("Sweep", "yes: the inputs were moved while it captured"))
    cap.append(row("From", " · ".join(x for x in (m.get("source"), m.get("device")) if x) or None))
    if archived is not None:
        cap.append(row("Archive", "on the archive" if archived else "not on the archive yet", ok=True if archived else None))
    if S.get("quiet"):
        cap.append(row("Lines", "nothing moved on any line: check the clips and that the board is running", ok=False))

    checks = []
    for c in S.get("checks") or []:
        nm = c.get("name") or "check"
        if c.get("error") or c.get("not_clipped"):
            checks.append(row(nm, c.get("error") or "not clipped: " + ", ".join(c["not_clipped"]), ok=False if c.get("error") else None))
            continue
        tot = (c.get("pass") or 0) + (c.get("warn") or 0) + (c.get("fail") or 0)
        lat = (c.get("lat") or {})
        txt = f"{c.get('pass', 0)} of {tot} pass" + (f", {c['warn']} slow" if c.get("warn") else "") \
            + (f", {c['fail']} fail" if c.get("fail") else "") + (f"; {c['incomplete']} at the end, not judged" if c.get("incomplete") else "") \
            + (f"; latency {_secs(lat.get('min'))} to {_secs(lat.get('max'))}, {_secs(lat.get('avg'))} on average" if lat.get("avg") is not None else "")
        if c.get("note"):
            txt += f" ({c['note']})"
        checks.append(row(nm, txt, ok=False if c.get("fail") else True if tot else None))
        if c.get("source_text"):
            checks.append(row("  Limit from", c["source_text"]))

    reads = []
    for s in S.get("readings") or []:
        nm = s.get("name") or "readings"
        if s.get("error"):
            reads.append(row(nm, s["error"], ok=False))
            continue
        reads.append(row(nm, f"{s.get('n', 0):,} reading{'' if s.get('n') == 1 else 's'}" + (f" in {s['bursts']} bursts" if s.get("slotted") else "")
                         + (f"; {', '.join(s['flags'])}" if s.get("flags") else "") + ("; some bits not clipped" if s.get("partial") else ""),
                         ok=False if s.get("flags") else None))
        if s.get("source_text"):
            reads.append(row("  Read as", s["source_text"]))
        for x in (s.get("slots") or [])[:16]:
            if x.get("n"):
                reads.append(row(f"  {x.get('name')}", f"{x.get('min')} to {x.get('max')}" + (" (never changed)" if x.get("still") else "")))

    good = []
    ref, res = (cmp or {}).get("ref"), (cmp or {}).get("result")
    if m.get("reference"):
        good.append(row("This capture", "this capture is the known-good one: COMPARE measures others of its kind against it",
                        ok=True))
    elif ref and res:
        good.append(row("Compared with", f"{ref.get('label') or ref.get('id')} ({ref.get('id')}), {machine_text(ref.get('machine') or 'unassigned', names)}"))
        good.append(row("Verdict", "no difference found in what both captures show" if res.get("verdict") == "MATCHES"
                        else "DIFFERS: " + ", ".join(x for x in (
                            f"{res.get('bad')} difference{'' if res.get('bad') == 1 else 's'}" if res.get("bad") else "",
                            f"{res.get('warn')} to look at" if res.get("warn") else "") if x),
                        ok=True if res.get("verdict") == "MATCHES" else False if res.get("bad") else None))
        for f in (res.get("findings") or [])[:30]:
            good.append(row({"bad": "Differs", "warn": "Look at", "info": "Note"}.get(f.get("level"), "Note"), f.get("text"),
                            ok=False if f.get("level") == "bad" else None))
    else:
        good.append(row("Known good", "no known-good capture to compare with (INFO → KNOWN GOOD marks one)"))
    secs = [{"title": "THE BOARD", "rows": board}, {"title": "THE CAPTURE", "rows": cap}]
    if checks:
        secs.append({"title": "CHECKS", "rows": checks})
    if reads:
        secs.append({"title": "READINGS", "rows": reads})
    secs += [{"title": "KNOWN GOOD", "rows": good}, {"title": "ON THE BENCH", "rows": [row(b) for b in BENCH]}]
    return {"kind": "logic", "id": cid, "title": f"LOGIC CAPTURE · {m.get('label') or mach or cid}", "sections": secs}

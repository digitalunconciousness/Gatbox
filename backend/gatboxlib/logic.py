# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The LOGIC tab's analysis (docs/plans/2026-12-07-logic.md): pure stdlib, no sigrok calls.

Everything here works on sample indices. A capture is a sample rate, a sample count and,
for each channel, its level at sample 0 plus the sorted sample indices where it toggles.
That is exactly what sigrok's VCD output gives (it only lists changes), so a capture with
a few handshake strobes stays tiny however long it ran.

Ported from the laptop tool gatbox-logic 0.1.0, which imports this same file from the
checkout (tools/gatbox-logic-desk). Keep it free of I/O beyond the text it is handed, and
free of anything that isn't in the Python standard library.
"""

import csv
import datetime
import io
import re
from array import array
from bisect import bisect_left, bisect_right

__all__ = [
    "Capture", "parse_vcd", "measure", "measure_all", "run_check", "run_checks", "resolve_check",
    "view", "fmt_time", "channel_id", "is_channel_id", "V1_PRESET_MAPS", "readings", "run_readings",
    "line_states", "expectations", "export_facts", "export_vcd", "export_csv", "NEXT_STEPS", "next_steps",
    "annotate", "THRESHOLDS", "source_text", "source_problem", "HUNT_STOPS", "hunt_verdict", "glitches", "align",
]

_UNITS = {"s": 1.0, "ms": 1e-3, "us": 1e-6, "ns": 1e-9, "ps": 1e-12, "fs": 1e-15}


def channel_id(name, index):
    """Stable channel id. fx2lafw names its channels D0..D7; files made from raw binary
    name them 0..7. Both become D<n>."""
    if name.isdigit():
        return "D" + name
    return name or "D%d" % index


class Capture:
    """One logic capture: samplerate (Hz), nsamples, and per channel (init, edges)."""

    def __init__(self, samplerate, nsamples, channels):
        self.samplerate = float(samplerate)
        self.nsamples = int(nsamples)
        self.channels = channels          # {id: {"init": 0|1, "edges": array('q')}}
        self.order = list(channels)       # display order, D0 first
        self.truncated = False            # parse_vcd stopped at its edge cap

    def level(self, ch, idx):
        """Level of channel ch at sample idx (after any transition at idx)."""
        c = self.channels[ch]
        return c["init"] ^ (bisect_right(c["edges"], idx) & 1)

    def edges(self, ch, kind):
        """Sample indices of 'rise', 'fall' or 'any' edges on ch."""
        c = self.channels[ch]
        e = c["edges"]
        if kind == "any":
            return e
        # The k-th transition (0-based) goes to level init ^ ((k + 1) & 1).
        # A rise ends at 1: k even when init is 0, k odd when init is 1.
        first = 0 if (kind == "rise") == (c["init"] == 0) else 1
        return e[first::2]

    def t(self, idx):
        return idx / self.samplerate


def parse_vcd(lines, samplerate=None, max_edges=None):
    """Parse sigrok-cli's VCD output (`sigrok-cli -i x.sr -O vcd`) into a Capture.

    `lines` is any iterable of text lines. VCD times are in $timescale units and are
    rounded by sigrok, so they are converted back to the nearest sample index. Give the
    true samplerate when you know it; otherwise it is read from sigrok's $comment line.

    max_edges caps the edges kept across all channels. A dense capture (a clock line at
    24 MHz) can hold millions, which take seconds and hundreds of MB to hold in Python.
    At the cap the parse stops at that timestamp: the Capture then covers only the samples
    before it (nsamples is cut there, so every measurement and check stays consistent) and
    its `truncated` is True. The caller says so; the whole file still opens in PulseView.
    """
    timescale = None
    ids = {}               # vcd id code -> channel id
    names_in_order = []
    init = {}
    edges = {}
    cur = {}
    t_now = 0
    end_t = 0
    in_header = True
    comment_rate = None
    pending = ""           # header keywords can span lines
    kept = 0               # edges kept so far (max_edges)
    last_t = -1            # the time of the last one kept: edges sharing it are all kept
    truncated = False

    def to_idx(t):
        return int(round(t * timescale * samplerate))

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if in_header:
            pending = (pending + " " + line).strip()
            if "$end" not in pending and not pending.startswith("$enddefinitions"):
                continue
            tok = pending.split()
            pending = ""
            if tok[0] == "$timescale":
                num = "".join(tok[1:-1])                 # "100ps" or "1us"
                digits = "".join(ch for ch in num if ch.isdigit())
                unit = num[len(digits):]
                timescale = int(digits) * _UNITS[unit]
            elif tok[0] == "$comment":
                # "Acquisition with 8/8 channels at 24 MHz"
                txt = " ".join(tok[1:-1])
                if " at " in txt:
                    comment_rate = _parse_rate(txt.rsplit(" at ", 1)[1])
            elif tok[0] == "$var":
                code, name = tok[3], tok[4]
                cid = channel_id(name, len(names_in_order))
                ids[code] = cid
                names_in_order.append(cid)
                edges[cid] = array("q")
            elif tok[0] == "$enddefinitions":
                in_header = False
                if samplerate is None:
                    samplerate = comment_rate
                if not samplerate or not timescale:
                    raise ValueError("VCD has no samplerate/timescale")
            continue
        # body: "#<t> 1! 0\"" or value changes on their own line
        for tok in line.split():
            if tok[0] == "#":
                t_now = int(tok[1:])
                end_t = max(end_t, t_now)
                continue
            if tok[0] in "01":
                cid = ids.get(tok[1:])
                if cid is None:
                    continue
                v = 1 if tok[0] == "1" else 0
                if cid not in init:
                    init[cid] = v                       # first value seen = level at #0
                    cur[cid] = v
                elif cur[cid] != v:                     # only real toggles count
                    if max_edges is not None and kept >= max_edges and t_now > last_t:
                        truncated = True                # the cap: everything before t_now is whole
                        end_t = t_now
                        break
                    edges[cid].append(to_idx(t_now))
                    cur[cid] = v
                    kept += 1
                    last_t = t_now
        if truncated:
            break
    if in_header:
        raise ValueError("VCD ended inside its header")
    nsamples = to_idx(end_t)
    chans = {}
    for cid in names_in_order:
        chans[cid] = {"init": init.get(cid, 0), "edges": edges[cid]}
    cap = Capture(samplerate, nsamples, chans)
    cap.truncated = truncated
    return cap


def _parse_rate(s):
    """'24 MHz' -> 24e6, '500 kHz' -> 5e5, '1 GHz' -> 1e9, '100 Hz' -> 100."""
    s = s.strip()
    mult = {"Hz": 1, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9}
    parts = s.split()
    if len(parts) == 2 and parts[1] in mult:
        return float(parts[0]) * mult[parts[1]]
    return None


# ------------------------------------------------------------------------------------------------ sources (v4a B3)
# Every limit the tab judges by says where it came from, in one of three kinds:
#   {"kind": "datasheet", "doc", "rev", "page", "item"}: a datasheet the owner named (rule 12); page None until read;
#   {"kind": "field", "date", "capture" or "record", "machine"?, "what"?}: measured on a known-good board or on the Pi;
#   {"kind": "gatbox", "why"}: a GATBOX default, and said to be one.
# tests/test_logic.py fails on a preset limit or a GATBOX threshold without one.
SOURCE_KINDS = ("datasheet", "field", "gatbox")


def source_problem(src):
    """None when src is a whole source, else what it lacks (the test's words)."""
    if not isinstance(src, dict) or src.get("kind") not in SOURCE_KINDS:
        return "no source, or a source of no known kind"
    k = src["kind"]
    if k == "datasheet" and not (src.get("doc") and src.get("rev") and src.get("item")):
        return "a datasheet source needs doc, rev and item"
    if k == "field" and not (src.get("date") and (src.get("capture") or src.get("record"))):
        return "a field source needs a date and a capture or a record"
    if k == "gatbox" and not src.get("why"):
        return "a GATBOX default needs its why"
    return None


def source_text(src):
    """A source in plain words, for under a result and on the RECORD. None for no source."""
    if not isinstance(src, dict):
        return None
    k = src.get("kind")
    if k == "datasheet":
        page = "page %s" % src["page"] if src.get("page") else "page not recorded yet"
        return "from %s (%s), %s: %s" % (src.get("doc"), src.get("rev"), page, src.get("item"))
    if k == "field":
        where = "capture %s" % src["capture"] if src.get("capture") else src.get("record") or "a field measurement"
        on = " on %s" % src["machine"] if src.get("machine") else ""
        return "measured%s, %s, %s" % (on, src.get("date"), where) + (": %s" % src["what"] if src.get("what") else "")
    if k == "gatbox":
        return "a GATBOX default: %s" % src.get("why")
    return None


# ------------------------------------------------------------------------------------------------ next steps (v4a B4)
# Every kind of finding the tab shows, and what to check next, in the order to check it, each with its reason. The
# guided layer shows the first step and MORE shows the rest. A preset may put its own words first for its own lines (a
# check's fail_hint and none_hint, or a preset's "next": {kind: [{do, why}]}). {signal} is the line the finding is about.
# tests/test_logic.py fails on a kind the code can produce that has no steps here.
NEXT_STEPS = {
    # CHECKS
    "check_fail": [
        ("Jump to the first FAIL and look at both lines there.",
         "A late edge and a missing one point at different faults: a slow chip, or one that never finished."),
        ("Check the chip's clock and its supply.",
         "A chip runs slow or stops when its clock or its supply is off."),
        ("COMPARE with a known-good board's capture, if you have one.",
         "It says whether this board is different from a working one, not just from the datasheet."),
    ],
    "check_slow": [
        ("COMPARE with a known-good board's capture.",
         "Slow but inside the design limit can be normal for this board. A working board shows what normal is."),
        ("Let the board warm up and capture again.",
         "The tested limit is at 25 °C. A chip gets slower as it gets hotter."),
    ],
    "check_none": [
        ("Check the hook on {signal}, then that the board is running.",
         "With no start edge there is nothing to time: the line didn't move, or the hook isn't on it."),
        ("Run CLIP CHECK.",
         "It shows which hooks see a moving line in 100 ms."),
    ],
    "check_not_clipped": [
        ("Clip {signal} and name its channel in the CLIP MAP.",
         "A check is judged on the lines its signals are named on. No line has that name in this capture."),
    ],
    "check_error": [
        ("Clip {signal} and capture again.",
         "This check needs a line the capture doesn't have."),
    ],
    # the lines against what the signal expects (a capture's, or CLIP CHECK's)
    "expect_high": [
        ("Reseat the hook on {signal}'s pin and capture again.",
         "This analyzer reads a loose hook HIGH whatever the line does."),
        ("If the hook is on the pin, meter the pin with the board running.",
         "A line held HIGH on a running board is a stuck output or a pull-up with nothing driving it."),
    ],
    "expect_low": [
        ("Check the hook is on {signal}'s pin and not on a ground pin.",
         "A hook on ground, or on a line that is held LOW, reads LOW."),
        ("Check the board is running: power, and out of reset.",
         "A board held in reset keeps its strobes still."),
    ],
    "expect_moving": [
        ("Check the hook is on {signal}'s pin and not on the pin beside it.",
         "A line that should sit still but moves is most often a hook one pin over."),
    ],
    "quiet": [
        ("Check the board has power and is out of reset.",
         "Not one edge on any line: nothing moved, or nothing reached the analyzer."),
        ("Check the GND hook is on the board's logic ground.",
         "Without a common ground the analyzer can't read the board's levels."),
        ("Run CLIP CHECK.",
         "It shows which hooks see a moving line, before the next capture."),
    ],
    "short": [
        ("Capture again.",
         "sigrok-cli stopped early. The file holds the part it got, and its timing can be trusted."),
        ("If it keeps happening, lower the rate or shorten the capture.",
         "At the top rate the Pi keeps up for 2 s at most."),
    ],
    "no_trigger": [
        ("Run CLIP CHECK to see whether {signal} moves at all.",
         "The capture waits for that edge. If the line never moves, it waits forever."),
        ("Check the trigger's edge, or capture without the trigger.",
         "A line that only rises won't fire a trigger on its fall."),
    ],
    "truncated": [
        ("Open the .sr in PulseView for the rest.",
         "The tab reads the first part of a busy capture. The file holds all of it."),
        ("Or capture again, shorter.",
         "A shorter capture of the same lines fits whole."),
    ],
    # READINGS
    "readings_all_zero": [
        ("Check the chip's /RD and /CS hooks, then that it drives the bus.",
         "Every bit 0 at every read: the chip wasn't driving the bus when it was read."),
        ("Check the data hooks are on the data pins.",
         "Hooks on ground pins read 0."),
    ],
    "readings_all_ones": [
        ("Reseat the data hooks.",
         "This analyzer reads a loose hook HIGH. Every bit 1 is most often hooks off."),
        ("If they're on, check that the chip drives the bus when it's read.",
         "An undriven bus with pull-ups reads all 1s."),
    ],
    "readings_no_change": [
        ("Move the input during the capture (aim the gun), or take SWEEP off this capture.",
         "SWEEP says the inputs moved. A slot that never changed while they did points at that input."),
        ("If it was moving, check that input's wiring to the chip.",
         "The chip reads what its input pin gets."),
    ],
    "readings_stuck_bit": [
        ("Reseat {signal}'s hook and capture again.",
         "One bit that never changes while the others do is most often a hook off."),
        ("If the hook is on, check {signal} between the chip and the bus.",
         "A data line shorted to ground or to 5 V holds one value."),
    ],
    "readings_partial": [
        ("Clip {signal} for the whole value.",
         "A bit that isn't clipped leaves the value short by its weight."),
    ],
    "readings_error": [
        ("Clip and name the lines this set reads.",
         "READINGS needs its reference line and at least one data line."),
    ],
    # COMPARE, against a known-good board's capture
    "compare_line": [
        ("Check {signal}'s hook first, then the line itself.",
         "A line that moves on the good board and sits still here is the biggest difference there is."),
    ],
    "compare_rate": [
        ("Check what drives {signal}: its clock, or the chip that sends it.",
         "The same line at a different rate is a different clock or a different program."),
    ],
    "compare_check_fail": [
        ("Jump to the first FAIL here and look at both lines.",
         "It passes on the good board, so this board's chip or its wiring is the difference."),
    ],
    "compare_check_slow": [
        ("Check the chip's clock and its supply.",
         "The same check takes longer here than on the good board."),
    ],
    "compare_reading_flag": [
        ("Check the chip's /RD and /CS, then its data hooks.",
         "The good board's readings aren't flagged, so the difference is on this board or its clips."),
    ],
    "compare_reading_stuck": [
        ("Reseat {signal}'s hook, then check the line.",
         "It changes on the good board and never here."),
    ],
    "compare_info": [
        ("Clip the same lines as the known-good capture, with the same preset.",
         "COMPARE matches lines by signal name. What isn't on both isn't compared."),
    ],
    "compare_fails_both": [
        ("Check the known-good mark is on a capture of a working board.",
         "It fails there too, so either that board wasn't good or the limit doesn't fit this board."),
    ],
}
FINDING_KINDS = frozenset(NEXT_STEPS)


def next_steps(kind, preset=None, first=None, signal=None):
    """The steps for a kind of finding: [{do, why}], the preset's own words first. KeyError on a kind with none: the
    test catches that before anyone sees a finding with no next step."""
    steps = [{"do": d, "why": w} for d, w in NEXT_STEPS[kind]]
    own = ((preset or {}).get("next") or {}).get(kind) if isinstance(preset, dict) else None
    if own:
        steps = [{"do": str(x.get("do") or ""), "why": str(x.get("why") or "")} for x in own if x.get("do")] + steps
    if first:
        steps = [{"do": first, "why": ""}] + steps
    sig = signal or "the line"
    return [{"do": x["do"].replace("{signal}", sig), "why": x["why"].replace("{signal}", sig)} for x in steps]


def _first_missing(r):
    for k in ("not_clipped", "missing", "ambiguous"):
        v = r.get(k)
        if v:
            return v[0] if isinstance(v[0], str) else v[0].get("signal")
    return None


def annotate(summ, defs=None, preset=None):
    """Next steps on every finding of a capture's summary (gatboxweb.logic.summary's shape), in place:
    each check, issue and READINGS set gets 'next' ([] when there is nothing to do), and the summary gets 'next':
    {quiet, truncated, short: [...]} for the ones it has. defs: the sidecar's checks (their fail_hint, none_hint)."""
    defs = defs or []
    by_name = {c.get("name"): c for c in (preset or {}).get("checks") or [] if isinstance(c, dict)}
    for i, r in enumerate(summ.get("checks") or []):
        d = defs[i] if i < len(defs) and isinstance(defs[i], dict) else {}
        # an older sidecar's copy of a check has no source: the preset's check of the same name says where it came from
        r["source_text"] = source_text(d.get("source") or (by_name.get(r.get("name")) or {}).get("source"))
        if r.get("error"):
            r["kind"] = "check_error"
        elif r.get("not_clipped"):
            r["kind"] = "check_not_clipped"
        elif not r.get("a_count"):
            r["kind"] = "check_none"
        elif r.get("fail"):
            r["kind"] = "check_fail"
        elif r.get("warn"):
            r["kind"] = "check_slow"
        else:
            r["kind"] = None
        first = d.get("fail_hint") if r["kind"] == "check_fail" else d.get("none_hint") if r["kind"] == "check_none" else None
        sig = (r.get("not_clipped") or [None])[0] or d.get("a")
        r["next"] = next_steps(r["kind"], preset, first, sig) if r["kind"] else []
    for x in summ.get("issues") or []:
        x["kind"] = "expect_" + x.get("got", "high")
        x["next"] = next_steps(x["kind"], preset, None, x.get("signal"))
    meta = summ.get("meta") or {}
    summ["expect_source_text"] = source_text(meta.get("expect_source") or (preset or {}).get("expect_source"))
    rd_src = {x.get("name"): x.get("source") for x in (preset or {}).get("readings") or [] if isinstance(x, dict)}
    for st in summ.get("readings") or []:
        st["source_text"] = source_text(st.get("source") or rd_src.get(st.get("name")))
        steps = []
        if st.get("error"):
            steps += next_steps("readings_error", preset, None, st.get("ref"))
        for f, k in (("ALL ZERO", "readings_all_zero"), ("ALL ONES", "readings_all_ones"),
                     ("NO CHANGE WHILE SWEEPING", "readings_no_change")):
            if f in (st.get("flags") or []):
                steps += next_steps(k, preset)
        if not st.get("flags"):
            for b in st.get("bits") or []:
                if b.get("stuck") is not None:
                    steps += next_steps("readings_stuck_bit", preset, None, b.get("signal"))
                    break
        if st.get("partial"):
            steps += next_steps("readings_partial", preset, None, _first_missing(st))
        st["next"] = steps
    top = {}
    if summ.get("quiet"):
        top["quiet"] = next_steps("quiet", preset)
    if summ.get("truncated"):
        top["truncated"] = next_steps("truncated", preset)
    if (summ.get("meta") or {}).get("short"):
        top["short"] = next_steps("short", preset)
    summ["next"] = top
    return summ


# ------------------------------------------------------------------------------------------------ export (v4a B1)
# A capture leaves GATBOX as sigrok's own .sr (PulseView), as VCD (GTKWave, PulseView) or as CSV (a spreadsheet, a
# script). Both text forms come from sigrok's VCD stream, a line at a time, so a large capture is never held in memory.
# sigrok's VCD header has its own $date (the time of the conversion, in the machine's local time: no use to anyone), so
# GATBOX writes the capture's own time in UTC there and adds a $comment that says which capture it is. Signal names come
# from the capture's sidecar and are put into the $var lines here: sigrok's -C D0=/WR would drop every line not named.
# sigrok's own CSV labels each row one sample late (read 2026-12-22, sigrok-cli 0.7.2), so the CSV is written here too.

def _plain(v):
    """A value safe inside a VCD $comment or a CSV comment line: one line, no '$'."""
    return " ".join(str(v).replace("$", "").split())


def export_created(created):
    """A sidecar's 'created' (ISO 8601) in UTC, as 2026-12-09T05:00:00Z. One without a zone is shown as it was written,
    saying so: it can't be converted without guessing."""
    if not created:
        return "not recorded"
    try:
        t = datetime.datetime.fromisoformat(str(created))
    except ValueError:
        return "%s (as recorded)" % _plain(created)
    if t.tzinfo is None:
        return "%s (no time zone recorded)" % t.isoformat(timespec="seconds")
    return t.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def export_facts(meta, names=True):
    """What both exports say about the capture, as (label, value) pairs, from its sidecar."""
    rate = meta.get("samplerate")
    facts = [("capture", meta.get("id") or "?"),
             ("machine", meta.get("machine") or "none"),
             ("label", meta.get("label") or ""),
             ("rate", "%d Hz" % rate if rate else "not recorded"),
             ("samples", meta.get("samples") if meta.get("samples") is not None else "not recorded"),
             ("captured", export_created(meta.get("created"))),
             ("clock", meta.get("clock") or "not recorded"),
             ("source", meta.get("source") or "pi"),
             ("names", "signal names from the capture" if names else "sigrok's channel ids D0 to D7")]
    if meta.get("short"):
        facts.append(("SHORT", meta["short"]))
    return [(k, _plain(v)) for k, v in facts if v != ""]


def _export_names(channels, names):
    """{channel id: the name the export gives it}: the capture's signal names (whitespace becomes _, which VCD needs),
    or nothing when names is False. A name two lines share gets its channel id added."""
    out, seen = {}, {}
    if not names:
        return out
    for cid, nm in (channels or {}).items():
        nm = re.sub(r"\s+", "_", str(nm).strip().replace("$", ""))
        if nm:
            out[cid] = nm
    for cid, nm in out.items():
        seen.setdefault(nm.lower(), []).append(cid)
    for nm, cids in seen.items():
        if len(cids) > 1:
            for cid in cids:
                out[cid] = "%s_%s" % (out[cid], cid)
    return out


def _vcd_blocks(lines):
    """sigrok's VCD as (kind, header tokens, raw text): each header keyword's block whole (they can span lines), then
    each body line on its own as ('body', None, line)."""
    in_header, pending = True, []
    for raw in lines:
        if not in_header:
            yield "body", None, raw
            continue
        pending.append(raw)
        tok = " ".join(l.strip() for l in pending).split()
        if not tok:
            pending = []
            continue
        if "$end" not in tok:
            continue
        text, pending = "".join(pending), []
        if tok[0] == "$enddefinitions":
            in_header = False
        yield tok[0], tok, text
    if in_header:
        raise ValueError("VCD ended inside its header")


def export_vcd(lines, meta, names=True):
    """sigrok's VCD (`sigrok-cli -i x.sr -O vcd`) as GATBOX exports it, a line at a time: $date is the capture's time in
    UTC, a $comment says which capture it is, and the $var lines carry the signal names. The body is sigrok's, as is."""
    rename, used = _export_names(meta.get("channels"), names), set()
    dated = False

    def head():
        yield "$date %s $end\n" % export_created(meta.get("created"))
        yield "$comment\n" + "".join("  %s: %s\n" % kv for kv in [("GATBOX", "an export of a LOGIC capture")]
                                     + export_facts(meta, names)) + "$end\n"

    for kind, tok, text in _vcd_blocks(lines):
        if kind == "body":
            yield text
        elif kind == "$date":
            dated = True
            yield from head()
        elif kind == "$var" and len(tok) >= 6:
            if not dated:
                dated = True
                yield from head()
            nm = rename.get(tok[4], tok[4])
            if nm.lower() in used:
                nm = "%s_%s" % (nm, tok[4])
            used.add(nm.lower())
            yield " ".join(tok[:4] + [nm] + tok[5:]) + "\n"
        else:
            if not dated and kind in ("$timescale", "$scope", "$enddefinitions"):
                dated = True
                yield from head()
            yield text


def _csv_line(row):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerow(row)
    return buf.getvalue()


def export_csv(lines, meta, names=True, samplerate=None):
    """sigrok's VCD as a CSV, a line at a time: comment lines (#) with the capture's facts, a header row (sample, time_s,
    then one column per line, named), then one row per sample where any line changes, starting at sample 0. A line
    keeps its value until a row changes it. time_s is the sample number divided by the rate."""
    rename = _export_names(meta.get("channels"), names)
    rate = samplerate or meta.get("samplerate")
    timescale, codes, order, cols = None, {}, [], []
    cur, row_t, changed = {}, None, False

    def row(t):
        k = int(round(t * timescale * rate))
        return _csv_line([k, "%.9f" % (k / rate)] + [cur.get(c, "") for c in order])

    for kind, tok, text in _vcd_blocks(lines):
        if kind == "$timescale":
            num = "".join(tok[1:-1])
            digits = "".join(ch for ch in num if ch.isdigit())
            timescale = int(digits) * _UNITS[num[len(digits):]]
        elif kind == "$comment" and not rate:
            txt = " ".join(tok[1:-1])
            if " at " in txt:
                rate = _parse_rate(txt.rsplit(" at ", 1)[1])
        elif kind == "$var" and len(tok) >= 6:
            codes[tok[3]] = tok[4]
            order.append(tok[3])
            nm = rename.get(tok[4], tok[4])
            cols.append(nm if nm.lower() not in {c.lower() for c in cols} else "%s_%s" % (nm, tok[4]))
        elif kind == "$enddefinitions":
            if not rate or not timescale:
                raise ValueError("VCD has no samplerate/timescale")
            for k, v in [("GATBOX", "an export of a LOGIC capture")] + export_facts(meta, names):
                yield "# %s: %s\n" % (k, v)
            yield "# time_s = sample / %d Hz. One row per sample where a line changes; a line keeps its value until " \
                  "the next row that changes it.\n" % rate
            yield _csv_line(["sample", "time_s"] + cols)
        elif kind == "body":
            for t in text.split():
                if t[0] == "#":
                    t_now = int(t[1:])
                    if t_now == row_t:
                        continue                        # the same time again: its changes join the same row
                    if changed:
                        yield row(row_t)
                    row_t, changed = t_now, False
                elif t[0] in "01" and t[1:] in codes:
                    v = int(t[0])
                    if cur.get(t[1:]) != v:
                        cur[t[1:]] = v
                        changed = True
    if changed:
        yield row(row_t)


def _stats(vals):
    if not vals:
        return None
    return {"min": min(vals), "avg": sum(vals) / len(vals), "max": max(vals), "n": len(vals)}


MEASURE_CAP = 2_000_000   # transitions per channel used for width stats


def measure(cap, ch):
    """Edge counts, pulse widths and frequency for one channel, in seconds and Hz."""
    c = cap.channels[ch]
    e = c["edges"]
    n = len(e)
    partial = n > MEASURE_CAP
    if partial:
        e = e[:MEASURE_CAP]
    sr = cap.samplerate
    level = c["init"]
    highs, lows = [], []
    prev = None
    for idx in e:
        if prev is not None:
            w = (idx - prev) / sr
            # the level *before* this toggle is the pulse that just ended
            (highs if level == 1 else lows).append(w)
        prev = idx
        level ^= 1
    rises = cap.edges(ch, "rise")
    periods = [(rises[i + 1] - rises[i]) / sr for i in range(min(len(rises), MEASURE_CAP) - 1)]
    p = _stats(periods)
    end_level = c["init"] ^ (len(c["edges"]) & 1)
    return {
        "edges": len(c["edges"]),
        "rises": len(rises),
        "falls": len(c["edges"]) - len(rises),
        "init": c["init"],
        "end": end_level,
        "high": _stats(highs),
        "low": _stats(lows),
        "period": p,
        "freq": (1.0 / p["avg"]) if p and p["avg"] > 0 else None,
        "rate_per_s": (len(rises) / (cap.nsamples / sr)) if cap.nsamples else None,
        "partial": partial,
    }


def measure_all(cap):
    return {ch: measure(cap, ch) for ch in cap.order}


def _gate_ok(cap, gate, idx):
    """True if the gate channel is at its level at the edge or the sample before it.

    Checking both sides makes the gate tolerant of a select and a strobe that change in
    the same sample (e.g. /CS and /RD falling within one 42 ns sample at 24 MHz), and of
    a select that releases with the strobe's trailing edge."""
    if not gate:
        return True
    ch, lvl = gate["ch"], int(gate["level"])
    return cap.level(ch, idx) == lvl or cap.level(ch, max(idx - 1, 0)) == lvl


def run_check(cap, chk):
    """Timing check: every A edge must be followed by a B edge.

    chk = {name, a, a_edge, b, b_edge, gate: {ch, level} | None, gate_on: 'a'|'b'|'both',
           warn_us: float | None, max_us: float | None}

    For each (gated) A edge, the first (gated) B edge at or after it is found.
      - max_us set: latency <= warn_us -> pass, <= max_us -> warn, later -> fail (late);
        none within max_us -> fail (missing).
      - max_us None: a B edge before the next A edge -> pass, else fail (missing).
      - An A edge too close to the end of the capture to judge is 'incomplete', not a fail.
    One sample period of tolerance is added to the limits: an edge can only be placed to
    the nearest sample.
    """
    sr = cap.samplerate
    tol = 1.0 / sr
    for key in ("a", "b"):
        if chk[key] not in cap.channels:
            return {"name": chk.get("name"), "error": "no channel %s in this capture" % chk[key]}
    gate = chk.get("gate")
    if gate and gate.get("ch") not in cap.channels:
        return {"name": chk.get("name"), "error": "no gate channel %s" % gate.get("ch")}
    gate_on = chk.get("gate_on", "a")
    ga = gate if gate_on in ("a", "both") else None
    gb = gate if gate_on in ("b", "both") else None
    a_all = cap.edges(chk["a"], chk.get("a_edge", "fall"))
    b_all = cap.edges(chk["b"], chk.get("b_edge", "fall"))
    a_edges = [i for i in a_all if _gate_ok(cap, ga, i)]
    b_edges = [i for i in b_all if _gate_ok(cap, gb, i)] if gb else b_all
    warn_s = chk["warn_us"] * 1e-6 if chk.get("warn_us") is not None else None
    max_s = chk["max_us"] * 1e-6 if chk.get("max_us") is not None else None
    res = {"name": chk.get("name"), "a_count": len(a_edges), "b_count": len(b_edges),
           "pass": 0, "warn": 0, "fail": 0, "incomplete": 0, "lat": None,
           "fails": [], "warns": [], "warn_us": chk.get("warn_us"), "max_us": chk.get("max_us")}
    lats = []
    end = cap.nsamples
    for k, a in enumerate(a_edges):
        nxt = a_edges[k + 1] if k + 1 < len(a_edges) else None
        j = bisect_left(b_edges, a)
        b = b_edges[j] if j < len(b_edges) else None
        if max_s is not None:
            limit = a + (max_s + tol) * sr
            if b is not None and b <= limit:
                lat = (b - a) / sr
                lats.append(lat)
                if warn_s is None or lat <= warn_s + tol:
                    res["pass"] += 1
                else:
                    res["warn"] += 1
                    res["warns"].append(a)
            elif end < limit:
                res["incomplete"] += 1
            else:
                res["fail"] += 1
                res["fails"].append(a)
        else:
            stop = nxt if nxt is not None else end
            if b is not None and b < stop:
                lats.append((b - a) / sr)
                res["pass"] += 1
            elif nxt is None:
                res["incomplete"] += 1
            else:
                res["fail"] += 1
                res["fails"].append(a)
    res["lat"] = _stats(lats)
    res["first_a"] = a_edges[0] if a_edges else None
    res["first_fail"] = res["fails"][0] if res["fails"] else None
    res["fails"] = res["fails"][:200]
    res["warns"] = res["warns"][:200]
    if not a_edges:
        res["note"] = "no %s edges on %s%s" % (chk.get("a_edge", "fall"), chk["a"],
                                               " while the gate was active" if ga else "")
    return res


# A check names signals ("/WR"), and a capture's own channel names ({"D0": "/WR"}) say where each one was clipped, so
# a capture clipped in another order than its preset is still judged on the right lines (2026-12-09-logic-v2.md, C1).
# The v1 presets' checks named analyzer channels instead. Only one v1 preset had checks, adc0844, and its map is frozen
# here: an old sidecar's "D1" means the /WR that preset put on D1, whatever that capture's channels are called now.
# Converting through the capture's own names would judge a relabelled capture on the wrong line again.
V1_PRESET_MAPS = {"adc0844": {"D0": "/CS", "D1": "/WR", "D2": "/RD", "D3": "/INTR"}}


def is_channel_id(s):
    """D0..D7: an analyzer channel, as sigrok names it."""
    return isinstance(s, str) and len(s) == 2 and s[0] == "D" and s[1] in "01234567"


def _key(name):
    return name.strip().casefold() if isinstance(name, str) else ""


def _name_index(names):
    """{id: signal name} -> ({name key: id}, {name keys two channels share})."""
    by_name, dup = {}, set()
    for cid, nm in (names or {}).items():
        k = _key(nm)
        if not k:
            continue
        if k in by_name and by_name[k] != cid:
            dup.add(k)
        by_name.setdefault(k, cid)
    return by_name, dup


def resolve_check(chk, names, preset=None):
    """Bind a check to this capture's channels. NAMES: the capture's {id: signal name}; PRESET: the preset its sidecar
    names, for a v1 check written with channel ids.

    -> (the check with channel ids in a, b and gate.ch, info). info: map {signal: id} for every signal it found,
    not_clipped [signal] (no channel has that name), ambiguous [signal] (two channels have it), ungated (an optional
    gate's signal that isn't clipped: the check runs without the gate). A gate is required unless it says
    "required": false. A v1 check on a capture with no channel names at all stays bound by id, as v1 ran it."""
    legacy = V1_PRESET_MAPS.get(preset) or {}
    by_name, dup = _name_index(names)
    info = {"map": {}, "not_clipped": [], "ambiguous": [], "ungated": None}

    def bind(v):
        if is_channel_id(v):
            if v not in legacy or not by_name:
                return v, v                     # bound by id, as v1 ran it
            v = legacy[v]
        k = _key(v)
        if k in dup:
            if v not in info["ambiguous"]:
                info["ambiguous"].append(v)
            return None, v
        cid = by_name.get(k)
        if cid is not None:
            info["map"][v] = cid
        return cid, v

    out = dict(chk)
    missing = []
    for key in ("a", "b"):
        cid, sig = bind(chk.get(key))
        if cid is None:
            missing.append(sig)
        out[key] = cid
    gate = chk.get("gate")
    if gate:
        cid, sig = bind(gate.get("signal", gate.get("ch")))
        if cid is not None:
            out["gate"] = {"ch": cid, "level": gate.get("level", 0)}
        elif gate.get("required", True):
            missing.append(sig)
        else:
            out["gate"] = None
            info["ungated"] = sig
    info["not_clipped"] = [m for m in missing if m not in info["ambiguous"] and m not in info["not_clipped"]]
    return out, info


def run_checks(cap, checks, names=None, preset=None):
    """Every check on a capture. Without NAMES (and PRESET) each check is bound by channel id, as v1 ran them; with
    them, by signal name (resolve_check). A check whose signals aren't all clipped gets not_clipped instead of a
    verdict; a result carries map {signal: id} and a_ch / b_ch, the channels it was judged on."""
    if names is None and preset is None:
        return [run_check(cap, c) for c in (checks or [])]
    out = []
    for c in checks or []:
        rc, info = resolve_check(c, names, preset)
        base = {"name": c.get("name"), "map": info["map"], "ungated": info["ungated"]}
        if info["ambiguous"]:
            out.append(dict(base, error="two channels are named %s: rename one" % " and ".join(info["ambiguous"])))
        elif info["not_clipped"]:
            out.append(dict(base, not_clipped=info["not_clipped"]))
        else:
            r = run_check(cap, rc)
            r.update(base, a_ch=rc["a"], b_ch=rc["b"], gate_ch=(rc.get("gate") or {}).get("ch"))
            out.append(r)
    return out


READINGS_CAP = 100_000   # reference edges read per sample set
SERIES_POINTS = 1000     # values per slot sent for a sparkline; a longer series is thinned evenly
FLAG_MIN = 2             # readings before a bit can be STUCK or the word ALL ZERO / ALL ONES


def _series(name, ks, vals, pts):
    v = [vals[k] for k in ks]
    step = -(-len(ks) // SERIES_POINTS) or 1
    lo, hi = min(v), max(v)
    return {"name": name, "n": len(v), "min": lo, "max": hi, "spread": hi - lo,
            "still": hi == lo and len(v) >= FLAG_MIN, "step": step,
            "series": v[::step], "at": [pts[k] for k in ks[::step]]}


def readings(cap, sset, names=None, sweep=False):
    """READINGS (C2): read a set of bit lines at each edge of a reference line, as the chip's reader would.

    SSET = {name, ref, edge: 'rise'|'fall'|'any', at: 'before'|'after', bits: [{signal, weight}],
            slots: {gap_us, names: [..]} | None}. 'before' is the last sample before the edge, 'after' the first
    sample after it. Signals are found by NAMES ({id: signal name}, without case or spaces) or given as a channel id.
    SWEEP: the capture was taken while the inputs moved, so a slot that never changes is flagged.

    A bit that isn't clipped leaves the word partial: the value is the clipped bits' sum, and missing_weight is how
    much higher it could be. Slots: readings group into bursts (a gap over gap_us ends one). A burst within gap_us of
    the capture's start or end may be cut and is left out of the slots; the slot names are used only when every
    remaining burst has one reading per name, otherwise every reading is one series. Nothing is guessed: with no
    reference edge there are no readings, and error says why."""
    by_name, dup = _name_index(names)
    edge = sset.get("edge") if sset.get("edge") in ("rise", "fall", "any") else "rise"
    out = {"name": sset.get("name"), "ref": sset.get("ref"), "edge": edge,
           "at": "after" if sset.get("at") == "after" else "before", "ref_ch": None,
           "bits": [], "missing": [], "missing_weight": 0, "partial": False, "not_clipped": [], "ambiguous": [],
           "n": 0, "capped": False, "slots": [], "slotted": False, "bursts": 0, "dropped": 0, "slot_note": None,
           "flags": [], "error": None, "why": sset.get("why") or "", "source": sset.get("source"),
           "full": sum(int(b.get("weight") or 0) for b in sset.get("bits") or [])}

    def find(sig):
        if is_channel_id(sig) and sig in cap.channels:
            return sig
        k = _key(sig)
        lst = out["ambiguous"] if k in dup else out["not_clipped"]
        cid = None if k in dup else by_name.get(k)
        if cid is None or cid not in cap.channels:
            if sig not in lst:
                lst.append(sig)
            return None
        return cid

    ref_ch = out["ref_ch"] = find(out["ref"])
    bits = []
    for b in sset.get("bits") or []:
        sig, w = b.get("signal"), int(b.get("weight") or 0)
        cid = find(sig)
        if cid is None:
            out["missing"].append({"signal": sig, "weight": w})
            out["missing_weight"] += w
        else:
            bits.append((sig, w, cid))
            out["bits"].append({"signal": sig, "weight": w, "ch": cid, "n0": 0, "n1": 0, "stuck": None})
    out["partial"] = bool(out["missing"])
    word = {"rise": "rise", "fall": "fall", "any": "edge"}[edge]
    if ref_ch is None:
        why = "two channels are named %s" if out["ref"] in out["ambiguous"] else "%s isn't clipped"
        out["error"] = "no reference edge: " + why % out["ref"]
        return out
    if not bits:
        out["error"] = "no data line is clipped"
        return out
    edges = cap.edges(ref_ch, edge)
    if not len(edges):
        out["error"] = "no %s %s in this capture" % (out["ref"], word)
        return out
    if len(edges) > READINGS_CAP:
        edges, out["capped"] = edges[:READINGS_CAP], True
    off = -1 if out["at"] == "before" else 0
    pts = [max(i + off, 0) for i in edges]
    n = out["n"] = len(pts)
    vals = [0] * n
    for j, (sig, w, cid) in enumerate(bits):
        c = cap.channels[cid]
        e, init, ne, p, ones = c["edges"], c["init"], len(c["edges"]), 0, 0
        for k, i in enumerate(pts):               # both ascending: one walk per line, no search per reading
            while p < ne and e[p] <= i:
                p += 1
            if init ^ (p & 1):
                vals[k] += w
                ones += 1
        rb = out["bits"][j]
        rb["n0"], rb["n1"] = n - ones, ones
        if n >= FLAG_MIN and ones in (0, n):
            rb["stuck"] = 1 if ones else 0

    slots = sset.get("slots") or None
    snames = list((slots or {}).get("names") or [])
    note = None
    if snames:
        gap = float(slots.get("gap_us") or 0) * 1e-6 * cap.samplerate
        bursts, a = [], 0
        for k in range(1, n):
            if edges[k] - edges[k - 1] > gap:
                bursts.append((a, k))
                a = k
        bursts.append((a, n))
        end = edges[-1] if out["capped"] else cap.nsamples - 1
        kept = [(a, b) for a, b in bursts if edges[a] > gap and end - edges[b - 1] > gap]
        out["bursts"], out["dropped"] = len(kept), n - sum(b - a for a, b in kept)
        if kept and all(b - a == len(snames) for a, b in kept):
            out["slotted"] = True
            out["slots"] = [_series(nm, [a + s for a, b in kept], vals, pts) for s, nm in enumerate(snames)]
        elif kept:
            sizes = sorted({b - a for a, b in kept})
            span = str(sizes[0]) if len(sizes) == 1 else "%d to %d" % (sizes[0], sizes[-1])
            note = "bursts of %s readings, not %d: one series" % (span, len(snames))
        else:
            note = "no whole burst: every burst touches the capture's start or end"
    if not out["slotted"]:
        out["slot_note"] = note
        out["slots"] = [_series(out["name"] or "readings", list(range(n)), vals, pts)]

    if n >= FLAG_MIN:
        if all(b["n1"] == 0 for b in out["bits"]):
            out["flags"].append("ALL ZERO")
        elif all(b["n0"] == 0 for b in out["bits"]):
            out["flags"].append("ALL ONES")
        elif sweep and any(s["still"] for s in out["slots"]):
            out["flags"].append("NO CHANGE WHILE SWEEPING")
    return out


def run_readings(cap, sets, names=None, sweep=False):
    """Every sample set on a capture (readings)."""
    return [readings(cap, s, names, sweep) for s in (sets or [])]


def line_states(cap):
    """Per channel: 'moving' (it has an edge), else 'high' or 'low' (its level all through), and its edge count. What
    CLIP CHECK shows on the clip map, and what says a capture caught nothing at all."""
    out = {}
    for ch in cap.order:
        c = cap.channels[ch]
        n = len(c["edges"])
        out[ch] = {"state": "moving" if n else ("high" if c["init"] else "low"), "edges": n}
    return out


_WANT = {"moves": "move", "low": "sit LOW", "high": "sit HIGH"}
_GOT = {"moving": "moves", "high": "is stuck HIGH", "low": "is stuck LOW"}


def expectations(lines, names, expect):
    """A preset's expectations ({signal: 'moves'|'low'|'high'}) against line_states: [{signal, ch, want, got, text}]
    for each one the line doesn't meet. A signal no channel is named is left out (the checks say NOT CLIPPED)."""
    by_name, dup = _name_index(names)
    out = []
    for sig, want in (expect or {}).items():
        k = _key(sig)
        cid = None if k in dup else by_name.get(k)
        if cid is None or cid not in lines or want not in _WANT:
            continue
        got = lines[cid]["state"]
        if got == {"moves": "moving"}.get(want, want):
            continue
        if got == "high":
            why = "hook off its leg?"                 # this analyzer reads a loose hook HIGH
        elif got == "moving":
            why = "hook on the wrong pin?"
        else:
            why = "hook on the wrong pin, or the board not running?"
        out.append({"signal": sig, "ch": cid, "want": want, "got": got,
                    "text": "%s should %s but %s: %s" % (sig, _WANT[want], _GOT[got], why)})
    return out


def view(cap, a, b, px):
    """Render data for samples [a, b) across px pixel columns.

    Per channel: the level at `a`, then either the exact edges in the window (when there
    are few enough to draw one by one) or per-column transition counts (a busy column is
    drawn as a solid bar) plus each column's starting level."""
    last = max(cap.nsamples - 1, 0)
    a = min(max(0, int(a)), last)                   # a start past the end shows the last sample
    b = min(cap.nsamples, int(b))
    if b <= a:
        b = min(max(cap.nsamples, 1), a + 1)
    px = max(16, min(int(px), 4096))
    out = {"a": a, "b": b, "px": px, "ch": {}}
    for ch in cap.order:
        e = cap.channels[ch]["edges"]
        lo = bisect_left(e, a)
        hi = bisect_left(e, b)
        start = cap.level(ch, a - 1) if a > 0 else cap.channels[ch]["init"]
        if hi - lo <= px * 2:
            out["ch"][ch] = {"start": start, "edges": list(e[lo:hi])}
        else:
            span = (b - a) / px
            counts, levels = [], []
            lvl = start
            pos = lo
            for col in range(px):
                c_end = a + (col + 1) * span
                nxt = bisect_left(e, c_end, pos, hi)
                levels.append(lvl)
                counts.append(nxt - pos)
                lvl ^= (nxt - pos) & 1
                pos = nxt
            out["ch"][ch] = {"start": start, "counts": counts, "levels": levels}
    return out


def fmt_time(s):
    """Engineering format: 41.67 ns, 32.0 µs, 16.68 ms, 1.25 s."""
    if s is None:
        return "—"
    a = abs(s)
    for div, unit in ((1, "s"), (1e-3, "ms"), (1e-6, "µs"), (1e-9, "ns")):
        if a >= div or unit == "ns":
            v = s / div
            return ("%.4g" % v) + " " + unit
    return "%g s" % s


# ------------------------------------------------------------------------------------------------ KNOWN GOOD (LOGIC v3)
COMPARE_OFF = 0.25        # a line's rate, or a check's average latency, this far off the known-good board's is a WARN
_STATE_WORDS = {"high": "sits HIGH", "low": "sits LOW", "moving": "moves"}


def _signals(summary):
    """{name key: (signal, channel id)} of a capture's summary: each channel by its name, an unnamed one by its id. Two
    channels sharing a name are left out (which one is which can't be said)."""
    names = (summary.get("meta") or {}).get("channels") or {}
    out, dup = {}, set()
    for ch in summary.get("lines") or {}:
        nm = names.get(ch) or ch
        k = _key(nm)
        if k in out:
            dup.add(k)
        out[k] = (nm, ch)
    for k in dup:
        out.pop(k, None)
    return out


def _off(here, ref):
    return isinstance(here, (int, float)) and isinstance(ref, (int, float)) and ref > 0 and abs(here - ref) / ref > COMPARE_OFF


def _per_s(x):
    for div, unit in ((1e6, " M"), (1e3, " k"), (1, "")):
        if abs(x) >= div or div == 1:
            return ("%.3g" % (x / div)) + unit


def compare(this, ref):
    """KNOWN GOOD (docs/plans/2026-12-10-logic-v3.md, C1): a capture's summary against a known-good board's (both as
    gatboxweb/logic.py summary() makes them). Lines are matched by signal name, so two captures clipped in another order
    still compare line for line. Nothing here says a board is good: the verdict is MATCHES (no finding) or DIFFERS.

    -> {verdict, bad, warn, same, findings: [{level: bad|warn|info, area, text}], only_here, only_ref, ranges}"""
    out = {"verdict": "MATCHES", "bad": 0, "warn": 0, "same": 0, "findings": [], "only_here": [], "only_ref": [], "ranges": [],
           "limit_text": source_text(THRESHOLDS["compare_off"]["source"])}

    def find(level, area, text, kind="compare_info", signal=None):
        out["findings"].append({"level": level, "area": area, "text": text, "kind": kind,
                                "next": next_steps(kind, signal=signal)})
        if level in ("bad", "warn"):
            out[level] += 1

    mt, mr = this.get("meta") or {}, ref.get("meta") or {}
    if (mt.get("preset") or "") != (mr.get("preset") or ""):
        find("info", "preset", "different presets (%s here, %s on the known-good board): compared by signal name"
             % (mt.get("preset") or "none", mr.get("preset") or "none"))
    A, B = _signals(this), _signals(ref)
    said = set()                                  # lines already reported stuck: their READINGS bit isn't said again
    # a data line's edge rate follows the values on it (a gun's aim moves them), and READINGS compares its bit: no rate verdict
    data = {_key(b.get("signal")) for cap in (this, ref) for st in cap.get("readings") or [] for b in st.get("bits") or []
            if b.get("signal")}
    for k in sorted(set(A) | set(B)):
        if k not in A:
            out["only_ref"].append(B[k][0])
            continue
        if k not in B:
            out["only_here"].append(A[k][0])
            continue
        (nm, ca), (_, cb) = A[k], B[k]
        sa = ((this.get("lines") or {}).get(ca) or {}).get("state")
        sb = ((ref.get("lines") or {}).get(cb) or {}).get("state")
        if sa != sb and sa in _STATE_WORDS and sb in _STATE_WORDS:
            find("bad", "line", "%s %s here; it %s on the known-good board" % (nm, _STATE_WORDS[sa], _STATE_WORDS[sb]),
                 "compare_line", nm)
            said.add(k)
            continue
        ra = ((this.get("measure") or {}).get(ca) or {}).get("rate_per_s")
        rb = ((ref.get("measure") or {}).get(cb) or {}).get("rate_per_s")
        if sa == "moving" and k not in data and _off(ra, rb):
            find("warn", "rate", "%s rises %s times a second here, %s on the known-good board" % (nm, _per_s(ra), _per_s(rb)),
                 "compare_rate", nm)
        else:
            out["same"] += 1
    if out["only_here"] or out["only_ref"]:
        find("info", "clips", "not on both: " + "; ".join(
            x for x in ("clipped here only: " + ", ".join(out["only_here"]) if out["only_here"] else "",
                        "on the known-good board only: " + ", ".join(out["only_ref"]) if out["only_ref"] else "") if x))

    rc = {c.get("name"): c for c in ref.get("checks") or [] if c.get("name")}
    for c in this.get("checks") or []:
        r = rc.get(c.get("name"))
        if r is None:
            continue
        nm = c.get("name")
        if c.get("error") or r.get("error") or c.get("not_clipped") or r.get("not_clipped"):
            find("info", "check", "%s: not judged on both, so not compared" % nm)
            continue
        fh, fr = c.get("fail") or 0, r.get("fail") or 0
        nh = (c.get("pass") or 0) + fh + (c.get("warn") or 0)
        nr = (r.get("pass") or 0) + fr + (r.get("warn") or 0)
        la, lb = (c.get("lat") or {}).get("avg"), (r.get("lat") or {}).get("avg")
        if fh and not fr and nr:
            find("bad", "check", "%s: %d of %d fail here; all %d pass on the known-good board" % (nm, fh, nh, nr),
                 "compare_check_fail")
        elif fh and fr:
            find("info", "check", "%s fails on the known-good board too (%d of %d there, %d of %d here)" % (nm, fr, nr, fh, nh),
                 "compare_fails_both")
        elif _off(la, lb):
            find("warn", "check", "%s: %s on average here, %s on the known-good board" % (nm, fmt_time(la), fmt_time(lb)),
                 "compare_check_slow")
        else:
            out["same"] += 1

    rr = {s.get("name"): s for s in ref.get("readings") or [] if s.get("name")}
    for s in this.get("readings") or []:
        r = rr.get(s.get("name"))
        if r is None:
            continue
        nm = s.get("name")
        if s.get("error") or r.get("error"):
            find("info", "reading", "%s: %s, so not compared" % (nm, s.get("error") or "nothing read on the known-good board"))
            continue
        new_flags = [f for f in s.get("flags") or [] if f not in (r.get("flags") or [])]
        for f in new_flags:
            find("bad", "reading", "%s: %s here, not on the known-good board" % (nm, f), "compare_reading_flag")
        if not new_flags:                         # a new ALL ZERO already says every bit is stuck: one line, not eight
            rb = {b.get("signal"): b for b in r.get("bits") or []}
            for b in s.get("bits") or []:
                o = rb.get(b.get("signal"))
                if not o or _key(b.get("signal")) in said:
                    continue
                if b.get("stuck") is not None and (o.get("n0") or 0) > 0 and (o.get("n1") or 0) > 0:
                    find("bad", "reading", "%s: %s always %d here; it changes on the known-good board" % (nm, b["signal"], b["stuck"]),
                         "compare_reading_stuck", b["signal"])
                else:
                    out["same"] += 1
        rs = {x.get("name"): x for x in r.get("slots") or []}
        for x in s.get("slots") or []:
            o = rs.get(x.get("name"))
            if o and x.get("n") and o.get("n"):
                out["ranges"].append({"set": nm, "slot": x.get("name"), "here": [x.get("min"), x.get("max")],
                                      "ref": [o.get("min"), o.get("max")]})
    if out["bad"] or out["warn"]:
        out["verdict"] = "DIFFERS"
    return out


def reference_order(caps, this_id, preset, machine):
    """The known-good captures COMPARE offers for a capture (rows as logicio.list_captures gives them): the same preset
    first, the same machine's before other machines', newest first; then every other one, newest first. The capture
    itself is never one of them."""
    refs = [c for c in caps if c.get("reference") and c.get("id") != this_id]
    same = [c for c in refs if (c.get("preset") or "") == (preset or "")]
    rest = [c for c in refs if (c.get("preset") or "") != (preset or "")]
    newest = lambda lst: sorted(lst, key=lambda c: c.get("id") or "", reverse=True)  # noqa: E731
    return newest([c for c in same if c.get("machine") == machine]) + newest([c for c in same if c.get("machine") != machine]) \
        + newest(rest)


def trigger_point(cap, trig):
    """The sample a triggered capture's edge is at (LOGIC v3, C3), or None. libsigrok's software trigger fires on the
    first matching edge after the capture starts and keeps up to PRE % of the samples from before it, so that edge is the
    first one of its kind in the file, at or before PRE % of the way in (earlier when the edge came before that much was
    kept). With PRE 0 the file starts on the sample after the edge: the line starts at the edge's level and the mark is
    sample 0. Anything else (no such edge where it should be) is None: the file doesn't show where it fired."""
    if not isinstance(trig, dict) or trig.get("edge") not in ("rise", "fall"):
        return None
    c = cap.channels.get(trig.get("ch"))
    if not c or not cap.nsamples:
        return None
    want = 1 if trig["edge"] == "rise" else 0
    p = cap.nsamples * int(trig.get("pre") or 0) // 100
    slack = max(2, cap.nsamples // 1000)
    lvl = c["init"]
    for e in c["edges"]:
        lvl ^= 1
        if lvl == want:
            return e if e <= p + slack else None
        if e > p + slack:
            break
    return 0 if p <= slack and c["init"] == want else None



# ------------------------------------------------------------------------------------------------ HUNT (v4b P1)
# What may stop a HUNT, in the order the tab lists them. The guided layer stops on the first three; COMPARE needs a
# known-good capture and is chosen on purpose.
HUNT_STOPS = ("check", "expect", "flags", "compare")


def hunt_verdict(summ, stop_on=HUNT_STOPS[:3], cmp=None):
    """Whether one HUNT capture should stop the HUNT: (kind, text) or None. summ is a capture's summary after annotate()
    (its checks carry a kind); cmp is logic.compare's result against the known-good capture, or None.
    - check: a check FAILs, or has nothing to check (its first line never made the edge it waits for). A check that
      isn't clipped, or can't run, says nothing about the board and never stops a HUNT.
    - expect: a line the preset expects to move sits still, one it expects HIGH or LOW moves, or no line moves at all.
    - flags: a READINGS set flags ALL ZERO, ALL ONES, NO CHANGE WHILE SWEEPING or a stuck bit.
    - compare: COMPARE says DIFFERS with at least one difference (a WARN alone doesn't stop it)."""
    stop_on = set(stop_on or ())
    if "check" in stop_on:
        for c in summ.get("checks") or []:
            if c.get("kind") == "check_fail":
                return "check_fail", "%s: %d FAIL" % (c.get("name") or "a check", c.get("fail") or 0)
            if c.get("kind") == "check_none":
                return "check_none", "%s: nothing to check" % (c.get("name") or "a check")
    if "expect" in stop_on:
        if summ.get("quiet"):
            return "quiet", "no line moved"
        for x in summ.get("issues") or []:
            return x.get("kind") or "expect", x.get("text") or "a line isn't as the preset expects"
    if "flags" in stop_on:
        for r in summ.get("readings") or []:
            if r.get("flags") and not r.get("error"):
                return "flags", "%s: %s" % (r.get("name") or "readings", ", ".join(r["flags"]))
    if "compare" in stop_on and cmp and cmp.get("verdict") == "DIFFERS" and cmp.get("bad"):
        first = next((f.get("text") for f in cmp.get("findings") or [] if f.get("level") == "bad"), "")
        return "compare", "DIFFERS from the known-good capture" + (": " + first if first else "")
    return None


# ------------------------------------------------------------------------------------------------ glitch search (v4b P3)
GLITCH_LIST_CAP = 2000          # pulses listed; the count goes on past it


def glitches(lines, ch, under_s, samplerate=None, limit=GLITCH_LIST_CAP):
    """Every pulse on channel ch (a VCD id such as "D3": sigrok's own names, so the VCD from logicio.vcd()) shorter
    than under_s, read from sigrok's VCD a line at a time, so the whole file is searched however many edges it has.
    A pulse runs from one edge of the line to its next. The stretch before the first edge and after the last one
    aren't pulses: their width isn't known. -> {ch, under_s, samplerate, sample_s, found, listed: [{at, width, level}],
    capped, one_sample}. at and width are in samples; level is the line's level during the pulse."""
    timescale, rate, code = None, samplerate, None
    out = {"ch": ch, "under_s": under_s, "samplerate": None, "sample_s": None, "found": 0, "listed": [], "capped": False,
           "one_sample": 0}
    level, last, under = None, None, None
    for kind, tok, text in _vcd_blocks(lines):
        if kind == "$timescale":
            num = "".join(tok[1:-1])
            digits = "".join(c for c in num if c.isdigit())
            timescale = int(digits) * _UNITS[num[len(digits):]]
        elif kind == "$comment" and not rate:
            txt = " ".join(tok[1:-1])
            if " at " in txt:
                rate = _parse_rate(txt.rsplit(" at ", 1)[1])
        elif kind == "$var" and len(tok) >= 6 and tok[4] == ch:
            code = tok[3]
        elif kind == "$enddefinitions":
            if not rate or not timescale:
                raise ValueError("VCD has no samplerate/timescale")
            if code is None:
                raise ValueError("no line %s in this capture" % ch)
            out["samplerate"], out["sample_s"] = rate, 1 / rate
            under = under_s * rate                       # in samples
        elif kind == "body":
            t = None
            for w in text.split():
                if w[0] == "#":
                    t = int(w[1:])
                elif w[0] in "01" and w[1:] == code:
                    v = int(w[0])
                    if level is None:                    # the line's first value (at #0): not an edge
                        level = v
                        continue
                    if v == level:
                        continue
                    k = int(round(t * timescale * rate))
                    if last is not None and k - last < under:
                        out["found"] += 1
                        out["one_sample"] += (k - last) <= 1
                        if len(out["listed"]) < limit:
                            out["listed"].append({"at": last, "width": k - last, "level": level})
                        else:
                            out["capped"] = True
                    level, last = v, k
    return out


# ------------------------------------------------------------------------------------------------ overlay (v4b P4)
def _first_edge(cap, ch, edge):
    c = cap.channels.get(ch)
    if not c:
        return None
    want = 1 if edge == "rise" else 0 if edge == "fall" else None
    lvl = c["init"]
    for e in c["edges"]:
        lvl ^= 1
        if want is None or lvl == want:
            return e
    return None


def align(cur, ref):
    """How the known-good capture lines up under this one (the overlay: a view only). cur and ref are
    {"cap": Capture, "names": {ch: signal}, "trigger_at": sample or None, "checks": [check defs]}.
    -> {"offset_s", "how", "map": {cur ch: ref ch}}: the ref's time t_ref = t_cur + offset_s. how is
    - "trigger": both captures have a trigger point;
    - "edge": the first edge (of its kind) of this capture's first check's first line, on both;
    - "start": neither, so both start at 0, and the tab offers ALIGN.
    map pairs the lines by signal name; a line named on one capture only has nothing under it."""
    cn = {ch: (n or "").strip() for ch, n in (cur.get("names") or {}).items() if (n or "").strip()}
    rn = {(n or "").strip().lower(): ch for ch, n in (ref.get("names") or {}).items() if (n or "").strip()}
    pairs = {ch: rn[n.lower()] for ch, n in cn.items() if n.lower() in rn
             and ch in cur["cap"].channels and rn[n.lower()] in ref["cap"].channels}
    cr, rr = cur["cap"].samplerate, ref["cap"].samplerate
    if cur.get("trigger_at") is not None and ref.get("trigger_at") is not None:
        return {"offset_s": ref["trigger_at"] / rr - cur["trigger_at"] / cr, "how": "trigger", "map": pairs}
    for d in (cur.get("checks") or [])[:1]:
        sig = (d.get("a") or "").strip().lower()
        ch = next((c for c, n in cn.items() if n.lower() == sig), None)
        if ch in pairs:
            a, b = _first_edge(cur["cap"], ch, d.get("a_edge")), _first_edge(ref["cap"], pairs[ch], d.get("a_edge"))
            if a is not None and b is not None:
                return {"offset_s": b / rr - a / cr, "how": "edge", "map": pairs, "on": d.get("a")}
    return {"offset_s": 0.0, "how": "start", "map": pairs}

# Where each GATBOX threshold above comes from (v4a B3; source_text says it in plain words).
THRESHOLDS = {
    "compare_off": {"value": COMPARE_OFF, "source": {
        "kind": "gatbox", "why": "a line's rate, or a check's average time, 25 % away from the known-good board's is a "
                                 "WARN. Set in the v3 build (2026-12-10), not measured."}},
    "flag_min": {"value": FLAG_MIN, "source": {
        "kind": "gatbox", "why": "two readings at least before a bit is STUCK or a set is ALL ZERO or ALL ONES: one reading "
                                 "can't show that a line never changes."}},
    "check_tolerance": {"value": "one sample", "source": {
        "kind": "gatbox", "why": "an edge can only be placed to the nearest sample, so each time limit gets one sample of "
                                 "slack."}},
}

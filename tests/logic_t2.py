# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""A synthetic T2 gun ADC cycle for the LOGIC tests (docs/plans/2026-12-09-logic-v2.md, Task 2).

The timing is the cycle measured on a T2 driver board (the owner's T2 record of 2026-12-09), relative to /WR going
HIGH, which starts a conversion:

    -29 us     /RD HIGH          the ADC lets go of DB0-DB7; DB4-DB7 float HIGH (pull-ups), U1 still drives DB0-DB3
      0        /WR HIGH          the channel setting on DB0-DB3 (MA0-MA3) latches; U1 lets go, so they float HIGH too
    +29.5 us   /INTR LOW         the conversion is done
    +77 us     /RD LOW           the result goes onto DB0-DB7; /INTR resets 0.17 us later
    +109 us    /WR LOW           U1 drives DB0-DB3 again, with the next channel's setting

Four cycles 187.5 us apart make a burst (Gun 1 X, Gun 1 Y, Gun 2 X, Gun 2 Y: MA1/MA0 count 00 to 11, MA2 = 1, MA3 = 0),
one burst every 18.3 ms. /CS is tied LOW. /WR and /RD rest LOW between bursts. A hook on nothing reads HIGH.

    python3 tests/logic_t2.py          rewrites the t2-cycle fixtures in tests/fixtures/logic/ (byte for byte the same)

The machine in the fixtures is invented, as in the other EXAMPLE captures. The sidecars copy the T2 readings preset
(data/gatbox-logic-presets.json), so a change to it means running this again.
"""

import io
import json
import os
import sys
import zipfile
from array import array

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
from gatboxlib import logic, logicio  # noqa: E402

CYCLE_US = 187.5
BURST_US = 18300.0
SIGNALS = ["/WR", "/RD", "/INTR", "/CS"] + ["DB%d" % i for i in range(8)]
SLOTS = ["Gun 1 X", "Gun 1 Y", "Gun 2 X", "Gun 2 Y"]

# The two clips of the T2 presets: the handshake, and the post-repair readings (DB0 doesn't fit on 8 channels).
HANDSHAKE = {"D0": "/WR", "D1": "/RD", "D2": "/INTR", "D3": "/CS"}
READINGS = {"D0": "/WR", **{"D%d" % i: "DB%d" % i for i in range(1, 8)}}


def ma(slot):
    """The channel setting U1 drives for a slot: MA1 MA0 from the slot, MA2 = 1, MA3 = 0."""
    return (slot & 3) | 4


def sweep(burst, slot):
    """A healthy board while both guns sweep: a slow triangle per slot, between 20 and 170."""
    t = (3 * burst + 37 * slot) % 300
    return 20 + (t if t < 150 else 300 - t)


def dead(burst, slot):
    """A dead ADC: every reading 0x00."""
    return 0


def _times(rate, ms, first_us):
    """The sample index of a time in microseconds, the sample count, and each burst's start time."""
    n = int(rate * ms / 1000)

    def s(us):
        return int(round(us * 1e-6 * rate))

    starts, b = [], 0
    while s(first_us + b * BURST_US - 29) < n:
        starts.append((b, first_us + b * BURST_US))
        b += 1
    return s, n, starts


def cycle(rate, ms, values=sweep, first_us=1000.0):
    """-> ({signal: (level at sample 0, [sample indices where it toggles])}, sample count) for a capture of MS at RATE
    whose first burst starts (its first /WR rise) FIRST_US in. A negative FIRST_US starts the capture mid-burst."""
    s, n, starts = _times(rate, ms, first_us)
    ev = {sig: [] for sig in SIGNALS}            # (sample, level) per signal, in time order

    def put(sig, at, level):
        ev[sig].append((at, level))

    def bus(lines, v, at):
        for i in lines:
            put("DB%d" % i, at, (v >> i) & 1)

    for b, t0 in starts:
        for k in range(4):
            t = t0 + k * CYCLE_US
            v = values(b, k) & 0xFF
            put("/RD", s(t - 29), 1)
            bus(range(4, 8), 0xFF, s(t - 29))
            put("/WR", s(t), 1)
            bus(range(0, 4), 0xFF, s(t))
            put("/INTR", s(t + 29.5), 0)
            put("/RD", s(t + 77), 0)
            bus(range(0, 8), v, s(t + 77))
            put("/INTR", s(t + 77) + max(1, s(0.17)), 1)
            put("/WR", s(t + 109), 0)
            bus(range(0, 4), ma((k + 1) % 4), s(t + 109))
    # At rest U1 drives the first slot's setting and DB4-DB7 hold the last result's top bits (0 before any).
    rest = {"/WR": 0, "/RD": 0, "/INTR": 1, "/CS": 0}
    rest.update({"DB%d" % i: (ma(0) >> i) & 1 for i in range(8)})
    out = {}
    for sig in SIGNALS:
        init, cur, edges = rest[sig], rest[sig], []
        for at, lv in ev[sig]:                   # already in time order
            if at >= n:
                break
            if at <= 0:                          # before the capture: it only sets the level at sample 0
                init = cur = lv
                continue
            if lv != cur:
                edges.append(at)
                cur = lv
        out[sig] = (init, edges)
    return out, n


def expected(rate, ms, values=sweep, first_us=1000.0):
    """[(burst, slot, value, sample of the /WR fall)] for every /WR fall inside the capture, in order."""
    s, n, starts = _times(rate, ms, first_us)
    out = []
    for b, t0 in starts:
        for k in range(4):
            at = s(t0 + k * CYCLE_US + 109)
            if 0 < at < n:
                out.append((b, k, values(b, k) & 0xFF, at))
    return out


def capture(rate, ms, clip, values=sweep, first_us=1000.0):
    """A logic.Capture of the cycle as the analyzer would record it with CLIP ({channel id: signal}) on the board.
    A channel with nothing clipped reads HIGH for the whole capture."""
    sig, n = cycle(rate, ms, values, first_us)
    chans = {}
    for i in range(8):
        cid = "D%d" % i
        init, edges = sig[clip[cid]] if cid in clip else (1, [])
        chans[cid] = {"init": init, "edges": array("q", edges)}
    return logic.Capture(rate, n, chans)


def sr_bytes(cap):
    """The capture as a sigrok session file (.sr), laid out as sigrok-cli 0.7.2 writes one: 4 MiB chunks, one byte a
    sample, D0 in bit 0. A fixed timestamp, so the same capture gives the same bytes."""
    marks = {}
    for i, cid in enumerate(cap.order):
        for e in cap.channels[cid]["edges"]:
            marks[e] = marks.get(e, 0) ^ (1 << i)
    level = sum(cap.channels[cid]["init"] << i for i, cid in enumerate(cap.order))
    raw, pos = bytearray(), 0
    for at in sorted(marks):
        raw += bytes([level]) * (at - pos)
        level ^= marks[at]
        pos = at
    raw += bytes([level]) * (cap.nsamples - pos)
    rate = cap.samplerate
    rate_s = "%g MHz" % (rate / 1e6) if rate >= 1e6 else "%g kHz" % (rate / 1e3)
    meta = ("[global]\nsigrok version=0.5.2\n\n[device 1]\ncapturefile=logic-1\ntotal probes=8\n"
            "samplerate=%s\ntotal analog=0\n%sunitsize=1\n" %
            (rate_s, "".join("probe%d=D%d\n" % (i + 1, i) for i in range(8))))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        def put(name, data, how):
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 9, 0, 0, 0))
            zi.compress_type = how
            z.writestr(zi, data)
        put("version", b"2", zipfile.ZIP_STORED)
        put("metadata", meta.encode(), zipfile.ZIP_DEFLATED)
        chunk = 4 * 1024 * 1024
        for k in range(0, max(len(raw), 1), chunk):
            put("logic-1-%d" % (k // chunk + 1), bytes(raw[k:k + chunk]), zipfile.ZIP_DEFLATED)
    return buf.getvalue()


# The fixtures: a 1 s readings capture at 4 MHz on a working board while both guns sweep, and the same on a dead ADC.
# Each starts mid-burst, so its first burst is cut, as a real capture's usually is.
FIXTURES = {
    "20261209_000000_EXAMPLE-t2-cycle-healthy": dict(values=sweep, notes=(
        "Synthetic, from the T2 record's cycle table: the readings clip (/WR, then DB1 to DB7) on a working board "
        "while both guns sweep. Each slot's value moves slowly.")),
    "20261209_000001_EXAMPLE-t2-cycle-dead": dict(values=dead, notes=(
        "Synthetic, from the T2 record's cycle table: the readings clip on a board whose ADC reads 0 on every "
        "channel while both guns sweep. The handshake still runs; only the data is gone.")),
}
RATE, MS, FIRST_US = 4_000_000, 1000, -250.0


def fixture_files(fid):
    """The .sr bytes and the sidecar's text, the sidecar as the job writes one with the T2 readings preset."""
    f = FIXTURES[fid]
    cap = capture(RATE, MS, READINGS, f["values"], FIRST_US)
    preset = logicio.load_presets(os.path.join(REPO, "data", "gatbox-logic-presets.json"))["adc0844-t2-readings"]
    meta = {
        "id": fid,
        "example": True,
        "created": "2026-12-09T00:00:00",
        "clock": "host",
        "samplerate": RATE,
        "samples": cap.nsamples,
        "duration_ms": MS,
        "driver": "synthetic",
        "machine": "widget-wars",
        "label": "EXAMPLE " + fid.split("EXAMPLE-")[1].replace("-", " "),
        "notes": f["notes"],
        "sweep": True,
        "preset": "adc0844-t2-readings",
        "channels": dict(READINGS),
        **logicio.from_preset(preset),
        "decoder": "",
    }
    return sr_bytes(cap), json.dumps(meta, indent=2, ensure_ascii=False) + "\n"


def main():
    fix = os.path.join(REPO, "tests", "fixtures", "logic")
    for fid in FIXTURES:
        sr, js = fixture_files(fid)
        with open(os.path.join(fix, fid + ".sr"), "wb") as fh:
            fh.write(sr)
        with open(os.path.join(fix, fid + ".json"), "w", encoding="utf-8") as fh:
            fh.write(js)
        print(fid, len(sr), "bytes")


if __name__ == "__main__":
    main()

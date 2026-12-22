# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""backend/gatboxlib/logic.py, the LOGIC tab's analysis. No analyzer, no sigrok for most of it.

    python3 -m unittest tests/test_logic.py        (bash tests/test-logic.sh runs it too)

The Fixtures class reads tests/fixtures/logic/ through sigrok-cli, as gatbox-web will. It is
skipped where sigrok-cli isn't installed, except under CI, where a missing sigrok-cli fails.
The fixtures: two real captures from the 12-06 bring-up (the Pi's GPIO17, no site data) and
the laptop tool's synthetic examples, with an invented machine.
"""

import json
import os
import shutil
import subprocess
import sys
import unittest
from array import array

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
sys.path.insert(0, os.path.join(REPO, "tests"))
from gatboxlib import logic, logicio  # noqa: E402
import logic_t2 as T2  # noqa: E402

FIX = os.path.join(REPO, "tests", "fixtures", "logic")
SIGROK = shutil.which("sigrok-cli")

# 8 channels at 1 MHz, as sigrok-cli 0.7.2 writes it (timescale 1 us).
VCD_1M = """$date Sun Dec  6 21:16:51 2026 $end
$version libsigrok 0.5.2 $end
$comment
  Acquisition with 8/8 channels at 1 MHz
$end
$timescale 1 us $end
$scope module libsigrok $end
$var wire 1 ! D0 $end
$var wire 1 " D1 $end
$var wire 1 # D2 $end
$var wire 1 $ D3 $end
$var wire 1 % D4 $end
$var wire 1 & D5 $end
$var wire 1 ' D6 $end
$var wire 1 ( D7 $end
$upscope $end
$enddefinitions $end
#0 1! 0" 0# 1$ 1% 0& 1' 1(
#10 0! 1"
#15 1!
#30 0!
#31 0"
#100
"""

# 24 MHz: sigrok uses a 100 ps timescale and rounds, so 1 sample = 416.67 -> 417/833/1250.
VCD_24M = """$comment
  Acquisition with 2/2 channels at 24 MHz
$end
$timescale 100 ps $end
$var wire 1 ! 0 $end
$var wire 1 " 1 $end
$enddefinitions $end
#0 1! 1"
#417 0!
#833 1!
#1250 0"
#416667
"""


def build(sr, n, chans):
    """chans: {id: (init, [edges])}"""
    return logic.Capture(sr, n, {k: {"init": i, "edges": array("q", e)} for k, (i, e) in chans.items()})


class ParseVCD(unittest.TestCase):
    def test_basic(self):
        cap = logic.parse_vcd(VCD_1M.splitlines())
        self.assertEqual(cap.samplerate, 1e6)
        self.assertEqual(cap.nsamples, 100)
        self.assertEqual(cap.order, ["D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7"])
        self.assertEqual(cap.channels["D0"]["init"], 1)
        self.assertEqual(list(cap.channels["D0"]["edges"]), [10, 15, 30])
        self.assertEqual(list(cap.channels["D1"]["edges"]), [10, 31])
        self.assertEqual(list(cap.channels["D7"]["edges"]), [])
        self.assertFalse(cap.truncated)

    def test_levels_and_edge_kinds(self):
        cap = logic.parse_vcd(VCD_1M.splitlines())
        self.assertEqual(cap.level("D0", 9), 1)
        self.assertEqual(cap.level("D0", 10), 0)
        self.assertEqual(cap.level("D0", 20), 1)
        self.assertEqual(list(cap.edges("D0", "fall")), [10, 30])
        self.assertEqual(list(cap.edges("D0", "rise")), [15])
        self.assertEqual(list(cap.edges("D1", "rise")), [10])

    def test_24mhz_rounding_and_digit_names(self):
        cap = logic.parse_vcd(VCD_24M.splitlines())
        self.assertEqual(cap.samplerate, 24e6)
        self.assertEqual(cap.order, ["D0", "D1"])            # "0"/"1" -> D0/D1
        self.assertEqual(list(cap.channels["D0"]["edges"]), [1, 2])
        self.assertEqual(list(cap.channels["D1"]["edges"]), [3])
        self.assertEqual(cap.nsamples, 1000)

    def test_samplerate_override(self):
        cap = logic.parse_vcd(VCD_1M.splitlines(), samplerate=1_000_000)
        self.assertEqual(cap.nsamples, 100)

    def test_truncated_header(self):
        with self.assertRaises(ValueError):
            logic.parse_vcd(["$timescale 1 us $end", "$var wire 1 ! D0 $end"])

    def test_edge_cap_stops_at_a_whole_timestamp(self):
        # Edges at 10 (two of them), 15, 30, 31. A cap of 2 keeps both edges at #10 and stops
        # at #15: the capture then covers samples 0..14, with nothing half-counted.
        cap = logic.parse_vcd(VCD_1M.splitlines(), max_edges=2)
        self.assertTrue(cap.truncated)
        self.assertEqual(cap.nsamples, 15)
        self.assertEqual(list(cap.channels["D0"]["edges"]), [10])
        self.assertEqual(list(cap.channels["D1"]["edges"]), [10])
        self.assertEqual(logic.measure(cap, "D0")["end"], 0)

    def test_edge_cap_not_reached(self):
        cap = logic.parse_vcd(VCD_1M.splitlines(), max_edges=5)
        self.assertFalse(cap.truncated)
        self.assertEqual(cap.nsamples, 100)


class Measure(unittest.TestCase):
    def test_square_wave(self):
        # 1 MHz sampling, 10 us high / 30 us low, starting low
        edges = []
        t = 30
        while t < 1000:
            edges += [t, t + 10]
            t += 40
        cap = build(1e6, 1000, {"D0": (0, edges)})
        m = logic.measure(cap, "D0")
        self.assertAlmostEqual(m["high"]["avg"], 10e-6)
        self.assertAlmostEqual(m["low"]["min"], 30e-6)
        self.assertAlmostEqual(m["freq"], 25_000)
        self.assertEqual(m["rises"], len(edges) // 2)

    def test_stuck(self):
        cap = build(1e6, 1000, {"D0": (1, [])})
        m = logic.measure(cap, "D0")
        self.assertEqual(m["edges"], 0)
        self.assertEqual(m["init"], 1)
        self.assertIsNone(m["high"])
        self.assertIsNone(m["freq"])


class Checks(unittest.TestCase):
    # 1 MHz: /CS D0, /WR D1, /RD D2, /INTR D3
    CHK = {"name": "conv", "a": "D1", "a_edge": "rise", "b": "D3", "b_edge": "fall",
           "gate": {"ch": "D0", "level": 0}, "gate_on": "a", "warn_us": 40, "max_us": 60}

    def cap(self, intr_falls, n=1000, extra_wr=()):
        # /WR strobes 100..101, 300..301, 500..501 with /CS low 99..102 etc.
        cs, wr = [], []
        for s in (100, 300, 500):
            cs += [s - 1, s + 2]
            wr += [s, s + 1]
        for s in extra_wr:                  # /WR with /CS high (another chip's write)
            wr += [s, s + 1]
        intr = []
        for f in intr_falls:
            intr += [f, f + 5]
        return build(1e6, n, {"D0": (1, sorted(cs)), "D1": (1, sorted(wr)), "D2": (1, []),
                              "D3": (1, sorted(intr))})

    def test_pass_warn_fail(self):
        # conversions end 30, 50 and 70 us after the /WR rise at 101, 301, 501
        r = logic.run_check(self.cap([131, 351, 571]), self.CHK)
        self.assertEqual((r["a_count"], r["pass"], r["warn"], r["fail"]), (3, 1, 1, 1))
        self.assertEqual(r["warns"], [301])
        self.assertEqual(r["fails"], [501])
        self.assertAlmostEqual(r["lat"]["min"], 30e-6)

    def test_missing(self):
        r = logic.run_check(self.cap([]), self.CHK)
        self.assertEqual((r["pass"], r["fail"]), (0, 3))
        self.assertEqual(r["first_fail"], 101)
        self.assertEqual(r["first_a"], 101)

    def test_gate_ignores_other_chips_writes(self):
        r = logic.run_check(self.cap([131, 331, 531], extra_wr=(200, 400)), self.CHK)
        self.assertEqual((r["a_count"], r["pass"], r["fail"]), (3, 3, 0))
        ungated = dict(self.CHK, gate=None)
        r2 = logic.run_check(self.cap([131, 331, 531], extra_wr=(200, 400)), ungated)
        self.assertEqual(r2["a_count"], 5)

    def test_incomplete_at_end(self):
        # capture ends 20 us after the last /WR rise: can't judge it
        r = logic.run_check(self.cap([131, 331], n=521), self.CHK)
        self.assertEqual((r["pass"], r["fail"], r["incomplete"]), (2, 0, 1))

    def test_before_next_mode(self):
        chk = {"name": "read", "a": "D3", "a_edge": "fall", "b": "D2", "b_edge": "fall",
               "max_us": None}
        cap = build(1e6, 1000, {"D2": (1, [140, 142]), "D3": (1, [130, 135, 330, 335])})
        r = logic.run_check(cap, chk)
        self.assertEqual((r["a_count"], r["pass"], r["fail"], r["incomplete"]), (2, 1, 0, 1))
        cap2 = build(1e6, 1000, {"D2": (1, [140, 142]), "D3": (1, [130, 135, 330, 335, 530, 535])})
        r2 = logic.run_check(cap2, chk)
        self.assertEqual((r2["pass"], r2["fail"], r2["incomplete"]), (1, 1, 1))

    def test_bad_channel(self):
        r = logic.run_check(self.cap([]), dict(self.CHK, b="D9"))
        self.assertIn("error", r)


class CheckNames(unittest.TestCase):
    """C1 (2026-12-09-logic-v2.md): checks bind to signal names through the capture's own channel names.

    The capture is T2's measured cycle at 1 MHz (the T2 record's table, rounded to whole microseconds): /WR and /RD
    rest LOW, /CS is tied LOW, /INTR falls 30 us after /WR rises. Two bursts of four cycles 188 us apart."""

    STARTS = [100 + k * 188 for k in range(4)] + [5100 + k * 188 for k in range(4)]
    # the checks a v1 sidecar carries (bound by channel id, as the v1 adc0844 preset wrote them)
    V1 = json.load(open(os.path.join(FIX, "20261206_000000_EXAMPLE-t2-healthy.json"), encoding="utf-8"))["checks"]
    PRESET = {"D0": "/CS", "D1": "/WR", "D2": "/RD", "D3": "/INTR"}

    def cap(self, where):
        """WHERE: {signal: channel id}."""
        wr, rd, intr = [], [], []
        for t in self.STARTS:
            wr += [t, t + 109]
            rd += [t - 29, t + 77]
            intr += [t + 30, t + 77]
        lines = {"/WR": (0, wr), "/RD": (0, rd), "/INTR": (1, intr), "/CS": (0, [])}
        return build(1e6, 10_000, {where[sig]: lines[sig] for sig in lines})

    def test_clipped_in_another_order_wrong_by_id_right_by_name(self):
        # 12:33:59: /WR on D0 and /CS on D1, the other way round from the preset
        real = {"/WR": "D0", "/CS": "D1", "/RD": "D2", "/INTR": "D3"}
        cap = self.cap(real)
        by_id = logic.run_checks(cap, self.V1)
        self.assertEqual(by_id[0]["a_count"], 0)                       # judged /CS as /WR: nothing to check
        names = {ch: sig for sig, ch in real.items()}
        done, read = logic.run_checks(cap, self.V1, names, "adc0844")
        self.assertEqual((done["a_count"], done["pass"], done["fail"]), (8, 8, 0))
        self.assertAlmostEqual(done["lat"]["avg"], 30e-6)
        self.assertEqual((read["a_count"], read["pass"], read["fail"]), (8, 8, 0))
        self.assertEqual(done["map"], {"/WR": "D0", "/INTR": "D3", "/CS": "D1"})
        self.assertEqual((done["a_ch"], done["b_ch"], done["gate_ch"]), ("D0", "D3", "D1"))

    def test_not_clipped(self):
        cap = self.cap({"/WR": "D0", "/CS": "D1", "/RD": "D2", "/INTR": "D3"})
        done, read = logic.run_checks(cap, self.V1, {"D0": "/WR", "D1": "/CS", "D2": "/RD"}, "adc0844")
        self.assertEqual(done["not_clipped"], ["/INTR"])
        self.assertNotIn("pass", done)
        self.assertEqual(read["not_clipped"], ["/INTR"])

    def test_optional_gate(self):
        chk = {"name": "conv", "a": "/WR", "a_edge": "rise", "b": "/INTR", "b_edge": "fall",
               "gate": {"signal": "/CS", "level": 0, "required": False}, "gate_on": "a", "warn_us": 40, "max_us": 60}
        cap = self.cap({"/WR": "D0", "/CS": "D1", "/RD": "D2", "/INTR": "D3"})
        names = {"D0": "/WR", "D2": "/RD", "D3": "/INTR"}                 # /CS tied LOW, not clipped
        (r,) = logic.run_checks(cap, [chk], names)
        self.assertEqual((r["ungated"], r["a_count"], r["pass"]), ("/CS", 8, 8))
        self.assertIsNone(r["gate_ch"])
        req = dict(chk, gate=dict(chk["gate"], required=True))
        (r2,) = logic.run_checks(cap, [req], names)
        self.assertEqual(r2["not_clipped"], ["/CS"])

    def test_old_sidecar_same_verdict(self):
        # clipped as the v1 preset says, names as it wrote them: by name gives exactly what v1 gave by id
        cap = self.cap({sig: ch for ch, sig in self.PRESET.items()})
        keys = ("a_count", "b_count", "pass", "warn", "fail", "incomplete", "lat", "fails", "warns")
        old = logic.run_checks(cap, self.V1)
        new = logic.run_checks(cap, self.V1, dict(self.PRESET), "adc0844")
        self.assertEqual([{k: r[k] for k in keys} for r in new], [{k: r[k] for k in keys} for r in old])
        self.assertEqual(old[0]["pass"], 8)

    def test_no_names_keeps_v1_binding(self):
        cap = self.cap({sig: ch for ch, sig in self.PRESET.items()})
        self.assertEqual(logic.run_checks(cap, self.V1, {}, "adc0844")[0]["pass"], 8)

    def test_names_match_without_case_and_spaces(self):
        cap = self.cap({sig: ch for ch, sig in self.PRESET.items()})
        names = {"D0": " /cs", "D1": "/Wr ", "D2": "/rd", "D3": "/intr"}
        self.assertEqual(logic.run_checks(cap, self.V1, names, "adc0844")[0]["pass"], 8)

    def test_two_channels_with_one_name(self):
        cap = self.cap({sig: ch for ch, sig in self.PRESET.items()})
        names = dict(self.PRESET, D4="/WR")
        done = logic.run_checks(cap, self.V1, names, "adc0844")[0]
        self.assertIn("two channels are named /WR", done["error"])


# READINGS (C2) on the synthetic T2 cycle (tests/logic_t2.py, from the T2 record's cycle table).
RESULT = {"name": "Result", "ref": "/WR", "edge": "fall", "at": "before",
          "bits": [{"signal": "DB%d" % i, "weight": 1 << i} for i in range(8)],
          "slots": {"gap_us": 1000, "names": T2.SLOTS}}
CHANNEL_SELECT = {"name": "Channel select", "ref": "/WR", "edge": "rise", "at": "before",
                  "bits": [{"signal": "DB%d" % i, "weight": 1 << i} for i in range(4)], "slots": None}


class Readings(unittest.TestCase):
    def read(self, clip=T2.READINGS, values=T2.sweep, ms=1000, first_us=-250.0, sset=RESULT, names=None, **kw):
        cap = T2.capture(4e6, ms, clip, values, first_us)
        return cap, logic.readings(cap, sset, clip if names is None else names, **kw)

    def test_healthy_sweep_by_slot(self):
        _, r = self.read(sweep=True)
        exp = T2.expected(4e6, 1000, T2.sweep, -250.0)
        self.assertEqual((r["error"], r["flags"], r["slotted"]), (None, [], True))
        self.assertEqual((r["n"], r["bursts"], r["dropped"]), (len(exp), 54, 3))     # the first burst is cut
        self.assertEqual([s["name"] for s in r["slots"]], T2.SLOTS)
        whole = [e for e in exp if e[0] >= 1]
        for k, s in enumerate(r["slots"]):
            want = [v & 0xFE for b, slot, v, at in whole if slot == k]
            self.assertEqual((s["series"], s["n"], s["spread"]), (want, 54, max(want) - min(want)))
            self.assertEqual(s["at"], [at - 1 for b, slot, v, at in whole if slot == k])   # the sample read
            self.assertFalse(s["still"])
        # DB0 doesn't fit beside /WR on 8 channels: the word is partial and each value may be 1 higher
        self.assertEqual((r["partial"], r["missing"], r["missing_weight"]), (True, [{"signal": "DB0", "weight": 1}], 1))
        self.assertEqual([b["ch"] for b in r["bits"]], ["D%d" % i for i in range(1, 8)])
        self.assertTrue(all(b["n0"] and b["n1"] and b["stuck"] is None for b in r["bits"]))

    def test_dead_adc_all_zero(self):
        _, r = self.read(values=T2.dead, sweep=True)
        self.assertEqual(r["flags"], ["ALL ZERO"])                 # not also NO CHANGE: ALL ZERO already says it
        self.assertEqual({b["stuck"] for b in r["bits"]}, {0})
        self.assertEqual(([s["spread"] for s in r["slots"]], r["n"]), ([0, 0, 0, 0], 219))

    def test_all_ones(self):
        _, r = self.read(values=lambda b, k: 0xFF)
        self.assertEqual(r["flags"], ["ALL ONES"])

    def test_no_change_while_sweeping(self):
        still = lambda b, k: 100 if k == 3 else T2.sweep(b, k)    # noqa: E731  Gun 2 Y never moves
        _, r = self.read(values=still, sweep=True)
        self.assertEqual(r["flags"], ["NO CHANGE WHILE SWEEPING"])
        self.assertEqual([s["still"] for s in r["slots"]], [False, False, False, True])
        _, r = self.read(values=still, sweep=False)              # not labelled a sweep: a still gun is no fault
        self.assertEqual(r["flags"], [])

    def test_cut_bursts_at_both_ends_are_dropped(self):
        # starts after the first burst's first reading and stops inside the fourth burst, after its third
        _, r = self.read(first_us=-200.0, ms=55.2)
        exp = T2.expected(4e6, 55.2, T2.sweep, -200.0)
        self.assertEqual([k for b, k, v, at in exp], [1, 2, 3] + [0, 1, 2, 3] * 2 + [0, 1, 2])
        self.assertEqual((r["slotted"], r["n"], r["bursts"], r["dropped"]), (True, 14, 2, 6))
        for k, s in enumerate(r["slots"]):
            self.assertEqual(s["series"], [v & 0xFE for b, slot, v, at in exp if slot == k and b in (1, 2)])

    def test_wrong_count_is_one_series(self):
        three = dict(RESULT, slots={"gap_us": 1000, "names": ["A", "B", "C"]})
        _, r = self.read(sset=three)
        self.assertFalse(r["slotted"])
        self.assertEqual(r["slot_note"], "bursts of 4 readings, not 3: one series")
        self.assertEqual(([s["name"] for s in r["slots"]], r["slots"][0]["n"]), (["Result"], r["n"]))

    def test_no_whole_burst(self):
        _, r = self.read(ms=5, first_us=500.0)                    # one burst, its first read 0.61 ms in: within gap_us
        self.assertEqual((r["slotted"], r["bursts"], r["n"]), (False, 0, 4))
        self.assertIn("no whole burst", r["slot_note"])

    def test_partial_word(self):
        # only the top four data lines on the board
        clip = {"D0": "/WR", "D4": "DB4", "D5": "DB5", "D6": "DB6", "D7": "DB7"}
        _, r = self.read(clip=clip)
        exp = T2.expected(4e6, 1000, T2.sweep, -250.0)
        self.assertEqual((r["partial"], r["missing_weight"]), (True, 15))
        self.assertEqual([m["signal"] for m in r["missing"]], ["DB0", "DB1", "DB2", "DB3"])
        self.assertEqual(r["slots"][1]["series"], [v & 0xF0 for b, k, v, at in exp if k == 1 and b >= 1])

    def test_a_loose_hook_reads_stuck_high(self):
        clip = dict(T2.READINGS)
        del clip["D5"]                                            # DB5 named on D5, but its hook is off the leg
        _, r = self.read(clip=clip, names=T2.READINGS)
        db5 = [b for b in r["bits"] if b["signal"] == "DB5"][0]
        self.assertEqual((db5["stuck"], db5["n0"]), (1, 0))
        self.assertEqual(r["flags"], [])

    def test_no_reference_line_invents_nothing(self):
        # a clip with data lines and no /WR or /RD: nothing says when to read them
        clip = {"D1": "DB1", "D2": "DB2", "D3": "DB3"}
        _, r = self.read(clip=clip)
        self.assertEqual(r["error"], "no reference edge: /WR isn't clipped")
        self.assertEqual((r["n"], r["slots"], r["flags"], r["ref_ch"]), (0, [], [], None))
        self.assertIn("/WR", r["not_clipped"])

    def test_reference_without_edges(self):
        cap = build(4e6, 1000, {"D0": (0, []), "D1": (1, [])})
        r = logic.readings(cap, RESULT, {"D0": "/WR", "D1": "DB1"})
        self.assertEqual((r["error"], r["n"]), ("no /WR fall in this capture", 0))

    def test_no_data_line(self):
        _, r = self.read(clip={"D0": "/WR"})
        self.assertEqual(r["error"], "no data line is clipped")

    def test_two_channels_with_one_name(self):
        _, r = self.read(names=dict(T2.READINGS, D7="/WR"))
        self.assertEqual(r["error"], "no reference edge: two channels are named /WR")

    def test_channel_select_at_the_wr_rise(self):
        # the generic layout's second set: MA0-MA3 latched at /WR's rise read 4, 5, 6, 7 (MA2 = 1, MA1/MA0 count)
        clip = {"D0": "/WR", "D4": "DB0", "D5": "DB1", "D6": "DB2", "D7": "DB3"}
        _, r = self.read(clip=clip, sset=CHANNEL_SELECT, ms=100, first_us=1000.0)
        self.assertEqual(r["slots"][0]["series"][:8], [4, 5, 6, 7, 4, 5, 6, 7])
        self.assertEqual((r["partial"], r["slotted"], r["slot_note"]), (False, False, None))
        # after the /WR fall, U1 has already put the next slot's setting on the bus
        after = dict(CHANNEL_SELECT, edge="fall", at="after")
        _, r = self.read(clip=clip, sset=after, ms=100, first_us=1000.0)
        self.assertEqual(r["slots"][0]["series"][:4], [5, 6, 7, 4])

    def test_signals_by_channel_id(self):
        sset = dict(RESULT, ref="D0", bits=[{"signal": "D%d" % i, "weight": 1 << i} for i in range(1, 8)])
        _, r = self.read(sset=sset, names={})
        self.assertEqual((r["error"], r["slotted"], r["partial"]), (None, True, False))

    def test_long_series_is_thinned(self):
        cap = build(1e6, 10_000_000, {"D0": (0, list(range(1, 9_000_000, 2))), "D1": (0, [])})
        r = logic.readings(cap, {"name": "x", "ref": "D0", "edge": "rise", "bits": [{"signal": "D1", "weight": 1}]})
        self.assertEqual((r["n"], r["capped"]), (logic.READINGS_CAP, True))
        s = r["slots"][0]
        self.assertEqual((s["n"], len(s["series"]), s["step"]), (logic.READINGS_CAP, 1000, 100))

    def test_fixtures_are_the_generator_output(self):
        for fid in T2.FIXTURES:
            sr, js = T2.fixture_files(fid)
            with open(os.path.join(FIX, fid + ".sr"), "rb") as f:
                self.assertEqual(f.read(), sr, fid + ": run python3 tests/logic_t2.py")
            with open(os.path.join(FIX, fid + ".json"), encoding="utf-8") as f:
                self.assertEqual(f.read(), js, fid)


class Lines(unittest.TestCase):
    """line_states and expectations (C6): what CLIP CHECK and a capture's own lines say about the hooks."""

    def test_states(self):
        cap = build(4e6, 1000, {"D0": (0, [10, 20]), "D1": (1, []), "D2": (0, [])})
        self.assertEqual(logic.line_states(cap), {"D0": {"state": "moving", "edges": 2},
                                                  "D1": {"state": "high", "edges": 0}, "D2": {"state": "low", "edges": 0}})

    def test_expectations(self):
        lines = {"D0": {"state": "high"}, "D1": {"state": "low"}, "D2": {"state": "moving"}, "D3": {"state": "high"},
                 "D4": {"state": "moving"}}
        names = {"D0": "/WR", "D1": "/RD", "D2": "/CS", "D3": "/INTR", "D4": "DB1"}
        expect = {"/WR": "moves", "/RD": "moves", "/CS": "low", "/INTR": "low", "DB1": "moves", "DB7": "moves",
                  "/OE": "high"}
        got = {i["signal"]: i["text"] for i in logic.expectations(lines, names, expect)}
        self.assertEqual(got, {
            "/WR": "/WR should move but is stuck HIGH: hook off its leg?",
            "/RD": "/RD should move but is stuck LOW: hook on the wrong pin, or the board not running?",
            "/CS": "/CS should sit LOW but moves: hook on the wrong pin?",
            "/INTR": "/INTR should sit LOW but is stuck HIGH: hook off its leg?"})   # DB7, /OE: not clipped, not judged
        self.assertEqual(logic.expectations(lines, dict(names, D4="/WR"), {"/WR": "moves"}), [])   # two named /WR

    def test_sweep_edit(self):
        m = logicio.edit({"id": "x"}, {"sweep": True}, {})
        self.assertIs(m["sweep"], True)
        with self.assertRaises(ValueError):
            logicio.edit(m, {"sweep": 1}, {})


class View(unittest.TestCase):
    def test_exact_and_bucketed(self):
        cap = build(1e6, 10_000, {"D0": (0, list(range(100, 10_000, 2)))})
        v = logic.view(cap, 0, 10_000, 100)
        self.assertIn("counts", v["ch"]["D0"])
        self.assertEqual(sum(v["ch"]["D0"]["counts"]), len(cap.channels["D0"]["edges"]))
        self.assertEqual(v["ch"]["D0"]["levels"][0], 0)
        v2 = logic.view(cap, 100, 140, 100)
        self.assertEqual(v2["ch"]["D0"]["edges"], list(range(100, 140, 2)))
        self.assertEqual(v2["ch"]["D0"]["start"], 0)
        v3 = logic.view(cap, 101, 140, 100)
        self.assertEqual(v3["ch"]["D0"]["start"], 1)

    def test_clamps(self):
        cap = build(1e6, 100, {"D0": (0, [])})
        v = logic.view(cap, -50, 10_000, 5)
        self.assertEqual((v["a"], v["b"], v["px"]), (0, 100, 16))

    def test_start_past_the_end(self):
        # The laptop tool returned a > b here (a window that ends before it starts).
        cap = build(1e6, 100, {"D0": (0, [50])})
        v = logic.view(cap, 500, 600, 100)
        self.assertEqual((v["a"], v["b"]), (99, 100))
        self.assertEqual(v["ch"]["D0"]["start"], 1)


class Format(unittest.TestCase):
    def test_fmt(self):
        self.assertEqual(logic.fmt_time(31e-6), "31 µs")
        self.assertEqual(logic.fmt_time(41.6667e-9), "41.67 ns")
        self.assertEqual(logic.fmt_time(None), "—")


class Presets(unittest.TestCase):
    """data/gatbox-logic-presets.json: every signal a check, a reading or an expectation names is one of the preset's
    channels (a reading's data line may be left off: the word is then partial)."""

    def setUp(self):
        self.p = logicio.load_presets(os.path.join(REPO, "data", "gatbox-logic-presets.json"))

    def test_shape(self):
        self.assertIn("blank", self.p)
        for pid, pr in self.p.items():
            with self.subTest(pid):
                self.assertTrue(set(pr["channels"]) <= {"D%d" % i for i in range(8)})
                names = set(pr["channels"].values())
                self.assertIn(pr["rate"], logicio.RATES)
                self.assertIn(pr["ms"], logicio.DURATIONS_MS)
                logicio.check_capture(pr["rate"], pr["ms"])     # within its rate's length (C4)
                for chk in pr["checks"]:
                    gate = chk.get("gate") or {}
                    used = {chk["a"], chk["b"]} | ({gate.get("signal", gate.get("ch"))} if gate else set())
                    self.assertTrue(used <= names, chk["name"])
                for rs in pr.get("readings", []):
                    self.assertIn(rs["ref"], names, rs["name"])
                    self.assertTrue({b["signal"] for b in rs["bits"]} & names, rs["name"])
                    self.assertIn(rs["edge"], ("rise", "fall", "any"))
                self.assertTrue(set(pr.get("expect", {})) <= names)
                self.assertTrue(set(pr.get("expect", {}).values()) <= {"moves", "low", "high"})
                self.assertTrue(all(isinstance(v, int) for v in pr.get("pins", {}).values()))
                if pr["decoder"]:
                    logicio.check_spec(pr["decoder"])

    def test_the_analyzer_truths(self):
        # The page tells the truth about the analyzer: these words reach it through the Blank preset's hint.
        clip = self.p["blank"]["clip"]
        for words in ("5.25 V max", "TTL or 3.3 V", "ground first", "reads HIGH"):
            self.assertIn(words.lower(), clip.lower())
        for pid in ("adc0844", "adc0844-t2", "adc0844-t2-readings"):
            for words in ("reads HIGH", "5.25 V", "DMM", "ground"):
                self.assertIn(words.lower(), self.p[pid]["clip"].lower(), pid)
        for pid in ("adc0844-t2", "adc0844-t2-readings"):
            self.assertIn("DGND, pin 10", self.p[pid]["clip"])

    def test_t2_pins_are_the_records(self):
        # the T2 record's confirmed pinout, nothing else
        pins = {"/RD": 1, "/CS": 2, "DB7": 9, "DB6": 11, "DB5": 12, "DB4": 13, "DB3": 14, "DB2": 15, "DB1": 16,
                "DB0": 17, "/INTR": 18, "/WR": 19}
        for pid in ("adc0844-t2", "adc0844-t2-readings"):
            self.assertEqual(self.p[pid]["pins"], {k: v for k, v in pins.items() if k in self.p[pid]["pins"]}, pid)
        self.assertNotIn("pins", self.p["adc0844"])               # the generic one points at the datasheet

    def test_t2_handshake_passes_on_the_t2_cycle(self):
        pr = self.p["adc0844-t2"]
        cap = T2.capture(24e6, 250, T2.HANDSHAKE)
        done, read = logic.run_checks(cap, pr["checks"], pr["channels"], "adc0844-t2")
        bursts = len({b for b, *_ in T2.expected(24e6, 250, first_us=1000.0)})
        self.assertEqual((done["a_count"], done["pass"], done["warn"], done["fail"]), (4 * bursts, 4 * bursts, 0, 0))
        self.assertEqual((read["pass"], read["fail"]), (4 * bursts, 0))
        self.assertTrue(28e-6 <= done["lat"]["min"] and done["lat"]["max"] <= 31.3e-6)
        self.assertEqual(done["map"], {"/WR": "D0", "/INTR": "D2", "/CS": "D3"})
        # /CS is tied LOW on this board: without its hook every edge counts, and nothing changes
        nocs = {k: v for k, v in pr["channels"].items() if v != "/CS"}
        done2, _ = logic.run_checks(T2.capture(24e6, 250, nocs), pr["checks"], nocs, "adc0844-t2")
        self.assertEqual((done2["ungated"], done2["pass"]), ("/CS", 4 * bursts))
        # the generic preset's checks, by name, say the same about the T2 clip
        gen = logic.run_checks(cap, self.p["adc0844"]["checks"], pr["channels"], "adc0844")
        self.assertEqual([r["pass"] for r in gen], [4 * bursts] * 2)

    def test_t2_readings(self):
        rs = self.p["adc0844-t2-readings"]
        self.assertEqual((rs["rate"], rs["ms"]), (4_000_000, 5000))     # the owner's Q4: a gun sweep wants 5 s at 4 MHz
        cap = T2.capture(4e6, 1000, rs["channels"], T2.dead, T2.FIRST_US)
        r, = logic.run_readings(cap, rs["readings"], rs["channels"], sweep=True)
        self.assertEqual((r["flags"], r["missing_weight"], [s["name"] for s in r["slots"]]), (["ALL ZERO"], 1, T2.SLOTS))
        r, = logic.run_readings(T2.capture(4e6, 1000, rs["channels"]), rs["readings"], rs["channels"], sweep=True)
        self.assertEqual((r["flags"], r["slotted"]), ([], True))

    def test_generic_channel_select_and_low_bits(self):
        pr = self.p["adc0844"]
        clip = {"D0": "/CS", "D1": "/WR", "D2": "/RD", "D3": "/INTR", "D4": "DB0", "D5": "DB1", "D6": "DB2", "D7": "DB3"}
        self.assertEqual(pr["channels"], clip)
        result, select = logic.run_readings(T2.capture(4e6, 100, clip), pr["readings"], pr["channels"])
        self.assertEqual(select["slots"][0]["series"][:4], [4, 5, 6, 7])
        # On T2, U1 has driven the next input's setting onto DB0-DB3 since the /WR fall, so the generic Result (at the
        # /RD rise) reads 4 to 7 (MA2 = 1 on DB2), not the conversion: why the T2 readings preset reads at /WR's fall.
        self.assertEqual((result["partial"], result["missing_weight"]), (True, 240))
        self.assertEqual(result["slots"][0]["series"][:8], [4, 5, 6, 7] * 2)


class LogicIO(unittest.TestCase):
    """backend/gatboxlib/logicio.py: the archive's names and folders, sidecars, and sigrok's messages."""

    def setUp(self):
        import tempfile
        self.root = tempfile.mkdtemp(prefix="gatbox-logic-test-")
        self.addCleanup(shutil.rmtree, self.root)

    def put(self, folder, cid, sidecar=True, **meta):
        d = os.path.join(self.root, folder)
        os.makedirs(d, exist_ok=True)
        shutil.copyfile(os.path.join(FIX, "20261206_222102.sr"), os.path.join(d, cid + ".sr"))
        if sidecar:
            logicio.write_json(os.path.join(d, cid + ".json"), dict({"id": cid}, **meta))

    def test_ids(self):
        for bad in ("", "../x", "20261206_222102/../../etc", "20261206_222102.sr", "2026120_222102", None, 7,
                    "20261206_222102_" + "x" * 41, "20261206_222102_a b"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                logicio.check_id(bad)
        self.assertEqual(logicio.check_id("20261206_222102_pwm-17"), "20261206_222102_pwm-17")
        self.assertEqual(logicio.slugify("  Gun ADC / X axis!! "), "gun-adc-x-axis")

    def test_new_id_never_reuses_one(self):
        t = time_at(2026, 12, 7, 9, 30, 0)
        self.assertEqual(logicio.new_id("Gun X", self.root, t), "20261207_093000_gun-x")
        self.put("_unassigned", "20261207_093000_gun-x")
        self.put("widget-wars", "20261207_093000")
        self.assertEqual(logicio.new_id("Gun X", self.root, t), "20261207_093000_gun-x-2")
        self.assertEqual(logicio.new_id("", self.root, t), "20261207_093000_2")
        self.put("_unassigned", "20261207_093000_" + "y" * 40)
        long_id = logicio.new_id("y" * 60, self.root, t)
        self.assertEqual(long_id, "20261207_093000_" + "y" * 38 + "-2")
        logicio.check_id(long_id)

    def test_folders(self):
        self.assertEqual(logicio.folder_for(""), "_unassigned")
        self.assertEqual(logicio.folder_for(None), "_unassigned")
        self.assertEqual(logicio.folder_for("widget-wars"), "widget-wars")
        for bad in ("../roms", "Widget", "a/b", "_x", "-a"):
            with self.assertRaises(ValueError, msg=bad):
                logicio.folder_for(bad)

    def test_find_list_and_the_folder_is_the_machine(self):
        self.put("widget-wars", "20261207_093000_a", machine="something-else", label="A")
        self.put("_unassigned", "20261207_093100_b", sidecar=False)
        os.makedirs(os.path.join(self.root, "Not A Slug"))
        shutil.copyfile(os.path.join(FIX, "20261206_222102.sr"), os.path.join(self.root, "Not A Slug", "20261207_093200.sr"))
        folder, sr, js = logicio.find("20261207_093000_a", self.root)
        self.assertEqual((folder, os.path.basename(js)), ("widget-wars", "20261207_093000_a.json"))
        m = logicio.read_meta("20261207_093000_a", self.root)
        self.assertEqual((m["machine"], m["label"]), ("widget-wars", "A"))
        m2 = logicio.read_meta("20261207_093100_b", self.root)        # no sidecar: still opens
        self.assertEqual((m2["machine"], m2["checks"], m2["channels"]), ("", [], {}))
        ids = [r["id"] for r in logicio.list_captures(self.root)]
        self.assertEqual(ids, ["20261207_093100_b", "20261207_093000_a"])     # newest first; no stray folder
        self.assertEqual([r["id"] for r in logicio.list_captures(self.root, "widget-wars")], ["20261207_093000_a"])
        self.assertEqual([r["id"] for r in logicio.list_captures(self.root, "")], ["20261207_093100_b"])
        with self.assertRaises(FileNotFoundError):
            logicio.find("20261207_093200", self.root)

    def test_a_link_out_of_the_archive_is_not_followed(self):
        outside = os.path.join(self.root, "..", os.path.basename(self.root) + "-outside.sr")
        shutil.copyfile(os.path.join(FIX, "20261206_222102.sr"), outside)
        self.addCleanup(os.remove, outside)
        os.makedirs(os.path.join(self.root, "_unassigned"))
        os.symlink(os.path.realpath(outside), os.path.join(self.root, "_unassigned", "20261207_093000.sr"))
        with self.assertRaises(FileNotFoundError):
            logicio.find("20261207_093000", self.root)

    def test_move_keeps_the_id_and_never_overwrites(self):
        self.put("_unassigned", "20261207_093000", label="x", machine="")
        self.assertEqual(logicio.move("20261207_093000", "widget-wars", self.root), "widget-wars")
        self.assertFalse(os.path.exists(os.path.join(self.root, "_unassigned", "20261207_093000.sr")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "_unassigned", "20261207_093000.json")))
        m = logicio.read_meta("20261207_093000", self.root)
        self.assertEqual((m["machine"], m["label"]), ("widget-wars", "x"))
        with open(os.path.join(self.root, "widget-wars", "20261207_093000.json")) as f:
            self.assertEqual(json.load(f)["machine"], "widget-wars")
        # a pair already at the destination is never overwritten
        self.put("_unassigned", "20261207_093500")
        self.put("gizmo-galaxy", "20261207_093500")
        with self.assertRaises(FileExistsError):
            logicio.move("20261207_093500", "gizmo-galaxy", self.root)

    def test_edit(self):
        p = logicio.load_presets(os.path.join(REPO, "data", "gatbox-logic-presets.json"))
        m = logicio.edit({"id": "x", "label": "", "channels": {}}, {"label": "  Gun X ", "channels":
                         {"D0": " /CS ", "D8": "no", "x": "no", "D1": 5}}, p)
        self.assertEqual((m["label"], m["channels"]), ("Gun X", {"D0": "/CS"}))
        m = logicio.edit(m, {"preset": "i2c"}, p)
        self.assertEqual((m["decoder"], m["channels"]), ("i2c:scl=D1:sda=D0", {"D0": "SDA", "D1": "SCL"}))
        # a preset brings its readings, pins and expectations, and names sent with it win (a relabel survives)
        clip = {"D0": "/WR", "D1": "/CS", "D2": "/INTR", "D3": "/RD"}
        m = logicio.edit(m, {"preset": "adc0844-t2", "channels": clip}, p)
        self.assertEqual((m["channels"], m["checks"]), (clip, p["adc0844-t2"]["checks"]))
        self.assertEqual((m["pins"]["/WR"], m["expect"]["/CS"], m["readings"]), (19, "low", []))
        m = logicio.edit(m, {"preset": "adc0844-t2-readings"}, p)
        self.assertEqual((m["channels"]["D1"], m["readings"][0]["ref"], m["checks"]), ("DB1", "/WR", []))
        for bad in ({"preset": "nope"}, {"label": 5}, {"channels": ["D0"]}):
            with self.assertRaises(ValueError, msg=repr(bad)):
                logicio.edit(m, bad, p)

    def test_sr_info_reads_the_file_itself(self):
        self.assertEqual(logicio.sr_info(os.path.join(FIX, "20261206_222102.sr")), (4e6, 400_000))
        self.assertEqual(logicio.sr_info(os.path.join(FIX, "20261206_000000_EXAMPLE-t2-healthy.sr")), (24e6, 6_000_000))
        junk = os.path.join(self.root, "junk.sr")
        with open(junk, "wb") as f:
            f.write(b"not a zip")
        with self.assertRaises(ValueError):
            logicio.sr_info(junk)

    def test_caps(self):
        self.assertEqual(logicio.check_capture("4000000", 100), (4_000_000, 100, 400_000))
        for rate, ms in ((3_000_000, 100), (4_000_000, 7), ("x", 100)):
            with self.assertRaises(ValueError):
                logicio.check_capture(rate, ms)

    def test_decoder_specs(self):
        for ok in ("i2c:scl=D1:sda=D0", "uart:rx=D0:baudrate=115200", "spi"):
            logicio.check_spec(ok)
        for bad in ("i2c; rm -rf /", "-O", "i2c:scl=D1 --x", "", "I2C", "uart:rx=-D0", None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                logicio.check_spec(bad)

    def test_each_rate_stops_at_the_length_the_pi_returned_whole(self):
        # LOGIC v2's Task 0 on the Pi (2026-12-09), written to /tmp: 1 to 16 MHz came back whole at every length up to
        # 10 s; 24 MHz at 250 ms and 2 s, while 1 s, 5 s and 10 s stopped about 1.2 s in. So 10 s up to 16 MHz, and
        # 24 MHz keeps Task 0b's 2 s.
        self.assertEqual(sorted(logicio.MAX_MS), logicio.RATES)
        self.assertEqual({r: ms for r, ms in logicio.MAX_MS.items() if r <= 16_000_000},
                         {r: 10000 for r in logicio.RATES if r <= 16_000_000})
        self.assertEqual(logicio.MAX_MS[24_000_000], 2000)
        self.assertEqual(max(logicio.DURATIONS_MS), 10000)
        self.assertTrue(set(logicio.MAX_MS.values()) <= set(logicio.DURATIONS_MS))
        self.assertEqual(logicio.MAX_SAMPLES, 160_000_000)
        # C4's example: a gun sweep at 4 MHz for 10 s
        self.assertEqual(logicio.check_capture(4_000_000, 10000), (4_000_000, 10000, 40_000_000))
        self.assertEqual(logicio.check_capture(16_000_000, 10000), (16_000_000, 10000, 160_000_000))
        self.assertEqual(logicio.check_capture(24_000_000, 2000), (24_000_000, 2000, 48_000_000))
        for rate, ms in ((24_000_000, 5000), (24_000_000, 10000)):
            with self.assertRaises(ValueError) as e:
                logicio.check_capture(rate, ms)
            self.assertIn("24 MHz holds 2 s at most", str(e.exception))
        with self.assertRaises(ValueError):
            logicio.check_capture(4_000_000, 20000)            # not a length on offer

    def test_scan_counts_only_the_analyzer(self):
        # A plain `sigrok-cli --scan` on the Pi also lists libsigrok's demo device; it must never read as the analyzer.
        demo = "The following devices were found:\ndemo - Demo device with 13 channels: D0 D1 D2 D3 D4 D5 D6 D7 A0 A1 A2 A3 A4\n"
        fx2 = "fx2lafw:conn=1.3 - Saleae Logic [S/N: Saleae Logic] with 8 channels: D0 D1 D2 D3 D4 D5 D6 D7\n"
        real = logicio.run
        self.addCleanup(setattr, logicio, "run", real)
        logicio.run = lambda args, timeout: (0, demo, "")
        self.assertEqual(logicio.scan()["state"], "none")
        logicio.run = lambda args, timeout: (0, demo + fx2, "")
        r = logicio.scan()
        self.assertEqual(r["state"], "ready")
        self.assertTrue(r["text"].startswith("fx2lafw:conn=1.3 - Saleae Logic"))

    def test_sigrok_gets_a_home(self):
        # gatbox-web is a DynamicUser with no $HOME, and GLib inside sigrok-cli then complains on every run (the Pi,
        # Task 0b). sigrok-cli is given HOME=/tmp when the service has none.
        real, env = logicio.SIGROK, dict(os.environ)
        self.addCleanup(setattr, logicio, "SIGROK", real)
        self.addCleanup(os.environ.update, env)
        os.environ.pop("HOME", None)
        logicio.SIGROK = "sh"
        self.assertEqual(logicio.run(["-c", "echo $HOME"], 10)[1].strip(), "/tmp")
        os.environ["HOME"] = "/elsewhere"
        self.assertEqual(logicio.run(["-c", "echo $HOME"], 10)[1].strip(), "/elsewhere")

    def test_clean_err_drops_glibs_home_complaints(self):
        # word for word from the Pi, sigrok-cli under gatbox-web's sandbox (Task 0b, 2026-12-07)
        err = ("getpwuid_r(): failed due to unknown user id (62899)\n"
               "Could not find home directory: $HOME is not set, and user database could not be read.\n"
               "sr: fx2lafw: Unable to claim USB interface: LIBUSB_ERROR_BUSY.")
        self.assertEqual(logicio.clean_err(err), "sr: fx2lafw: Unable to claim USB interface: LIBUSB_ERROR_BUSY.")

    def test_hints_from_the_pis_own_messages(self):
        # sigrok-cli 0.7.2 on the Pi before sigrok-firmware-fx2lafw was installed (Task 0, 2026-12-07)
        nofw = ("sr: resource: Failed to open resource 'fx2lafw-saleae-logic.fw' (use loglevel 5/spew for details).\n"
                "sr: fx2lafw: Firmware upload failed for device 1.2 (logical), name fx2lafw-saleae-logic.fw.\n"
                "sr: fx2lafw: Unable to get version info: LIBUSB_ERROR_TIMEOUT.")
        self.assertIn("sigrok-firmware-fx2lafw", logicio.hint(nofw))
        self.assertIn("PulseView", logicio.hint("sr: fx2lafw: Unable to claim USB interface: LIBUSB_ERROR_BUSY"))
        self.assertIn("plugged in", logicio.hint("No devices found."))
        self.assertIsNone(logicio.hint("something new"))

    def test_python_warnings_are_not_sigrok_errors(self):
        err = ("/usr/share/libsigrokdecode/decoders/arm_itm/pd.py:116: SyntaxWarning: invalid escape sequence '\\s'\n"
               "  instpat = re.compile('\\s*([0-9a-fA-F]+)')\n"
               "srd: something real\n")
        self.assertEqual(logicio.clean_err(err), "srd: something real")

    def test_annotations(self):
        out = "4000-4000 i2c-1: Start\n4030-4310 i2c-1: Address write: 40\n4031-4040 i2c-1: 0\nnot a line\n"
        r = logicio.annotations(out, 4e6)
        self.assertEqual([l["text"] for l in r["lines"]], ["i2c-1: Start", "i2c-1: Address write: 40", "not a line"])
        self.assertAlmostEqual(r["lines"][1]["t"], 4030 / 4e6)
        self.assertEqual(len(logicio.annotations(out, 4e6, bits=True)["lines"]), 4)
        self.assertTrue(logicio.annotations("1-1 x\n" * 10, 1e6, limit=5)["truncated"])


def time_at(*ymdhms):
    import time
    return time.mktime(tuple(ymdhms) + (0, 0, -1))


def load(cid, **kw):
    """A fixture as gatbox-web reads it: sigrok-cli -i <file> -O vcd, the sidecar's samplerate."""
    with open(os.path.join(FIX, cid + ".json"), encoding="utf-8") as f:
        meta = json.load(f)
    p = subprocess.run([SIGROK, "-i", os.path.join(FIX, cid + ".sr"), "-O", "vcd"],
                       capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(p.stderr)
    return meta, logic.parse_vcd(p.stdout.splitlines(), samplerate=meta["samplerate"], **kw)


@unittest.skipUnless(SIGROK or os.environ.get("CI"), "sigrok-cli isn't installed (apt install sigrok-cli)")
class Fixtures(unittest.TestCase):
    def test_pwm_from_the_pi(self):
        # 20261206_222102: GPIO17 software PWM, 1 kHz 25 %, 4 MHz x 100 ms. The bring-up's numbers.
        _, cap = load("20261206_222102")
        self.assertEqual(cap.nsamples, 400_000)
        m = logic.measure(cap, "D0")
        self.assertAlmostEqual(m["freq"], 1000.3, delta=0.1)
        self.assertAlmostEqual(m["high"]["min"], 237e-6, delta=1e-6)
        self.assertAlmostEqual(m["high"]["max"], 300e-6, delta=1e-6)
        self.assertEqual(m["rises"], 100)
        for ch in ("D1", "D2", "D3", "D4", "D5", "D6", "D7"):       # unconnected inputs read HIGH
            self.assertEqual((logic.measure(cap, ch)["edges"], logic.measure(cap, ch)["init"]), (0, 1))

    def test_flat_lines_from_the_pi(self):
        # 20261206_221855: GPIO17 held LOW before the PWM started; nothing else connected.
        _, cap = load("20261206_221855")
        self.assertEqual([(logic.measure(cap, c)["edges"], logic.measure(cap, c)["init"]) for c in cap.order],
                         [(0, 0)] + [(0, 1)] * 7)

    def test_t2_healthy_passes_every_conversion(self):
        meta, cap = load("20261206_000000_EXAMPLE-t2-healthy")
        self.assertEqual(meta["machine"], "widget-wars")
        done, read = logic.run_checks(cap, meta["checks"])
        self.assertEqual((done["a_count"], done["pass"], done["warn"], done["fail"]), (60, 60, 0, 0))
        self.assertEqual((read["pass"], read["fail"]), (60, 0))
        self.assertTrue(29e-6 <= done["lat"]["min"] and done["lat"]["max"] <= 33.5e-6)

    def test_t2_dead_adc_fails_every_conversion(self):
        meta, cap = load("20261206_000001_EXAMPLE-t2-dead-adc")
        done, read = logic.run_checks(cap, meta["checks"])
        self.assertEqual((done["a_count"], done["pass"], done["fail"]), (60, 0, 60))
        self.assertEqual(logic.measure(cap, "D3")["edges"], 0)        # /INTR never moves
        self.assertIn("no fall edges on D3", read["note"])

    def test_examples_give_the_same_verdict_by_name(self):
        # the laptop tool's v1 sidecars (checks bound by id) through the C1 path
        for cid in ("20261206_000000_EXAMPLE-t2-healthy", "20261206_000001_EXAMPLE-t2-dead-adc"):
            meta, cap = load(cid)
            old = logic.run_checks(cap, meta["checks"])
            new = logic.run_checks(cap, meta["checks"], meta["channels"], meta["preset"])
            for o, n in zip(old, new):
                self.assertEqual({k: o[k] for k in o}, {k: n[k] for k in o}, cid)

    def test_t2_cycle_fixtures_read_as_generated(self):
        # the .sr files through sigrok-cli give the generator's readings
        for fid, values in (("20261209_000000_EXAMPLE-t2-cycle-healthy", T2.sweep),
                            ("20261209_000001_EXAMPLE-t2-cycle-dead", T2.dead)):
            meta, cap = load(fid)
            self.assertEqual((meta["machine"], meta["sweep"], cap.nsamples), ("widget-wars", True, 4_000_000))
            r = logic.readings(cap, RESULT, meta["channels"], meta["sweep"])
            want = logic.readings(T2.capture(4e6, 1000, T2.READINGS, values, T2.FIRST_US), RESULT, T2.READINGS, True)
            self.assertEqual(r, want, fid)
            self.assertEqual(r["flags"], [] if values is T2.sweep else ["ALL ZERO"])

    def test_edge_cap_on_a_real_file(self):
        _, cap = load("20261206_222102", max_edges=50)
        self.assertTrue(cap.truncated)
        self.assertLess(cap.nsamples, 400_000)
        m = logic.measure(cap, "D0")
        self.assertTrue(50 <= m["edges"] <= 51)
        self.assertAlmostEqual(m["freq"], 1000.3, delta=0.5)

    def test_i2c_example_decodes(self):
        meta, _ = load("20261206_000002_EXAMPLE-i2c")
        p = subprocess.run([SIGROK, "-i", os.path.join(FIX, "20261206_000002_EXAMPLE-i2c.sr"),
                            "-P", meta["decoder"], "-A", "i2c=address-read:address-write"],
                           capture_output=True, text=True, timeout=60)
        addrs = [l.split(": ")[-1] for l in p.stdout.splitlines() if "Address" in l]
        self.assertEqual(addrs, ["40", "41", "70"])


    def test_real_i2c_bus_scan(self):
        # 20261206_222425: a real bus scan, 4 MHz x 100 ms, decoded the way the LOGIC tab decodes (bit lines left out).
        # Every address from 0x08 to 0x77 once, reads for 0x30-0x37 and 0x50-0x5F, writes for the rest, all NACKed.
        meta, _ = load("20261206_222425")
        r = logicio.decode(os.path.join(FIX, "20261206_222425.sr"), meta["decoder"], meta["samplerate"])
        texts = [l["text"].split(": ", 1)[1] for l in r["lines"]]
        self.assertEqual((len(texts), r["truncated"]), (560, False))
        self.assertEqual([t.split(": ")[1] for t in texts if t.startswith("Address")],
                         ["%02X" % a for a in range(0x08, 0x78)])
        self.assertEqual([t.split(": ")[1] for t in texts if t.startswith("Address read")],
                         ["%02X" % a for a in [*range(0x30, 0x38), *range(0x50, 0x60)]])
        self.assertEqual([texts.count(w) for w in ("Start", "NACK", "ACK", "Stop")], [112, 112, 0, 112])


# KNOWN GOOD (LOGIC v3, C1): a capture's summary against a known-good board's, by signal name.
def summ(cap, names=None, preset="", checks=None, rsets=None, sweep=False):
    """What gatboxweb/logic.py summary() gives compare(): the parts it reads, from the real functions."""
    names = names or {}
    return {"meta": {"preset": preset, "channels": names}, "lines": logic.line_states(cap),
            "measure": logic.measure_all(cap), "checks": logic.run_checks(cap, checks, names, preset or None),
            "readings": logic.run_readings(cap, rsets, names, sweep)}


def square(period, n=10000, start=30):
    e, t = [], start
    while t + period // 2 < n:
        e += [t, t + period // 2]
        t += period
    return e


class Compare(unittest.TestCase):
    NAMES = {"D0": "CLK", "D1": "/RESET", "D2": "/IRQ"}

    def board(self, clk=100, reset=(1, []), irq=(1, square(1000)), names=None):
        return build(1e6, 10000, {"D0": (0, square(clk)), "D1": reset, "D2": irq})

    def test_the_same_board_matches(self):
        a = summ(self.board(), self.NAMES)
        r = logic.compare(a, summ(self.board(), self.NAMES))
        self.assertEqual((r["verdict"], r["bad"], r["warn"], r["same"]), ("MATCHES", 0, 0, 3))
        self.assertEqual(r["findings"], [])

    def test_clipped_in_another_order_still_matches(self):
        here = build(1e6, 10000, {"D0": (1, square(1000)), "D1": (1, []), "D2": (0, square(100))})
        r = logic.compare(summ(here, {"D0": "/irq", "D1": "/RESET ", "D2": "clk"}), summ(self.board(), self.NAMES))
        self.assertEqual((r["verdict"], r["same"]), ("MATCHES", 3))

    def test_a_stuck_line_is_a_difference(self):
        r = logic.compare(summ(self.board(irq=(1, [])), self.NAMES), summ(self.board(), self.NAMES))
        self.assertEqual((r["verdict"], r["bad"]), ("DIFFERS", 1))
        self.assertEqual(r["findings"][0]["text"], "/IRQ sits HIGH here; it moves on the known-good board")

    def test_a_rate_25_percent_off_is_to_look_at(self):
        r = logic.compare(summ(self.board(clk=140), self.NAMES), summ(self.board(), self.NAMES))
        self.assertEqual((r["verdict"], r["bad"], r["warn"]), ("DIFFERS", 0, 1))
        self.assertEqual(r["findings"][0]["area"], "rate")
        self.assertIn("CLK rises 7.1 k times a second here, 10 k on the known-good board", r["findings"][0]["text"])
        near = logic.compare(summ(self.board(clk=120), self.NAMES), summ(self.board(), self.NAMES))
        self.assertEqual(near["verdict"], "MATCHES")                 # 17 % off: inside COMPARE_OFF

    def test_lines_on_one_side_only_are_said_not_judged(self):
        r = logic.compare(summ(self.board(), dict(self.NAMES, D2="/NMI")), summ(self.board(), self.NAMES))
        self.assertEqual((r["verdict"], r["only_here"], r["only_ref"]), ("MATCHES", ["/NMI"], ["/IRQ"]))
        self.assertEqual(r["findings"][-1]["level"], "info")

    def test_unnamed_channels_compare_by_id(self):
        r = logic.compare(summ(self.board()), summ(self.board(irq=(0, []))))
        self.assertEqual(r["findings"][0]["text"], "D2 moves here; it sits LOW on the known-good board")

    def test_a_different_preset_is_said(self):
        a, b = summ(self.board(), self.NAMES), summ(self.board(), self.NAMES)
        a["meta"]["preset"] = "t2-gun-adc"
        r = logic.compare(a, b)
        self.assertEqual((r["verdict"], r["findings"][0]["level"]), ("MATCHES", "info"))
        self.assertIn("t2-gun-adc here, none on the known-good board", r["findings"][0]["text"])

    def test_checks(self):
        chk = [Checks.CHK]
        good = summ(Checks.cap(Checks, [121, 321, 521]), checks=chk)
        r = logic.compare(summ(Checks.cap(Checks, [131, 351, 571]), checks=chk), good)
        self.assertEqual((r["verdict"], r["bad"]), ("DIFFERS", 1))
        self.assertIn("conv: 1 of 3 fail here; all 3 pass on the known-good board", [f["text"] for f in r["findings"]])
        both = logic.compare(summ(Checks.cap(Checks, [171, 371, 571]), checks=chk),        # 70 us against 80 us: both fail
                             summ(Checks.cap(Checks, [181, 381, 581]), checks=chk))
        self.assertEqual((both["verdict"], both["findings"][-1]["level"]), ("MATCHES", "info"))
        self.assertIn("fails on the known-good board too", both["findings"][-1]["text"])
        slow = logic.compare(summ(Checks.cap(Checks, [151, 351, 551]), checks=chk), good)   # 50 us against 20 us
        self.assertEqual((slow["verdict"], slow["warn"], slow["findings"][-1]["area"]), ("DIFFERS", 1, "check"))

    def test_a_dead_adc_is_one_line_not_eight(self):
        rd = lambda values: summ(T2.capture(4e6, 1000, T2.READINGS, values, -250.0), T2.READINGS,  # noqa: E731
                                 rsets=[RESULT], sweep=True)
        good = rd(T2.sweep)
        r = logic.compare(rd(T2.dead), good)
        self.assertEqual((r["verdict"], r["bad"]), ("DIFFERS", 1))
        self.assertEqual(r["findings"][-1]["text"], "Result: ALL ZERO here, not on the known-good board")
        self.assertEqual([x["slot"] for x in r["ranges"]], T2.SLOTS)
        same = logic.compare(rd(T2.sweep), good)
        self.assertEqual((same["verdict"], same["same"]), ("MATCHES", 8 + 7))      # 8 lines, 7 bits (DB0 isn't clipped)
        self.assertEqual(same["ranges"][0]["here"], same["ranges"][0]["ref"])

    def test_a_stuck_bit(self):
        rd = lambda values: summ(T2.capture(4e6, 1000, T2.READINGS, values, -250.0), T2.READINGS,  # noqa: E731
                                 rsets=[RESULT], sweep=True)
        r = logic.compare(rd(lambda b, k: T2.sweep(b, k) | 0x40), rd(T2.sweep))
        self.assertEqual((r["verdict"], r["bad"]), ("DIFFERS", 1))                # the line, not the bit as well
        self.assertEqual(r["findings"][0]["text"], "DB6 sits HIGH here; it moves on the known-good board")
        # a bit stuck only where it's read (the bus moves between reads) is said by READINGS
        held = lambda b, k: T2.sweep(b, k) & ~0x40  # noqa: E731
        r = logic.compare(rd(held), rd(T2.sweep))
        self.assertIn("Result: DB6 always 0 here; it changes on the known-good board", [f["text"] for f in r["findings"]])

    def test_a_data_lines_edge_rate_isnt_judged(self):
        # a data line toggles as often as its values change, which a gun's aim decides: READINGS compares its bit instead
        rd = lambda values: summ(T2.capture(4e6, 1000, T2.READINGS, values, -250.0), T2.READINGS,  # noqa: E731
                                 rsets=[RESULT], sweep=True)
        here = rd(lambda b, k: (T2.sweep(b, k) & 0x0F) | 0x30)                   # DB6 and DB7 toggle 218 times, not 125
        r = logic.compare(here, rd(T2.sweep))
        self.assertEqual(r["warn"], 0)
        self.assertNotIn("rate", [f["area"] for f in r["findings"]])
        self.assertIn("Result: DB7 always 0 here; it changes on the known-good board", [f["text"] for f in r["findings"]])


# TRIGGER (LOGIC v3, C3): the request's check, sigrok-cli's argv, and where the edge is in the file.
class Trigger(unittest.TestCase):
    def test_the_record_says_the_edge_is_worked_out(self):
        # PHILOSOPHY.md §6: what is inferred is marked. sigrok doesn't record where it fired; trigger_point works it out
        from gatboxlib import records
        trig = {"ch": "D1", "signal": "/WR", "edge": "rise", "pre": 25, "wait_s": 5}
        S = {"meta": {"id": "x", "trigger": trig}, "samplerate": 1e6, "nsamples": 1000, "duration_s": 0.001}
        row = lambda S: next(r for sec in records.capture(S)["sections"] for r in sec["rows"] if r["label"] == "Trigger")  # noqa: E731
        self.assertIn("the edge at 250 µs, worked out from the file (sigrok doesn't record where it fired)",
                      row(dict(S, trigger_s=0.00025))["value"])
        self.assertTrue(row(dict(S, trigger_s=None))["value"].endswith("; the edge not found in the file"))

    def test_check(self):
        self.assertEqual(logicio.check_trigger({"ch": "D3", "edge": "fall", "pre": 25, "wait_s": 30}, {"D3": "/INTR"}),
                         {"ch": "D3", "signal": "/INTR", "edge": "fall", "pre": 25, "wait_s": 30})
        self.assertEqual(logicio.check_trigger({"ch": "D0", "edge": "rise"}),
                         {"ch": "D0", "signal": "", "edge": "rise", "pre": 0, "wait_s": 10})
        for none in (None, {}, False):
            self.assertIsNone(logicio.check_trigger(none))
        for bad in ({"ch": "D8", "edge": "rise"}, {"ch": "../x", "edge": "rise"}, {"ch": "D0", "edge": "both"},
                    {"ch": "D0", "edge": "rise", "pre": 33}, {"ch": "D0", "edge": "rise", "pre": True},
                    {"ch": "D0", "edge": "rise", "wait_s": 7}, {"ch": "D0", "edge": "rise", "wait_s": "10"}, ["D0", "rise"], "D0=r"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                logicio.check_trigger(bad)

    def test_argv(self):
        t = logicio.check_trigger({"ch": "D3", "edge": "fall", "pre": 25, "wait_s": 30})
        self.assertEqual(logicio.capture_args(4_000_000, 400_000, "/tmp/x.sr", t),
                         ["-d", "fx2lafw", "--config", "samplerate=4000000:captureratio=25", "--samples", "400000",
                          "--triggers", "D3=f", "-o", "/tmp/x.sr"])
        self.assertEqual(logicio.capture_args(4_000_000, 400_000, "/tmp/x.sr"),
                         ["-d", "fx2lafw", "--config", "samplerate=4000000", "--samples", "400000", "-o", "/tmp/x.sr"])

    def test_where_it_fired(self):
        rise = lambda pre: {"ch": "D0", "edge": "rise", "pre": pre}  # noqa: E731
        cap = build(1e6, 1000, {"D0": (0, [100, 150, 300, 350])})
        self.assertEqual(logic.trigger_point(cap, rise(10)), 100)          # 10 % kept: the edge at sample 100
        self.assertEqual(logic.trigger_point(cap, rise(50)), 100)          # fired before 50 % was kept: the first rise still
        self.assertIsNone(logic.trigger_point(cap, rise(0)))               # PRE 0 starts on the edge: a file that doesn't isn't one
        self.assertEqual(logic.trigger_point(build(1e6, 1000, {"D0": (1, [50, 100])}), rise(0)), 0)   # starts HIGH: sample 0
        self.assertEqual(logic.trigger_point(build(1e6, 1000, {"D0": (1, [100, 150])}), {"ch": "D0", "edge": "fall", "pre": 10}), 100)
        self.assertIsNone(logic.trigger_point(build(1e6, 1000, {"D0": (0, [400, 450])}), rise(10)))   # long after 10 %
        self.assertIsNone(logic.trigger_point(cap, {"ch": "D5", "edge": "rise", "pre": 10}))
        self.assertIsNone(logic.trigger_point(cap, None))


class ReferenceOrder(unittest.TestCase):
    def test_order(self):
        caps = [{"id": "20261201_1", "reference": True, "preset": "p", "machine": "b"},
                {"id": "20261202_1", "reference": True, "preset": "p", "machine": "a"},
                {"id": "20261203_1", "reference": True, "preset": "q", "machine": "a"},
                {"id": "20261204_1", "reference": True, "preset": "p", "machine": "b"},
                {"id": "20261205_1", "reference": False, "preset": "p", "machine": "a"},
                {"id": "20261206_1", "reference": True, "preset": "p", "machine": "a"}]
        got = [c["id"] for c in logic.reference_order(caps, "20261206_1", "p", "a")]
        self.assertEqual(got, ["20261202_1", "20261204_1", "20261201_1", "20261203_1"])
        self.assertEqual(logic.reference_order(caps, "x", None, None)[0]["id"], "20261206_1")  # no preset: newest first
        self.assertEqual(logic.reference_order([], "x", "p", "a"), [])



# sigrok's VCD header as sigrok-cli 0.7.2 writes it, and a body with two lines at 1 MHz (100 ns per tick).
VCD = """$date Tue Dec 22 07:13:47 2026 $end
$version libsigrok 0.5.2 $end
$comment
  Acquisition with 3/8 channels at 1 MHz
$end
$timescale 100 ns $end
$scope module libsigrok $end
$var wire 1 ! D0 $end
$var wire 1 " D1 $end
$var wire 1 # D2 $end
$upscope $end
$enddefinitions $end
#0 1! 0" 0#
#10 0!
#30 1"
#30 1!
#50
""".splitlines(keepends=True)


class Export(unittest.TestCase):
    META = {"id": "20261222_000000", "machine": "widget-wars", "samplerate": 1_000_000, "samples": 5,
            "created": "2026-12-22T01:02:03-06:00", "clock": "ntp", "channels": {"D0": "/WR", "D1": "gun x"}}

    def test_created_in_utc(self):
        self.assertEqual(logic.export_created("2026-12-22T01:02:03-06:00"), "2026-12-22T07:02:03Z")
        self.assertEqual(logic.export_created("2026-12-22T01:02:03"), "2026-12-22T01:02:03 (no time zone recorded)")
        self.assertEqual(logic.export_created(None), "not recorded")
        self.assertEqual(logic.export_created("yesterday $end"), "yesterday end (as recorded)")

    def test_vcd(self):
        out = "".join(logic.export_vcd(VCD, self.META))
        self.assertTrue(out.startswith("$date 2026-12-22T07:02:03Z $end\n$comment\n  GATBOX: an export of a LOGIC capture\n"))
        self.assertNotIn("Tue Dec 22", out)                         # sigrok's local-time $date is gone
        self.assertIn("  capture: 20261222_000000\n  machine: widget-wars\n", out)
        self.assertIn("$var wire 1 ! /WR $end\n$var wire 1 \" gun_x $end\n$var wire 1 # D2 $end\n", out)
        self.assertTrue(out.endswith("$enddefinitions $end\n#0 1! 0\" 0#\n#10 0!\n#30 1\"\n#30 1!\n#50\n"))
        self.assertEqual(out.count("$comment"), 2)                  # GATBOX's, then sigrok's own
        plain = "".join(logic.export_vcd(VCD, self.META, names=False))
        self.assertIn("$var wire 1 ! D0 $end", plain)
        self.assertIn("names: sigrok's channel ids D0 to D7", plain)

    def test_vcd_names_stay_unique(self):
        meta = dict(self.META, channels={"D0": "CLK", "D1": "clk", "D2": "D0"})
        out = "".join(logic.export_vcd(VCD, meta))
        self.assertIn("! CLK_D0 $end", out)
        self.assertIn("\" clk_D1 $end", out)
        self.assertIn("# D0 $end", out)

    def test_csv(self):
        rows = "".join(logic.export_csv(VCD, self.META)).splitlines()
        head = [r for r in rows if r.startswith("#")]
        body = [r for r in rows if not r.startswith("#")]
        self.assertIn("# captured: 2026-12-22T07:02:03Z", head)
        self.assertEqual(body, ["sample,time_s,/WR,gun_x,D2",
                                "0,0.000000000,1,0,0",          # sample 0, where sigrok's own CSV says 1 µs
                                "1,0.000001000,0,0,0",
                                "3,0.000003000,1,1,0"])         # two changes at one time: one row
        names0 = "".join(logic.export_csv(VCD, self.META, names=False)).splitlines()
        self.assertIn("sample,time_s,D0,D1,D2", names0)

    def test_csv_rate_from_vcd(self):
        meta = dict(self.META, samplerate=None)
        body = [r for r in "".join(logic.export_csv(VCD, meta)).splitlines() if not r.startswith("#")]
        self.assertEqual(body[2], "1,0.000001000,0,0,0")

    def test_short_said(self):
        out = "".join(logic.export_vcd(VCD, dict(self.META, short="got 3 of 5 samples")))
        self.assertIn("  SHORT: got 3 of 5 samples\n", out)

    def test_broken_header(self):
        with self.assertRaises(ValueError):
            list(logic.export_csv(VCD[:5], self.META))


class NextSteps(unittest.TestCase):
    """v4a B4: every kind of finding the code can produce has a next step, in plain words, with its reason."""
    KIND_RE = r'"((?:check|expect|readings|compare)_[a-z_]+|quiet|short|truncated|no_trigger)"'

    def test_every_step_has_words_and_a_reason(self):
        for kind, steps in logic.NEXT_STEPS.items():
            self.assertTrue(steps, kind)
            for do, why in steps:
                self.assertTrue(do.strip() and why.strip(), kind)
                self.assertNotIn("\u2014", do + why, kind)          # no em dashes in what the tab says

    def test_every_kind_the_code_names_has_steps(self):
        import re
        src = ""
        for f in ("backend/gatboxlib/logic.py", "tools/gatbox-logic"):
            with open(os.path.join(REPO, f), encoding="utf-8") as fh:
                src += fh.read()
        named = set(re.findall(self.KIND_RE, src)) | {"expect_" + g for g in logic._GOT}
        named -= {"check_spec"} | set(logic.THRESHOLDS)            # a function's name and the thresholds: not findings
        named = {k for k in named if not k.endswith(("_source", "_source_text"))}   # summary fields, not findings
        self.assertEqual(sorted(named - set(logic.NEXT_STEPS)), [])
        self.assertEqual(sorted(set(logic.NEXT_STEPS) - named), [])   # and nothing in the table that nothing produces

    def test_annotate(self):
        defs = [{"a": "/WR", "fail_hint": "suspect the ADC"}, {"a": "/RD", "none_hint": "no /RD"}, {"a": "/X"}, {}, {}]
        summ = {"meta": {"short": "got 3 of 5"}, "quiet": True, "truncated": True,
                "checks": [{"a_count": 5, "fail": 2, "warn": 0}, {"a_count": 0}, {"not_clipped": ["/X"]},
                           {"a_count": 5, "fail": 0, "warn": 1}, {"a_count": 5, "fail": 0, "warn": 0, "pass": 5}],
                "issues": [{"signal": "/CS", "got": "high", "want": "low"}, {"signal": "DB1", "got": "low", "want": "moves"}],
                "readings": [{"flags": ["ALL ZERO"], "bits": [{"signal": "DB0", "stuck": 0}]},
                             {"flags": [], "bits": [{"signal": "DB0", "stuck": None}, {"signal": "DB3", "stuck": 1}],
                              "partial": True, "missing": [{"signal": "DB7", "weight": 128}]},
                             {"error": "no reference edge", "ref": "/RD", "flags": [], "bits": []},
                             {"flags": [], "bits": []}]}
        logic.annotate(summ, defs)
        c = summ["checks"]
        self.assertEqual([x["kind"] for x in c], ["check_fail", "check_none", "check_not_clipped", "check_slow", None])
        self.assertEqual(c[0]["next"][0]["do"], "suspect the ADC")          # the preset's own words first
        self.assertEqual(c[1]["next"][0]["do"], "no /RD")
        self.assertIn("/RD", c[1]["next"][1]["do"])
        self.assertIn("/X", c[2]["next"][0]["do"])
        self.assertEqual(c[4]["next"], [])                                  # a PASS: nothing to do
        self.assertEqual([x["kind"] for x in summ["issues"]], ["expect_high", "expect_low"])
        self.assertIn("/CS", summ["issues"][0]["next"][0]["do"])
        r = summ["readings"]
        self.assertIn("/RD", r[0]["next"][0]["do"])                         # ALL ZERO: the chip's /RD and /CS first
        self.assertIn("DB3", r[1]["next"][0]["do"])                         # the stuck bit, then the missing one
        self.assertIn("DB7", r[1]["next"][-1]["do"])
        self.assertTrue(r[2]["next"])
        self.assertEqual(r[3]["next"], [])
        self.assertEqual(sorted(summ["next"]), ["quiet", "short", "truncated"])

    def test_a_preset_can_put_its_own_words_first(self):
        pr = {"next": {"expect_high": [{"do": "Check J4's ribbon.", "why": "This board's lines come through it."}]}}
        steps = logic.next_steps("expect_high", pr, signal="/CS")
        self.assertEqual(steps[0], {"do": "Check J4's ribbon.", "why": "This board's lines come through it."})
        self.assertIn("/CS", steps[1]["do"])

    def test_compare_findings_say_what_next(self):
        this = {"meta": {"preset": "p"}, "channels": {}, "lines": {}, "checks": [], "readings": []}
        ref = {"meta": {"preset": "q"}, "channels": {}, "lines": {}, "checks": [], "readings": []}
        out = logic.compare(this, ref)
        self.assertTrue(out["findings"])
        for f in out["findings"]:
            self.assertIn(f["kind"], logic.NEXT_STEPS)
            self.assertTrue(f["next"])


class Sources(unittest.TestCase):
    """v4a B3: every limit says where it came from: a datasheet, a measurement, or a GATBOX default said to be one."""

    def test_every_preset_limit_has_a_source(self):
        presets = logicio.load_presets(os.path.join(REPO, "data/gatbox-logic-presets.json"))
        problems = []
        for pid, p in presets.items():
            for c in p.get("checks") or []:
                why = logic.source_problem(c.get("source"))
                if why:
                    problems.append("%s check %r: %s" % (pid, c.get("name"), why))
            if p.get("expect"):
                why = logic.source_problem(p.get("expect_source"))
                if why:
                    problems.append("%s expectations: %s" % (pid, why))
            for r in p.get("readings") or []:
                why = logic.source_problem(r.get("source"))
                if why:
                    problems.append("%s readings %r: %s" % (pid, r.get("name"), why))
        self.assertEqual(problems, [])

    def test_a_timed_check_cites_a_datasheet_or_a_measurement(self):
        presets = logicio.load_presets(os.path.join(REPO, "data/gatbox-logic-presets.json"))
        for pid, p in presets.items():
            for c in p.get("checks") or []:
                if c.get("max_us") is not None or c.get("warn_us") is not None:
                    self.assertIn(c["source"]["kind"], ("datasheet", "field"), "%s %s" % (pid, c.get("name")))

    def test_every_gatbox_threshold_has_a_source(self):
        for table in (logic.THRESHOLDS, logicio.THRESHOLDS):
            for k, t in table.items():
                self.assertIsNone(logic.source_problem(t.get("source")), k)
                self.assertIn("value", t, k)

    def test_plain_words(self):
        self.assertEqual(logic.source_text({"kind": "datasheet", "doc": "TI SNAS523D", "rev": "March 2013", "page": 4,
                                            "item": "tC"}), "from TI SNAS523D (March 2013), page 4: tC")
        self.assertIn("page not recorded yet", logic.source_text({"kind": "datasheet", "doc": "d", "rev": "r", "page": None,
                                                                  "item": "i"}))
        self.assertEqual(logic.source_text({"kind": "field", "date": "2026-12-09", "capture": "20261209_1", "machine": "widget-wars"}),
                         "measured on widget-wars, 2026-12-09, capture 20261209_1")
        self.assertEqual(logic.source_text({"kind": "gatbox", "why": "two at least"}), "a GATBOX default: two at least")
        self.assertIsNone(logic.source_text(None))
        self.assertEqual(logic.source_problem({"kind": "field", "date": "2026-12-09"}),
                         "a field source needs a date and a capture or a record")

    def test_results_carry_their_source(self):
        pr = {"checks": [{"name": "c", "source": {"kind": "gatbox", "why": "w"}}],
              "expect_source": {"kind": "gatbox", "why": "e"},
              "readings": [{"name": "r", "source": {"kind": "gatbox", "why": "x"}}]}
        summ = {"meta": {}, "checks": [{"name": "c", "a_count": 1, "pass": 1}], "readings": [{"name": "r", "flags": [], "bits": []}]}
        logic.annotate(summ, [{"name": "c"}], pr)                # an older sidecar's check: the preset's source
        self.assertEqual(summ["checks"][0]["source_text"], "a GATBOX default: w")
        self.assertEqual(summ["expect_source_text"], "a GATBOX default: e")
        self.assertEqual(summ["readings"][0]["source_text"], "a GATBOX default: x")
        self.assertIn("25 %", logic.compare({}, {})["limit_text"])


# v4b: a 1 MHz VCD at 1 µs per tick. D0 pulses: HIGH 0-10 (the start: no pulse), LOW 10-11 (1 sample), HIGH 11-16 (5),
# LOW 16-26 (10), HIGH 26-29 (3), then LOW to the end (no pulse). D1 never moves.
GLITCH_VCD = """$date x $end
$comment
  Acquisition with 2/8 channels at 1 MHz
$end
$timescale 1 us $end
$scope module libsigrok $end
$var wire 1 ! D0 $end
$var wire 1 " D1 $end
$upscope $end
$enddefinitions $end
#0 1! 0"
#10 0!
#11 1!
#16 0!
#26 1!
#29 0!
#40
""".splitlines(keepends=True)


class Hunt(unittest.TestCase):
    """LOGIC v4b, P1: what stops a HUNT."""

    def summ(self, **kw):
        s = {"checks": [], "issues": [], "readings": [], "quiet": False}
        s.update(kw)
        return s

    def test_a_good_capture_goes_on(self):
        s = self.summ(checks=[{"name": "c", "kind": None}], readings=[{"name": "r", "flags": []}])
        self.assertIsNone(logic.hunt_verdict(s))

    def test_a_fail_or_nothing_to_check_stops_it(self):
        self.assertEqual(logic.hunt_verdict(self.summ(checks=[{"name": "conv", "kind": "check_fail", "fail": 3}])),
                         ("check_fail", "conv: 3 FAIL"))
        self.assertEqual(logic.hunt_verdict(self.summ(checks=[{"name": "conv", "kind": "check_none"}]))[0], "check_none")

    def test_setup_problems_never_stop_it(self):
        s = self.summ(checks=[{"name": "c", "kind": "check_not_clipped"}, {"name": "d", "kind": "check_error"}],
                      readings=[{"name": "r", "error": "no data line is clipped", "flags": ["ALL ZERO"]}])
        self.assertIsNone(logic.hunt_verdict(s))

    def test_lines_and_flags(self):
        self.assertEqual(logic.hunt_verdict(self.summ(quiet=True)), ("quiet", "no line moved"))
        self.assertEqual(logic.hunt_verdict(self.summ(issues=[{"kind": "expect_high", "text": "/INTR should move"}])),
                         ("expect_high", "/INTR should move"))
        self.assertEqual(logic.hunt_verdict(self.summ(readings=[{"name": "Result", "flags": ["ALL ZERO"]}])),
                         ("flags", "Result: ALL ZERO"))

    def test_only_what_was_chosen_stops_it(self):
        s = self.summ(checks=[{"name": "c", "kind": "check_fail", "fail": 1}], quiet=True)
        self.assertEqual(logic.hunt_verdict(s, ["expect"])[0], "quiet")
        self.assertIsNone(logic.hunt_verdict(s, ["flags"]))

    def test_compare_needs_a_difference_not_a_warn(self):
        warn = {"verdict": "DIFFERS", "bad": 0, "warn": 2, "findings": []}
        bad = {"verdict": "DIFFERS", "bad": 1, "findings": [{"level": "bad", "text": "/WR stuck"}]}
        self.assertIsNone(logic.hunt_verdict(self.summ(), ["compare"], warn))
        self.assertEqual(logic.hunt_verdict(self.summ(), ["compare"], bad),
                         ("compare", "DIFFERS from the known-good capture: /WR stuck"))

    def test_the_request_is_checked(self):
        self.assertEqual(logicio.check_hunt(None), (["check", "expect", "flags"], 1800, 500))
        self.assertEqual(logicio.check_hunt(["compare", "check"], 5, 20), (["check", "compare"], 300, 20))
        for bad in (([], None, None), (["nope"], None, None), (None, 31, None), (None, None, 0), (None, True, None)):
            with self.assertRaises(ValueError):
                logicio.check_hunt(*bad)


class Glitches(unittest.TestCase):
    """LOGIC v4b, P3: pulses shorter than a width, from the whole file."""

    def test_under_the_width(self):
        r = logic.glitches(GLITCH_VCD, "D0", 6e-6)
        self.assertEqual([(p["at"], p["width"], p["level"]) for p in r["listed"]], [(10, 1, 0), (11, 5, 1), (26, 3, 1)])
        self.assertEqual((r["found"], r["one_sample"], r["samplerate"]), (3, 1, 1_000_000))

    def test_a_pulse_at_the_width_is_not_shorter(self):
        self.assertEqual([p["width"] for p in logic.glitches(GLITCH_VCD, "D0", 5e-6)["listed"]], [1, 3])
        self.assertEqual([p["width"] for p in logic.glitches(GLITCH_VCD, "D0", 11e-6)["listed"]], [1, 5, 10, 3])

    def test_the_ends_are_not_pulses(self):
        r = logic.glitches(GLITCH_VCD, "D0", 1.0)              # wider than the file: still not the first or last stretch
        self.assertEqual([p["at"] for p in r["listed"]], [10, 11, 16, 26])

    def test_a_still_line_and_a_missing_one(self):
        self.assertEqual(logic.glitches(GLITCH_VCD, "D1", 1.0)["found"], 0)
        with self.assertRaises(ValueError):
            logic.glitches(GLITCH_VCD, "D5", 1.0)

    def test_the_list_is_capped_and_the_count_goes_on(self):
        r = logic.glitches(GLITCH_VCD, "D0", 11e-6, limit=2)
        self.assertEqual((len(r["listed"]), r["found"], r["capped"]), (2, 4, True))

    def test_more_edges_than_the_view_holds(self):
        n = 2_000_001                                          # past gatbox-web's 500,000-edge view limit, as P3 asks
        body = "".join("#%d %d!\n" % (t, t % 2) for t in range(1, n)) + "#%d\n" % (n + 5)
        vcd = "".join(GLITCH_VCD[:10]) + "#0 0! 0\"\n" + body
        r = logic.glitches(vcd.splitlines(keepends=True), "D0", 2e-6, limit=10)
        self.assertEqual((r["found"], len(r["listed"])), (n - 2, 10))


class Align(unittest.TestCase):
    """LOGIC v4b, P4: how the known-good capture lines up under this one."""

    def side(self, sr, edges, names, trig=None, checks=None):
        cap = build(sr, int(sr), {"D0": (0, edges), "D1": (0, [])})
        return {"cap": cap, "names": names, "trigger_at": trig, "checks": checks or []}

    def test_by_trigger(self):
        a = self.side(1e6, [100], {"D0": "/WR"}, trig=100)
        b = self.side(1e6, [300], {"D0": "/WR"}, trig=300)
        r = logic.align(a, b)
        self.assertEqual((r["how"], round(r["offset_s"], 9), r["map"]), ("trigger", 0.0002, {"D0": "D0"}))

    def test_by_the_first_checks_first_edge_and_by_name_across_channels(self):
        chk = [{"a": "/WR", "a_edge": "fall"}]
        a = self.side(1e6, [100, 200], {"D0": "/WR"}, checks=chk)            # falls at 200
        b = build(2e6, 2_000_000, {"D0": (0, []), "D3": (0, [1000, 1600])})  # /WR on D3 here, falls at 1600 = 800 µs
        r = logic.align(a, {"cap": b, "names": {"D3": "/wr"}, "trigger_at": None, "checks": []})
        self.assertEqual((r["how"], r["map"], round(r["offset_s"], 9), r["on"]), ("edge", {"D0": "D3"}, 0.0006, "/WR"))

    def test_otherwise_both_start_at_zero(self):
        a = self.side(1e6, [100], {"D0": "/WR", "D1": "/CS"})
        b = self.side(1e6, [300], {"D0": "/RD"})
        r = logic.align(a, b)
        self.assertEqual((r["how"], r["offset_s"], r["map"]), ("start", 0.0, {}))

if __name__ == "__main__":
    unittest.main()

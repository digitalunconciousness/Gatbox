"""backend/gatboxlib/logic.py, the LOGIC tab's analysis. No analyzer, no sigrok for most of it.

    python3 -m unittest tests/test_logic.py        (bash tests/test-logic.sh runs it too)

The Fixtures class reads tests/fixtures/logic/ through sigrok-cli, as gatbox-web will. It is
skipped where sigrok-cli isn't installed, except under CI, where a missing sigrok-cli fails.
The fixtures: two real captures from the 12-06 bring-up (the Pi's GPIO17, no site data) and
the laptop tool's synthetic examples, with an invented machine.
"""

import os
import shutil
import subprocess
import sys
import unittest
from array import array

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
from gatboxlib import logic  # noqa: E402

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


def load(cid, **kw):
    """A fixture as gatbox-web reads it: sigrok-cli -i <file> -O vcd, the sidecar's samplerate."""
    import json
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


if __name__ == "__main__":
    unittest.main()

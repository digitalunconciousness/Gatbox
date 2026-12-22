<!-- Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE. -->
# LOGIC: the logic analyzer module

**What it does.** LOGIC captures up to 8 digital lines off a board in a powered machine, files each capture under its
machine, and tells you what it found: whether a chip's handshake works (CHECKS), what values crossed a bus (READINGS),
what a protocol decoder reads (DECODE), and how a capture differs from the machine's known-good one (COMPARE). Every
capture opens in PulseView. To build it, see `docs/build/logic-analyzer.md` (Level 1).

## Where each layer lives

| Layer | What you get | Where |
|---|---|---|
| Guided | A preset per machine and chip: its clip map, rate, length and checks. SCAN, CLIP CHECK, CAPTURE. Every finding says what to check next, and every limit says where it came from. | The 7" (LOGIC tab), a phone |
| Standard | Rate, length, a trigger on one edge, the A/B cursors and MEASURE, READINGS with sparklines, KNOWN GOOD and COMPARE, the RECORD. | The 7", a phone, `tools/gatbox-logic-desk` on a laptop |
| Full | The `.sr` file, VCD and CSV export, any sigrok decoder by its spec (`i2c:scl=D1:sda=D0`), the JSON API (`/api/logic/*`), and the command line (`gatbox-logic capture`, `report`, `export`, `import`). | The API, a terminal on the Pi or the laptop |

## Against PulseView and Saleae Logic

`PHILOSOPHY.md` §2 names PulseView and Saleae Logic as the reference tools, and sets the minimum: sigrok sessions and VCD
export, protocol decoders, cursors and measurements, triggers. Each row below comes from the tool's own documentation,
read on 2026-12-22, nothing from memory:

- PulseView: its user manual 0.4.2 (dated 2020-02-29, https://sigrok.org/doc/pulseview/0.4.2/manual.html) and
  https://sigrok.org/wiki/PulseView. The wiki gives no newer release.
- Saleae Logic 2: Saleae's support pages under https://www.saleae.com/support. Its downloads page shows no version number.

| | GATBOX LOGIC | PulseView | Saleae Logic 2 |
|---|---|---|---|
| Opens | Its own `.sr` captures; `gatbox-logic import` files a laptop's `.sr` | `.sr`, VCD (with options to compress idle time and downsample), CSV | Only captures saved by Logic: "It is not possible to import data into the Logic software" |
| Saves and exports | `.sr`, VCD, CSV (one row per change, named lines, UTC time in the header) | `.sr`; "Export works just the same as the import" (the formats aren't listed on the pages read); decoder annotations and binary decoder output | Raw data as CSV (transitions only) or Saleae's binary format; analyzer results as TXT or CSV; no VCD export found |
| Protocol decoders | Any sigrok decoder, through sigrok-cli; the decode lines jump to the waveform | sigrok's Python decoders, stacked in the view (the count isn't given; the wiki lists them) | About 24 built in, 50 or more from the community, and an extension API and SDK to write more |
| Cursors and measurements | A/B cursors; MEASURE (edges, frequency, period, HIGH and LOW widths per line); checks timed between two lines' edges | Two cursors (time, its inverse, sample count) and markers; Counter, Guess bitrate, Jitter and Timing decoders | Timing markers (single and pair); measurement extensions, with Clock Stats and Voltage RMS built in |
| Triggers | One edge (RISE or FALL) on one line, with 0 to 50 % kept before it. More lines wait for a test on the Pi (Task 0 D) that shows they work together. HUNT captures again and again until a capture is wrong | Low, high, rising, falling or any edge, per channel; the manual says more complex triggers are "awaiting extension" | Rising edge, falling edge, high pulse or low pulse on one line, with other lines required HIGH or LOW; a trigger on a decoded protocol frame |
| Short pulses | SHORT PULSES (MEASURE) after the capture: every pulse on a line shorter than a width, from the whole file, each one a tap away | Not described | A software glitch filter, set before the capture, that drops pulses narrower than a width |
| Hardware | FX2 analyzers that sigrok's fx2lafw drives (8 lines, 24 MHz) | Every device libsigrok supports | Saleae's own devices only |
| Licence | AGPL-3.0 or later with a credit term | GPL-3.0 or later | Not stated on the pages read |

### What only GATBOX does

- **Presets per machine and chip**, with the clip map, the pins, what each line should do, and the checks.
- **Checks by signal name**, with a pass, warn or fail per event and the limit's source.
- **READINGS**: values read off a bus at a reference edge, per slot, with flags for a stuck bit or a dead converter.
- **KNOWN GOOD and COMPARE**: a capture measured against the machine's own known-good capture, by signal name.
- **The archive and the RECORD**: every capture filed under its machine, sent to the archive, and printable as a record.
- **"Check this next"** on every finding, and a source on every limit.
- **HUNT**: the same capture again and again until one fails a check, breaks an expectation, raises a flag or differs from
  the known-good capture; then the one that stopped it and the one before it are filed, with the blind time between
  captures measured and shown.
- **OVERLAY**: the known-good capture drawn faint under this one, its lines matched by signal name and lined up on the
  trigger or the first check's edge.

### The gaps, and the tool to use

- **Analog levels, ringing, slow edges, and anything narrower than one sample** (42 ns at 24 MHz): a scope. GATBOX's
  scope module is planned, not owned.
- **A decoder you want to stack, step through, or export annotations from**: PulseView on the laptop. It opens the
  capture's `.sr` file as it is.
- **A trigger on a decoded protocol frame, or on a pulse's width**: Saleae Logic 2 on Saleae hardware. LOGIC can't, and
  libsigrok's software trigger doesn't offer either.
- **Long captures**: on the Pi, 24 MHz for 2 s and up to 16 MHz for 10 s. A laptop with PulseView streams longer.

## Known limits

Read these before you rely on a capture (`PHILOSOPHY.md` §6):

- 8 lines, digital only. Inputs are TTL or 3.3 V, **5.25 V at most**.
- On the Pi: 24 MHz for 2 s, up to 16 MHz for 10 s (`logicio.MAX_MS`, measured in LOGIC v2's Task 0). A capture that
  comes back short is filed with a SHORT tag.
- The trigger is libsigrok's: it watches the samples as they arrive. The `.sr` file doesn't say where it fired, so GATBOX
  works the trigger point out from the file, and says so.
- Nothing shorter than one sample can be seen: 42 ns at 24 MHz, 1 µs at 1 MHz.
- This analyzer reads a loose hook HIGH. CLIP CHECK before a capture shows which lines move.
- HUNT isn't continuous. Between two captures the analyzer doesn't look (the blind time, measured and shown), so a
  fault shorter than that gap can slip through. It ends by itself after 30 minutes or 500 captures.
- SHORT PULSES lists a pulse between two edges only: the stretch before the first edge and after the last one have no
  known width. A pulse one sample wide may be noise.

## Credit

LOGIC is built on sigrok. GATBOX runs `sigrok-cli` as a separate program and reads what it writes; it doesn't link
sigrok's libraries.

| Part | Licence | Where the licence was read |
|---|---|---|
| sigrok-cli 0.7.2 | GPL-3.0 or later | Debian's copyright file for the package |
| libsigrok 0.5.2 | GPL-3.0 or later | Debian's copyright file for the package |
| libsigrokdecode 0.5.3 (the decoders) | GPL-3.0 or later | Debian's copyright file for the package |
| fx2lafw (the analyzer's firmware) | GPL-2.0 or later | https://sigrok.org/wiki/Fx2lafw |
| PulseView | GPL-3.0 or later | https://sigrok.org/wiki/PulseView |

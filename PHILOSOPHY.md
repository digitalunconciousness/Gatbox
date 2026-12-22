# GATBOX design philosophy

> Simple enough for beginners, powerful enough for a power user.

The owner set this on 2026-12-10. Every feature, module, document and design decision follows it. The checklist at the end is the definition of done: work that misses it is not done, even when it works on the bench.

## Why GATBOX exists

Arcade repair knowledge is disappearing. The techs who fixed these boards when they were new are retiring, parts get harder to find every year, and most of what those techs knew was never written down. GATBOX is meant to keep that knowledge in use: a diagnostic box that a tech can build, understand and fix boards with.

The project succeeds when other techs follow these docs, build a module and fix a board with it, whether or not a unit is ever sold. If twenty-five techs build the meter logger and a few build the whole box, it has done its job.

The reader might have watched one repair video last week, or might have been fixing Atari boards since they were new. Both should find the data they need here.

## 1. Three layers over the same data

Every system has a guided layer, a standard layer and a full layer, all reading the same data.

- **Guided.** It works on first plug-in with safe defaults. Labels are plain words, and the screen says what to do next. A beginner gets a correct reading without knowing the jargon.
- **Standard.** The everyday workflow for a working tech: presets, per-machine profiles, few taps.
- **Full.** Every raw value and every setting, export in open formats, and the CLI and JSON API for scripts.

The guided layer is a view onto the full one and holds nothing of its own. It never hides or rounds away what a tech needs to see, such as a glitch or a sagging rail. Features for power users never make the guided path harder.

## 2. Industry standard is the minimum

Each module names the tools a tech would otherwise reach for, matches their expected features and file formats, and then adds what only an arcade-specific box can do: the machine roster, the limits read from each manual, each machine's history. The table is the minimum each module is held to. Where a module is not there yet, its docs say so.

| Module | Reference tools | Minimum |
|---|---|---|
| Meter and rail logger | sigrok, the meter maker's logging software | timestamped CSV, min / max / average, a trend chart, alarm limits, the sample rate shown |
| EPROM | Xgpro, minipro | raw binary, Intel HEX and S-record files; blank check, verify, checksums, a match against MAME's hashes |
| Logic analyzer | PulseView, Saleae Logic | sigrok sessions and VCD export, protocol decoders, cursors and measurements, triggers |
| Disk imaging | dd, ddrescue, chdman | raw images, hashes, CHD verification, a map of unreadable blocks |
| Test patterns (planned) | 240p Test Suite, pattern generators | crosshatch, dots, convergence, color bars, gray steps, purity |
| Scope and generator (planned) | Scopy | the standard measurements, export |
| Bus driver (planned) | Fluke 9010A, Atari C.A.T. | the RAM, ROM and I/O tests a 9010A user expects |

- Use the open tools rather than rewriting them: sigrok's decoders, MAME's hashes, chdman. Follow their licenses and credit them.
- Anything GATBOX records opens in the reference tool.
- Nothing proprietary goes in: no closed code or firmware, no ROM images, no manuals. Dumps are checked against published hashes and never shared.
- When a module falls short of its reference tool, its docs name the tool to use for the rest.

## 3. Anyone can build it

- Every module works on its own and has its own build doc, so a tech can build one module without the rest.
- Every build doc opens with what the module does, its cost, its level, the time it takes, the tools it needs and what has to be built first.
- **Level 1** needs no soldering. **Level 2** means through-hole soldering, 3D printing or flashing an image. **Level 3** means surface-mount parts, building firmware, or work near mains or CRT high voltage.
- Parts lists give exact part numbers, an alternate where one exists, and the date each price was checked. Parts are off the shelf, and a single-source part has a fallback.
- Printed parts fit a 220 mm bed, print in PETG or PLA, and come with their slicer settings.
- Every step ends with a check: what to measure before power goes on, and the reading to expect.
- Docs show the part as it was built, with photos. Anything planned is labeled planned.

## 4. Safety at the step where it matters

- The hard rules in `CLAUDE.md` hold everywhere. The board under test is external, and nothing here switches its power on by itself. Nothing is wired from the cabinet to the Pi, with one exception: the logic analyzer's hooks on the board under test, in a powered machine (the owner, 2026-12-22). Treat the analyzer's GND hook as the Pi's ground, and clip it on the board's logic ground before any signal hook. Pi GPIO is 3.3 V only. The stick injector drives JAMMA control lines through a ULN2803, never straight from a GPIO.
- A warning sits at the step where the danger is, in plain words, with the reason. A disclaimer page does not count.
- Defaults are safe. Anything that writes to a chip or a drive, or puts power on something, is armed at the box, checked first and verified after.
- CRT, mains and high-voltage work is Level 3, and the guided path routes around it.

## 5. Explain the result

- Every result says what it means: the value, what normal looks like with its source (the manual and page), and what to check next.
- A term is explained where it first appears.
- What we learn on a board goes back in. Each fault and its fix becomes a record that someone else can search.
- Write for the tech twenty years from now who has the board in front of them and nothing else.

## 6. Honest data

- Every reading carries its unit, range, sample rate, accuracy, calibration state and time.
- Machine specs come from a cited manual or from the field, and a person confirms them before anything uses them. Nothing is invented.
- Raw data sits beside processed data. Anything estimated, interpolated or inferred is marked.
- Known limits are written where people see them before they rely on the tool.

## 7. Verified on real hardware

AI tools help write this project's code and docs. Nothing ships on their word alone.

- A feature is done when it has run on real hardware or a real board, and the record of that run is kept.
- A release has no placeholder features, dead buttons or "coming soon" screens.
- Docs describe what was built. Plans live in `docs/plans/` and say they are plans.
- Modules share one vocabulary and one look.
- Software logic has tests.

## 8. Open and long-lived

- Every core function works offline, with no account.
- Data lives in open formats and plain files, with documented schemas.
- Docs and design files are public, versioned and mirrored somewhere durable.
- The licence is the GNU AGPL, version 3 or any later version, with one added term: every copy keeps the credit "GATBOX by Greybard Diagnostic and Design" and its link where its users can see it (`LICENSE`, `NOTICE`). The owner chose it in December 2026, and cabcrawl and the Tech Tracker use the same one. Anyone may use, change, share and host the code, as long as they keep the credit and give the source of their version, under the same licence, to everyone they share it with or serve it to over a network.

## Definition of done

- [ ] Guided layer: works from first plug-in with safe defaults, plain labels and a next step
- [ ] Full layer: raw values visible, open-format export, CLI or API access
- [ ] Reference tools named, and any gaps listed in the docs
- [ ] `CLAUDE.md`'s hard rules checked, and warnings placed at their steps
- [ ] Run on real hardware, with the record saved
- [ ] Hardware: a build doc with cost, level, time, tools, parts list, a check at each step and photos of the built part
- [ ] Results explain themselves, with sources
- [ ] Nothing labeled done that is not
- [ ] Works offline

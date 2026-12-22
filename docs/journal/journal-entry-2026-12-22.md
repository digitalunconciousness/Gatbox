## 2026-12-22: the SegaSonic chips, the licence, the owner's checks and LOGIC v4
- The licence is in: GATBOX, cabcrawl and the Tech Tracker are AGPL-3.0, version 3 or any later version, with the credit term in
  NOTICE. The owner merged the four PRs (#129 and #130 here, cabcrawl #58, the Tech Tracker #42) and deployed both apps, so their
  footers carry the credit and the source link. CI passed on all three main branches after the merges.
- SegaSonic ROM board (gdd-site's IC17 part 2 is the repair's own record): IC9 (onto an AM27C020) and IC17 (onto an AM27C1024)
  burned on 2026-12-17, each verified, read back twice and read again after reseating. First power-on 2026-12-21: sound and no
  picture, the same with the original ROMs, so the cab's sync wiring, which was fixed; then the game ran, and a new game after
  the bad ending played normally, the path that froze before. Acceptance is still to do (a full clear is planned for 2026-12-23).
  IC8 stays original; its profile stays. She read the AMD datasheets (Am27C1024 publication 06780 Rev I, Am27C020 publication
  11507 Rev J): minipro's 13 V VPP is in range; its 6.5 V programming VCC against the datasheet's 6.25 V is unsettled. Step 6,
  the procedure card and pinout, is skipped (her word).
- Installed and checked on the 7" (her word): PRIVACY with a test recording, LOGIC v3 on the Pi and the archive with Task 0 A
  to F, WRITES, and the sweep's DISK line and SYSTEM tile. Task 0 A to C also closed LOGIC's first capture and import and LOGIC
  v2's sticker check. No figures came with them, so where TRIGGER's T fell in run 1 is not recorded.
- Older steps of hers, done: phase C (a real dump went to SENT) and phase D's reader tokens and timers in both apps.
- The design note's answers: gdd-site keeps its own terms, player photos stay off, player reports wait for staff, and the
  player-label switch is per location with an off switch per machine.
- The analyzer cost $19.99. CF cards go through the CF-to-IDE adapter on the dock for now.
- She approved LOGIC v4's order: the beginner side first (export, the gaps list, a source for each preset limit, "check this
  next" hints, the Level 1 build doc), then HUNT, triggers on more than one line, glitch search and the overlay. Then the
  design note (`docs/plans/2026-12-22-logic-v4.md`, #132), and she approved it too.
- She uses the analyzer on a board in a powered machine. That is now the one exception to "nothing is wired from the cabinet
  to the Pi", in CLAUDE.md and PHILOSOPHY.md: treat its GND hook as the Pi's ground, and clip it on the board's logic ground
  before any signal hook.
- PHILOSOPHY.md §8 said no licence had been chosen; it now names the AGPL with the credit term.
- LOGIC v4a built the same night. A capture exports as VCD (GTKWave, PulseView) or CSV, with the signal names in it and the
  capture's UTC time in the header; sigrok's `-C` drops the lines it doesn't name, so GATBOX renames them in the VCD as it
  streams past. Every finding the tab shows now says what to check next and why, from one table in `logic.py`. Every limit
  says where it came from: TI's datasheet, the T2 record, or a GATBOX default said to be one. `docs/modules/logic.md`
  compares LOGIC with PulseView and Saleae Logic from their own docs, read that night, and `docs/build/logic-analyzer.md` is
  the Level 1 build doc. Its warnings wait for her check; its time and photos wait for Task 0 B.
- LOGIC v4b built after it, stacked on v4a. HUNT captures again and again, each into the job's own /tmp, and judges each
  one the way the tab does, until one fails a check, breaks an expectation, raises a flag or differs from the known-good
  capture. Then it files that capture and the one before it, and throws the rest away. STOP, 30 minutes or 500 captures
  end it too, and then the last capture is filed alone. The blind time between captures is measured and shown, because a
  fault inside that gap is missed. `gatbox-logic hunt` runs the same thing from a terminal. SHORT PULSES (MEASURE) reads the
  whole file for pulses shorter than a width, and the OVERLAY draws the known-good capture faint under this one. The
  job's unit goes from a 5-minute to a 40-minute limit, the one system change, for her OK. Triggers on more than one line
  wait for Task 0 D on the Pi.
- Next: her check of the build doc's warnings, her OK on the unit's time limit, LOGIC v4's Task 0 A to F, SegaSonic
  acceptance, and Stern step 1 when she gets to it.

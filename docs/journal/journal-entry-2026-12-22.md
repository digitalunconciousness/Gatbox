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
- Next: LOGIC v4a (export, the module doc, sources, next steps, the build doc); SegaSonic acceptance; Stern step 1 when she
  gets to it.

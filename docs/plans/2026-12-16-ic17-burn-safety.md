# IC17 burn safety (2026-12-16)

## The ask

The owner, 2026-12-16, for the physical phase of a SegaSonic IC17 repair: audit the codebase against her requirements (the T48
workflow, power, logging, safety, the dashboard), say what exists, what is partial and what is missing, and propose a plan before
any edit. No packages installed and no firmware or hardware configuration changed without asking.

Her answers to the audit:

- Pin the T48's firmware to **00.1.32** (the version it reports since the update of 2026-09-28, BRINGUP M7 notes).
- **Refuse a burn on a hash mismatch.**
- **Keep power manual.** Build steps 1 to 5.

Step 6 (the IC17 procedure card and its pinout on the screen) waits until she names the AM27C1024 datasheet to take the pins from
(hard rule 12). **Skipped (the owner, 2026-12-22),** after she named the datasheet (AMD Am27C1024, publication 06780 Rev I) and
IC17 was burned and fitted without it.

## What was built

1. **SHA-256 everywhere.** A dump's sidecar and output carry the SHA-256 beside the SHA-1 and CRC32. A burn logs the image's
   SHA-256, the SHA-256 of each of the two read-backs, and the SHA-256 of the chip's own read before the write.
2. **minipro, pinned.** gatbox-dump passes minipro only the options it needs (`-q -p -r -w -b -z -d -L -l -y --version`) and
   refuses anything else, so no code path can update the T48's firmware or erase a chip. Every chip operation reads minipro's
   `Found T48 <version>` line: a version other than 00.1.32, or no line at all, stops the job before it reads or writes. The pin is
   `T48_FIRMWARE` in `tools/gatbox-dump`.
3. **The burn allowlist.** A burn (and its BLANK CHECK) needs a complete **burn profile** for its part in
   `data/gatbox-burn-profiles.json`: the part (minipro's name), its package, the adapter, the byte order, and the image it must get
   (a SHA-256, a SHA-1, or MAME's set and ROM name, looked up in MAME's own list when the burn runs). The rules are
   `backend/gatboxlib/burnprofiles.py`, shared by the job and gatbox-web, so the screen and the job can't disagree. Any mismatch
   with the expected image refuses the burn. After minipro's blank check, the job reads the chip once more: its SHA-256 must be
   the all-0xFF one, the one image a write may start from.
4. **The IC17 profile.** `segasonic-ic17`: `AM27C1024@DIP40` (the name `minipro -L` gave on the Pi, BRINGUP M7), package DIP40,
   expecting MAME's `sonic` set, `epr-15787c.ic17`. Its **adapter and byte order were blank** on purpose (rule 12; the adapter was filled on 2026-12-18, below): until they are
   filled in, every burn of that part is refused, and the DUMP tab says which two fields it needs.
5. **A run folder per job.** Every dump, BLANK CHECK and burn gets `/srv/gatbox/roms/_runs/<UTC start>_<op>/run.json`, written once,
   read-only, kept when the job stops: the outcome, the hashes, the firmware, and the bench's words (operator, board revision,
   where it is in the video, notes). What happens after the job goes in `events.jsonl` beside it, one line per event, appended:
   POWER-ON or WARM RESET with WORKS or FAILS, and notes. The archive's new `.bin` and `.json` files are created read-only (0444):
   nothing opens them for writing (the folder still lets its owner remove one, as before).

A 16-bit dump also says which byte order MAME knows it in (`byte_order_seen`: as read, or swapped), and that is the evidence the
profile's `byte_order` is filled from.

### Where it shows

- **DUMP tab (7")**: a RUN row (OPERATOR, BOARD REV, VIDEO, NOTES; the first two kept for the next job), a PROFILE line under
  BURN's part (the profile, what it expects, and what it lacks; BLANK CHECK stays off without a complete one), SHA-256 in the
  results, MATCH, BYTES SWAPPED for a 16-bit dump, and under a result the run with POWER-ON WORKS / FAILS, WARM RESET WORKS /
  FAILS and NOTE. A phone sees the run and its events, not the buttons. The operator's name is a private value under PRIVACY.
- **Records**: a dump's and a burn's record gain the SHA-256 rows, the byte order, the T48 firmware, the profile and its
  expected image, the chip before the write, and THE RUN with the events (ON THE BOARD lists the power-on and warm reset).
- **CLI**: `gatbox-dump --burn IMAGE -p PART [--profile ID]`, `--operator`, `--board-rev`, `--video-at`, `--notes` on a dump or a
  burn, and `gatbox-dump --note RUN --event power-on|warm-reset|note [--result works|fails] [--notes …] [--video-at …]`.
- **API**: `GET /api/burn/profiles`, `GET /api/dump/run/<id>`, `POST /api/dump/note` (the Pi's own screen only; it needs no T48),
  and an optional `run` object and `profile` on `POST /api/dump`, `/api/burn/blank` and `/api/burn`.

## What changes for every burn

The allowlist covers every part, not only IC17. A burn of any chip with no complete profile is refused from now on. Each chip
she burns needs its profile first. That is the allowlist she asked for, and it is said here so it isn't a surprise at the bench.

## Not built, and why

- **Power** (per-rail switching, a guarded BOARD POWER, a dim-bulb tester, an INA226 trip): hard rule 8, nothing here energizes
  a board. The INA226 and relays aren't owned, a current shunt on the board's supply would tie the Pi's ground to the board
  (the D02 optical link is the only connection), and the hub HAT's ports are ganged. Power stays manual; the run's POWER-ON and
  WARM RESET events record what the tech did by hand.
- **The ESD jack** is a part to fit to an enclosure, not software. There is no enclosure yet.
- **The e-ink strip** isn't owned. Step 6's pinout goes on the 7" once the datasheet is named.
- **The video time** is typed, not read from a camera.
- `backend/gatbox-dump.service` still says "Reads only: it never writes a chip", which has been wrong since burns run through
  it (2026-09-29). It is a unit file (rule 5), so it is left for her OK.

## The owner's steps on the Pi

1. Install: re-run the bootstrap from main. No system configuration changes: two files join the MANIFEST
   (`gatboxlib/burnprofiles.py`, `gatbox-burn-profiles.json`), no unit, udev rule or `/etc` file.
2. Read the T48's firmware: `minipro --version` (what gatbox-dump itself asks) prints `Found T48 00.1.32 (0x120)`. Another version stops
   every job; change `T48_FIRMWARE` and BRINGUP only if she updated it on purpose.
3. Read the part off minipro: `minipro -q t48 -L AM27C1024` lists `AM27C1024@DIP40`, and `minipro -q t48 -d AM27C1024@DIP40`
   gives its size and organization (Words).
4. READ the original IC17 on the DUMP tab (part `AM27C1024@DIP40`, label `EPR-15787C`). The result says MATCH (as read) or
   MATCH, BYTES SWAPPED; the dump's record says the byte order.
5. Fill the profile's `adapter` (`none` when the chip goes straight in the T48's socket) and `byte_order` (from step 4), then
   re-run the bootstrap. Or say the two answers and they go in by PR.
6. Burn: BURN → the image → `AM27C1024@DIP40` → the PROFILE line reads complete → BLANK CHECK → the hold. Then POWER-ON WORKS or
   FAILS, and WARM RESET, under the result.

## On the Pi, 2026-12-17 and 2026-12-18

**Steps 2 and 3 (the owner, 2026-12-17), read against minipro's source at the Pi's commit (0.7.4, `3808aec`):**
- `minipro --version`: `Found T48 00.1.32 (0x120)`, the pin. Supply 4.88 V (the self-test of 2026-09-28 read 5.03 V).
- minipro prints that `Found` line on stderr before every read, write, blank check and pin check (`main.c:3116` calls
  `minipro_print_system_info`, `minipro.c:534`), and gatbox-dump reads stderr: the pin sees it on every chip operation. The line
  after it, `Warning: T48 support is not yet complete!`, is printed for every T48 command (`minipro.c:538`); it was there for
  the burns of 2026-09-29.
- `-L AM27C1024`: `AM27C1024@DIP40` and `AM27C1024@PLCC44`. `-d AM27C1024@DIP40`: 65536 Words, `Package: DIP40`, protocol 0x09,
  buffers 1024 / 128 bytes, VPP 13 V, VDD 6.5 V while writing, VCC 5 V to verify, 100 µs pulses.
- Its `Available on: TL866A/CS` is how minipro prints, not what its database says: that line lists the newer programmers only when
  the programmer is a TL866II+, and prints `TL866A/CS` for any other (`main.c:531`). The protocol and buffer sizes shown are the
  TL866II+ / T48 database's entry (`infoic.xml:5831`), which has no "only on" flag and no adapter (minipro would print an
  `AdapterNNN.JPG` name in place of `DIP40`).
- The replacement AM27C1024-150DC is marked `12.75V PGM`; minipro programs that part at 13 V. Step 6 (the datasheet) checks the
  allowed range before a 40-pin burn.

**IC9 (the owner's photos, 2026-12-18).** The board's four program EPROMs are out of their sockets. MAME 0.276 (`segas32.cpp`,
`sonic`) places them: `epr-15787c.ic17` and `epr-15786c.ic8` (128 KB, 40-pin, ST-made on this board), `epr-15781c.ic18` and
`epr-15780c.ic9` (256 KB, 32-pin, the two bytes of one 16-bit word). The original EPR-15780C, a TI TMS27C020-15, has a pin broken
off, so IC9 gets a new chip: the owner's AMD AM27C020-120DC, verified blank (her "MT" label).
- minipro's T48 entry `AM27C020@DIP32` (`infoic.xml:5579`): 256 KB, byte-wide, no adapter, no "only on" flag.
- This T48 burned and verified an `AM27C020@DIP32` with EPR-15781C, IC9's twin, on 2026-09-29 (BRINGUP M7), straight in the socket.
- So the profile `segasonic-ic9` is complete: `AM27C020@DIP32`, DIP32, adapter `none`, `as-read` (a byte-wide chip has no words
  to swap), and the image MAME lists, `sonic` / `epr-15780c.ic9` (CRC `2db66fd2`, SHA-1 `54582c0d…`), checked when the burn runs.
- The image: the archive's own copy if a dump of this chip is there (its SHA-1 is MAME's), else a file the owner supplies, put in
  `/srv/gatbox/roms/_images/` as a `.bin`. The burn refuses any file whose hash isn't MAME's.
- `AM27C020@DIP32` now has a profile, so a burn of any other image onto that part (EPR-15781C for IC18, say) is refused until a
  second profile names it; then the screen asks which.

**IC17's adapter and the IC8 read (2026-12-18).** The owner's plan that evening: read IC8, burn IC17 and IC9. IC17's profile
gets adapter `none`: her `minipro -q t48 -d AM27C1024@DIP40` (2026-12-17) says `Package: DIP40` and names no adapter, and the
40-pin chip fills the T48's socket. Its byte order waits for IC8 (EPR-15786C): MAME 0.276 loads `epr-15787c.ic17` and
`epr-15786c.ic8` with the same macro (`ROM_LOAD_x4`), and both chips are ST 40-pin parts (the owner's photo), so the order IC8 reads in is IC17's. IC8 reads
as `M27C1024@DIP40` (minipro 0.7.4: ST's chip ID `0x20008c00`; `AM27C1024@DIP40` expects AMD's `0x01008c00`, same voltages,
pin map and package). test-dump's IC17 check follows the profile's `byte_order` value, so setting it is the whole change. The
laptop agent's steps, with who does what: `docs/runbooks/2026-12-18-segasonic-chips.md`.

**IC17's profile completed (the owner, 2026-12-17/18).** IC8 read on the T48 in two separate jobs, identical, SHA-256
`a2933f98d4869b349ec813af9c07646c614bb5ab429bf81f80aa5c40476e09ea`: the board's conversion IC8, not MAME's stock one, so its
order is the board's chips' order, `as-read`. This board is a desuicided conversion: its original IC17 reads SHA-256
`7c6eb3acd5f821829877ae5ad229f9469c00e125a95179296d801f01dd2a190b` (CRC32 CA8A12CF), so MAME's stock `epr-15787c.ic17` is the
wrong image for it. The profile's `expect` is the repaired replacement's SHA-256 alone,
`2850d4f23d0ade3104a7a82e3b412752f7d542f190e52816b4d42a54818c1a2b` (131072 bytes, CRC32 82B00210): every key in `expect` must
match, so the MAME keys came out. With no MAME key, `byte_order` changes no check; it records how the image relates to the chip.
The image is on the Pi as `_images/IC17-fixup-a-v1-cc74.bin`, read-only, and never in git.

**IC8 (the owner, 2026-12-18).** The original EPR-15786C has bent pins, so IC8 gets a new chip. (She first said IC18; #127 added
an IC18 profile, and this change takes it out again.) Like IC17, this board's IC8 is the conversion's chip, so the profile
`segasonic-ic8` expects her own read of it alone: SHA-256 `a2933f98d4869b349ec813af9c07646c614bb5ab429bf81f80aa5c40476e09ea`
(2026-12-17, two jobs, identical), `AM27C1024@DIP40`, DIP40, adapter `none`, `as-read` (the T48's own read, written back the same
way). The part assumes her blank is another AMD AM27C1024; another part is refused until a profile names it. Two profiles now name
`AM27C1024@DIP40`, so a burn of it names one (`--profile`, or the 7"'s WHICH BURN PROFILE?). Since the original's pins are bent,
the runbook checks the read before it is burned: the sidecar's pin check, no data bit stuck, and no address line the image repeats
across.

## Tests

`tests/test-dump.py` 124 (2026-12-18: the shipped IC9, IC17 and IC8 profiles are complete; IC17 and IC8 expect only their SHA-256s;
a burn of AM27C1024@DIP40 must name IC8's or IC17's profile, and each refuses any other image). Before that, 121 (the IC9 profile). Before that, 118 (the IC17 rules: firmware pin, option allowlist, every profile refusal, the expected image by SHA-256 and
by MAME in both byte orders, the preimage, runs and events, the shipped profile staying refused; and the web routes),
`tests/test-writelog.py` 51 (the new record rows), `tests/test-dash.py` (the PROFILE line, the RUN row and its privacy, the run
panel and a WARM RESET FAILS taken through the job). The T48-only parts of test-dash and test-dump skip off the Pi; their burns now
carry profiles.

## Definition of done (PHILOSOPHY.md)

- [x] Guided layer: the PROFILE line says what's missing and what to do; the run's buttons are one tap.
- [x] Full layer: SHA-256 and the run files in plain JSON, the CLI and the API above.
- [x] Reference tools named (minipro 0.7.4, MAME's `-listxml`), gaps listed above.
- [x] Hard rules: 5 (no system config), 6 (the burn's arm unchanged), 8 (no power control), 12 (blanks, not guesses), 13 (the
  operator's name lives in the archive on the Pi, not in git).
- [ ] **Run on real hardware, with the record saved: not met.** Nothing here has run on the T48 yet.
- Hardware build doc: doesn't apply (nothing built).
- [x] Results explain themselves, with sources: the profile names where its part and image come from.
- [x] Nothing labeled done that is not.
- [x] Works offline (MAME's list is on the Pi).

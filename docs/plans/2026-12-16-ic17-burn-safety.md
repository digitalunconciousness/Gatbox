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
(hard rule 12).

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
   expecting MAME's `sonic` set, `epr-15787c.ic17`. Its **adapter and byte order are blank** on purpose (rule 12): until they are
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

## Tests

`tests/test-dump.py` 118 (the IC17 rules: firmware pin, option allowlist, every profile refusal, the expected image by SHA-256 and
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

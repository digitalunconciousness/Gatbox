# GATBOX (GDD-GAT/01) bring-up log

Pi 5 Model B Rev 1.1, 4 GB · Raspberry Pi OS Trixie 64-bit Desktop · hostname `gatbox` · user `<user>`

"Bring-up 1/2" below are steps on this Pi, not the project's phases. In the build journal, Phase 1 is the rail
flight recorder (done) and Phase 2 is the software on owned hardware (minipro, display, gpiozero, dashboard;
not started). These headings were called "Phase 1/2" until 2026-09-24.

## Phase 2 — progress (spec: `docs/phase2-handoff.md`)

> **2026-11-17: everything on main is installed on the Pi.** The owner ran the bootstrap at main c0dc0bc (it found 10 files to
> change, so all else was already in place). Every deck-side entry below still marked "built, not installed" is installed as of
> that run: the drive browser's F2 to F4d and COMPARE, EARLIER COPIES, RESTORE (one real RESTORE done on the 7"), FORMAT (not
> yet run on a drive), the MAME CHECK (`mame-tools` in; not yet run with a real CHD), NOT ARCADE and FILE UNDER, the ROM-list
> job (`gatbox-mame-roms.path`) and `gatbox-disk-send`. The archive's disk images are installed on its container the same night.
> The entries are left as written, as the record of when each was built.

Resume from the first unchecked box. ⏸ = waiting on the owner (hands on hardware).

- [x] **M0 orient** (2026-09-28): git repo + baseline `83ba066`; installed files == bootstrap payload (nothing to
      reconcile); CLAUDE.md merged with the project CLAUDE.md + the handoff's hard rules.
- [x] **M1 RTC** (2026-09-28): read-only checks, bootstrap guard, gatbox-rtc-sync timer, logger `clock=rtc`, status
      line, web badge, tests (36 pass), installed 09:16, ⏸ offline warehouse test **passed** (notes below)
- [x] **M2 2A foundation** (2026-09-28): repo layout, bootstrap installs from the checkout, logger SD sync,
      minipro 0.7.4 + mame 0.276 installed, GitHub (public, scrubbed), MAME smoke test, ⏸ T48 re-verify **passed**
- [x] **M3 2B face** (2026-09-28): either HDMI port (EDID + unmapped touch), autotouch off, boot-to-kiosk +
      gatbox-kiosk + EXIT KIOSK, never blanks in kiosk, power OK under load, ⏸ reboot tests **passed**
- [x] **M4 2C backend** (2026-09-28): [x] 4a replay harness [x] 4b data model + logger (mode/profile/window/alarm/machine
      header, one file per dial mode + settling, marks spool, /run/gatbox/mode) [x] 4c report (header window/limit, power cycles, suspect
      glitches, marks, --json) [x] 4d JSON API + SSE (gatbox-web → package + routes table; 80 API tests)
      4a–c + kiosk SHUT DOWN installed 2026-09-28 (reboot 17:44, `--check` clean). 4d installed 19:32 (owner OK'd
      the unit: `video` + a private /dev with only /dev/vcio_gencmd); vcgencmd works inside it
- [x] **M5 2D dashboard** (2026-09-28) at `/dash/`: code (web/dash: METER/SESSIONS/MACHINE/SYSTEM/DEVICES/DUMP, live
      chart with tap/zoom, alarm takeover, keypad), screenshot tests (tests/test-dash.sh, looked at), installed 20:22
      and 20:40 (reboot), ⏸ on the real panel **passed** (owner: "everything looks rad"; she picked a profile and
      started logging from the 7" at 20:49)
- [x] **M6 2E scanner** (2026-09-28): EY-H2 USB ID read (af99:8002); gatbox-scand + POST /api/scan + dashboard
      (toasts, DEVICES, LABEL LIST) + gatbox-labels (tests/test-scan.sh); installed 21:17 (owner OK'd the unit +
      python3-qrcode); ⏸ Katasymbol labels **passed**: slug `DDR` (same machine, already picked), GATBOX:NEW → new
      file still `machine=ddr`, GATBOX:MARK → `# mark=…,scan,` in the live file and on the report plot. GPIO MARK
      button deferred (no enclosure yet). The overnight exit test (scan a cabinet, MARK at a crash) is real-world use.
- [x] **M7 2F T48 dump**: [x] T48 firmware 01.1.32 (owner flashed it, self-test passed) [x] gatbox-dump CLI (real
      chip: MATCH sonic/epr-15781c.ic18) [x] dashboard DUMP flow + gatbox-dump.path/.service + archive + part list
      (tests/test-dump.sh, test-dash) [x] install (owner OK'd the user, dirs, units, group) [x] ⏸ dump a known
      EPROM from the dashboard **passed** 2026-09-29 01:50 (owner: "It works"; SegaSonic EPR-15781C, MATCH
      sonic/epr-15781c.ic18 in the archive's sidecar) [x] burn (owner's decision 2026-09-29: the
      dashboard too, armed by a 3 s hold on the Pi's own screen until a physical ARM button; hard rule 6 changed, over
      the spec's "No burn anywhere in gatbox-web"): `gatbox-dump --burn IMAGE -p PART` and DUMP → BURN. Image from the
      archive or `_images/` (realpath inside `/srv/gatbox/roms`), part size == image size (`minipro -q T48 -d`),
      pin check, BLANK CHECK (`minipro -b`: "memory section is blank."), the arm (CLI: part name typed; web: POST
      /api/burn from loopback only, after a passing blank check of that image + part < 5 min old, `armed.until` =
      +30 s, checked when the job starts), `-w` (minipro erases only electrically-erasable chips, then "Verification
      OK"), 2 read-backs == the image, `burns.jsonl` (plan docs/plans/2026-09-29-t48-burn.md; tests/test-dump.sh,
      test-dash; fake-minipro FAKE_CHIP) [x] install (same units and paths: no system config change) [x] ⏸ a real
      burn from the 7″ **passed** 2026-09-29 17:05 (owner: "Burn tests pass"): AM27C020@DIP32 ← SegaSonic EPR-15781C
      from the archive, BLANK CHECK → the 3 s hold → VERIFIED (minipro's verify + 2 read-backs), in burns.jsonl
- [ ] **M8 2G stretch**: deferred by the owner (2026-09-29): the homelab side (Sync, the war-room panel) waits until
      she's ready to sort out her server setup. Don't start it or ask about it until she brings it up.
- [ ] **On hold beside M8** (the owner, 2026-11-17, from `docs/FEATURE-IDEAS.md`): a physical ARM button, a GPIO MARK
      button, SMART reads on a path that isn't the dock's bridge, a search page on the archive, a phone status page with
      sign-in. Same rule as M8: don't start them or ask about them until she brings one up. Her picks for the next phase are
      in that file; the hardware audit for the end of phase 2 is `docs/PI-AUDIT.md`.
- [x] **READ LIMITS** (the owner, 2026-11-17: "let's do the rail limits thing with the ocr for a fall back if there's no text"; built
      that day, **not installed**). `gatboxlib/railread.py` reads a manual page by page (pdftotext; a page with almost no text is a scan,
      read by tesseract OCR within a 15-minute budget) and finds supply-rail limits: ranges ("4.75V to 5.25V", "between 4.9V and 5.1V",
      "11.4 - 12.6 V"), tolerances ("+12 VDC ±5%", "-12V +/- 0.6 V"), signs taken from the rail named on the line, a band only if it holds
      its nominal within ±15 %, and a number that runs into a letter ("5.2S", OCR's misread of 5.25) is no number. The manuals job runs it
      after every FIND A MANUAL download and on request (`op: read_limits`; LIBRARY → spec sheet → READ LIMITS), writing
      `<doc>.limits.json` beside the PDF. The spec sheet shows each as a proposal (page, words, READ BY OCR when it was), and CONFIRM (the
      page on screen first) adds a rail_limit with that page and those words, confirmed by the owner, which reaches the logger and syncs
      to the archive; NOT THIS sets it aside for good. Hard rule 12 holds: only a number read off the game's own manual can be confirmed
      this way (a made-up one is refused). System change: `tesseract-ocr` in the apt list and one MANIFEST line (`railread.py`); no unit
      changes. `test-railread.sh`: 34, `test-library-web.sh`: 140, `test-dash.sh`: 384, `test-bootstrap.sh`: 195.
- [x] **IMPORT** (the owner, 2026-11-17: "an image for carnevil on my laptop that I want on the box and archive"; built that day,
      **not installed**). Copy an image file into the store's `_incoming` folder (`scp FILE <user>@gatbox.local:/srv/gatbox/disks/_incoming/`;
      the disk job makes the folder 2775, group gatbox-disk-queue, which the owner's login is in). The DISK tab lists what is waiting
      (STILL ARRIVING until it has not changed for 60 s) with IMPORT: a machine or NOT ARCADE, what it is an image of, a label from the
      file's name. The disk job (`op: import`; `gatbox-disk import [FILE] -m SLUG`) hashes it (SHA-1 and SHA-256), fingerprints its first
      64 MiB, files it in the machine's folder as `<label>_<date>_<sha1[:8]>.img` with a sidecar that says "imported from a file" (no
      drive, so it can never be taken for the drive an image came from) and queues it for the archive. The same bytes already in the
      store: nothing moves, and it says where. Hidden files, `.part` files and symlinks are not imports. No system config.
      `test-disk.sh`: 216, `test-dash.sh`: 383. (From HOLES below, the file is copied with its zero blocks left out rather than renamed.)
- [x] **HOLES** (the owner, 2026-11-17: "build option 1, the holes after read and import"; built that day, **not installed**). A drive
      image's all-zero 64 KiB blocks become holes in the stored file: they read back as zeros, so the bytes, the SHA-1 and the SHA-256
      don't change, and the image takes the room its data needs (`du`; `ls -l` still shows the full size). `backend/gatboxlib/sparse.py`.
      READ: made in the hashing pass, which already reads the whole image, so no extra pass (ddrescue's own `--sparse` already left most
      zeros out). IMPORT: the file is copied into the store in one pass with the hashing, its zero blocks left out, and the original is
      removed from `_incoming` once the copy is stored; the stored image is the job's own file, like a READ's. `gatbox-disk holes [-i IMAGE]`:
      a one-time pass over images stored before this (only the parts holding data are read; it says how much each one freed). The
      archive: an all-zero 8 MiB part is punched as a hole instead of written (a part sent again after a failed check still replaces
      what was under it). The DISK tab shows "takes N GB" beside an image's size when that is less. System change: one MANIFEST line in
      the bootstrap and one in `archive/install.sh` (`sparse.py`); no unit changes. `test-sparse.sh`: 8, `test-disk.sh`: 226,
      `test-archive-disks.sh`: 34, `test-archive-install.sh`: 42, `test-dash.sh`: 390, `test-bootstrap.sh`: 198.
- [x] **rpcbind masked, and the owner's answers on the Pi's audit** (2026-11-17; built that day, **not installed**).
      rpcbind (from Pi OS's nfs-common) listened on port 111 on every interface, the hotspot included (audit 14.1). Nothing
      here uses NFS, so the bootstrap masks `rpcbind.socket` and `rpcbind.service` (the owner: "turn the bind off if nothing
      uses it"); `--check` lists it; `systemctl unmask rpcbind.socket rpcbind.service` undoes it. System change: those two
      units masked, shown in the PR. `test-bootstrap.sh`: 200. Her answers on the rest:
      - **Arming from a remote screen is fine** (14.5): a hold through Raspberry Pi Connect's screen sharing counts as the Pi's
        own screen, as it does today.
      - **The USB over-current storm of 2026-11-16** (6.4) came from a USB device on a port that pulled it down; nothing is
        plugged into that port any more.
      - **`_chd/carnevil.chd` was made from the CarnEvil image itself with chdman**, so it is not a MAME reference: MAME CHECK
        will never match against it. MAME 0.276's CarnEvil disks are a different dump.
- [x] **SET MAME SET** (the Pi's audit, 2026-11-17, 8.6: MAME CHECK said "no disk" for the CarnEvil image because the library game
      `carnevil` had no MAME set, and nothing on the 7" could give an existing game one; built that day, **not installed**).
      LIBRARY → SET MAME SET, on the Pi's own screen, for a game with no set: MAME's title list is searched, a clone is stored as
      its parent (as FIND GAME does), and the ROM-list job then builds the game's chips and disks, which MAME CHECK reads. A game
      that already has a set keeps it (409). `PUT /api/library/games/<key>/mame`. No system config. `test-library-web.sh`: 156,
      `test-dash.sh`: 391. For CarnEvil: SET MAME SET on `carnevil` (set `carnevil`), and the machine `s-0001-carnevil` linked to
      it (ALL GAMES on its page); then MAME CHECK compares against MAME 0.276's disks. The audit expects "no reference" next:
      the CHD in `_chd/` isn't either of 0.276's CarnEvil disks.
- [x] **Releases, and what is installed** (the owner, 2026-11-21: releases, no nightlies; built that day, **not installed**).
      A `v*` tag on `main` that CI passes becomes a GitHub release (`.github/workflows/release.yml`, README "Releases").
      The bootstrap now ends by recording what it installed in `/usr/local/share/gatbox/installed.json` (the tag or
      commit, the branch, local changes; no time, so `--check` stays quiet), and SYSTEM → Software shows it.
      System change: that one file, written by the bootstrap; no unit changes. `test-bootstrap.sh`: 202,
      `test-web-api.sh`: 187.
- [x] **The write gate** (the owner, 2026-11-17: "loopback-gate all writes"; built that day, **not installed**). gatbox-web
      had no gate on most of its changes: a phone, or any page open on one, could edit the roster, clear the machine, start a
      disk READ or confirm a rail limit. Now every change is the Pi's own screen's, checked in one place (`route()` in
      `server.py`), except the phone's own at the cabinet (`PHONE_WRITES`): Start/Stop, a mark, a new file, the profile, the
      alarm, which machine, a capture, ADD PDF and a tick on the swap checklist. From the network, any change a browser says
      came from another site's page (`Sec-Fetch-Site`, `Origin`) is refused, those included. Every response carries
      `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: same-origin`. No system config.
      `test-web-gate.sh` (new): 13; the whole suite passes (`test-dash.sh` 390).
- [x] **Games for the hubs' machines** (the owner, 2026-11-17: new cabcrawl and tracker games should reach the archive without
      her going to it; `docs/plans/2026-11-17-hub-games.md`; built that day, **not installed**). `backend/gatboxweb/hubgames.py`: a hub
      machine's key that names no game in the library becomes a game on the deck (titled from the machine's name), which the library
      sync takes to the archive; one that reads like a game the library has waits under LIBRARY → FROM THE HUBS (N) for SAME AS (the key
      kept, retired onto that game, which the apps follow) or ADD AS NEW. The apps (cabcrawl and the tracker PRs) give a new machine a key
      from its name. No system config: one new file in the MANIFEST. `test-library-web.sh`: 150, `test-dash.sh`: 384.
- [x] **LOGIC** (the logic analyzer; spec `docs/plans/2026-12-07-logic.md`; built 2026-12-07, merged 2026-12-08, installed on the
      Pi 2026-12-08 by the owner).
      [x] Task 0 on the Pi (2026-12-07): the analyzer is USB `0925:3881` "Lakeview Research Saleae Logic", straight into the
      Pi (bus 1, port 1, 480M; nothing on the MEGA4). sigrok-cli 0.7.2, libsigrok4t64 0.5.2, libsigrokdecode4 0.5.3 were
      there; `sigrok-firmware-fx2lafw` (0.1.7-3) and pulseview were not. uhubctl 2.6.0 is installed (the bootstrap installs it
      for POWER CYCLE T48, `docs/plans/2026-11-22-mega4-t48-power-cycle.md`; LOGIC doesn't use it). The packaged `60-libsigrok` + `61-libsigrok-plugdev` rules give `0925:3881` mode 660 to plugdev, so there
      is no rule of ours. Without the firmware a scan still lists the analyzer and exits 0, and every capture failed in
      about 0.11 s (`Failed to open resource 'fx2lafw-saleae-logic.fw'` / `Firmware upload failed` / `LIBUSB_ERROR_TIMEOUT`):
      the job calls a scan ready only when sigrok's stderr is clean.
      [x] Task 0b (2026-12-07, the firmware package unpacked under /tmp): the analyzer keeps `0925:3881` once the firmware
      runs, and its sysfs strings turn to `sigrok` / `fx2lafw` (that is what /api/devices and the tab's READY read). The node
      is root:plugdev 660 plus the seat's ACL. A plain `--scan` also lists libsigrok's demo device, so only fx2lafw's lines
      count. 8, 12, 16 and 24 MHz at 250 ms, 1 s and 2 s each returned exactly the samples asked for, twice, with
      gatbox-raillog running, in about the length plus 0.02 s: the cap is 48 M samples (24 MHz × 2 s), and longer was
      not tried. Under gatbox-web's own sandbox, `sigrok-cli -i … -O vcd` and `-P i2c` work; GLib only complains about
      the missing HOME, so gatbox-web gives sigrok-cli `HOME=/tmp`. The job's sandbox ran a scan and captures; a cold
      firmware upload inside it is not tried yet.
      [x] the job, `gatboxlib/logic.py` + `logicio.py`, gatbox-web's `/api/logic/*`, the LOGIC tab, import, the desk tool
      (`tools/gatbox-logic-desk`, the owner's Q2) [x] the owner's OK on the system-config diff (2026-12-08; rule 5: the apt
      package, the `gatbox-logic` user and group, `/srv/gatbox/logic` and the spool, `gatbox-logic.path/.service`, gatbox-web
      joining the group for the spool, the owner joining it for import) [x] installed (2026-12-08, the owner's word)
      [x] ⏸ the post-install checks and a first capture on the 7″ (the job's cold firmware upload inside its sandbox is first
      tried here; since the USB layout of 2026-12-08 the analyzer is behind the MEGA4, and Task 0b's rates were read straight
      into the Pi, so the first capture uses 24 MHz) [x] ⏸ `gatbox-logic import` of the 12-06 T2 captures from the laptop
      (both through LOGIC v3 Task 0 A and C, the owner's word, 2026-12-22).
      CI (2026-12-08) failed the FOR row's two-line check: the runner's fallback font is wider than the container's, and the
      Pi's Chakra Petch is wide too, so "FOR: Gauntlet Legends" beside CURRENT read "FOR: / Gauntlet…". CURRENT now takes FOR's
      15 px and padding. The browser suites only render the real fonts when `GATBOX_WEB_FONTS` names a folder holding the
      bootstrap's pinned files; without it the page falls back to whatever the machine has.
      Tests: `test-logic.sh` (logic.py 45, the job 49, the API 39, the desk's drift checks 3), `test-dash.sh` 415 (the
      LOGIC tab on the 7″ and a phone among them) then the desk tool in a browser 10, `test-dash-load.sh` 15, `test-web-api.sh`
      188; the whole suite passes. The 7″'s nav now runs the full height beside the
      header: at 56 px a tab, nine did not fit under it (516 px). The owner's answers: no MEGA4 arming (Q1), keep the
      laptop tool sharing the code (Q2), phone captures (Q3), sigrok's firmware load is not a hardware write (Q4, rule 6),
      edits through the job (Q5), a ninth tab (Q6).
- [x] **LOGIC v2** (what the T2 gun board's job of 2026-12-09 showed the tab lacked; spec `docs/plans/2026-12-09-logic-v2.md`,
      the owner's answers in it; built 2026-12-09 on `logic-v2`).
      [x] Task 0 on the Pi (2026-12-09, 20:24 UTC; the analyzer on its MEGA4 port, hooks off; gatbox-raillog active before and
      after). `lsusb -t`: the analyzer (`0925:3881`) on the MEGA4's USB 2 hub at 480M beside the T48; the meter's adapter, the
      scanner and the dock on the hub HAT (a USB 2 port); the store on the MEGA4's USB 3 side; the touch on its own port.
      4047 MB of RAM with 2.9 GB available; /tmp a 2.0 GB tmpfs; / (the archive too) ext4 on the SD card, 43 GB free;
      throttled 0x0; sigrok-cli 0.7.2. sigrok-cli used 12 to 18 MB, and no file passed 0.3 MB (lines at rest compress to almost
      nothing; a busy board's won't). The samples that came back, of those asked, written to /tmp (RAM) and to /var/tmp (the
      SD card); 1 and 2 MHz ran at 5 s and 10 s only:

  | rate | written to | 250 ms | 1 s | 2 s | 5 s | 10 s |
  |---|---|---|---|---|---|---|
  | 1 MHz | RAM | | | | 100 % | 100 % |
  | 1 MHz | SD card | | | | 100 % | 73.5 % |
  | 2 MHz | RAM | | | | 100 % | 100 % |
  | 2 MHz | SD card | | | | 100 % | 22.4 % |
  | 4 MHz | RAM | 100 % | 100 % | 100 % | 100 % | 100 % |
  | 4 MHz | SD card | 100 % | 100 % | 100 % | 39.0 % | 64.5 % |
  | 8 MHz | RAM | 100 % | 100 % | 100 % | 100 % | 100 % |
  | 8 MHz | SD card | 100 % | 100 % | 100 % | 100 % | 36.1 % |
  | 12 MHz | RAM | 100 % | 100 % | 100 % | 100 % | 100 % |
  | 12 MHz | SD card | 100 % | 100 % | 100 % | 60.0 % | 46.3 % |
  | 16 MHz | RAM | 100 % | 100 % | 100 % | 100 % | 100 % |
  | 16 MHz | SD card | 100 % | 100 % | 100 % | 67.7 % | 46.4 % |
  | 24 MHz | RAM | 100 % | no file | 100 % | 512 samples | no file |
  | 24 MHz | SD card | 100 % | 100 % | 100 % | 79.8 % | 22.4 % |

  A short capture printed sigrok's `Device only sent N samples.` and still exited 0. The three 24 MHz failures on /tmp
      all stopped 1.22 s in, exit 0, with no file or 512 samples: they never got going, where the same lengths to the SD
      card did (the cause is not measured). So on the Pi it is the SD card that cuts long captures short: the job now
      captures into its own /tmp and copies the file into the archive after (no unit change: `PrivateTmp=yes` was there).
      The length each rate may ask for is the longest that came back whole on /tmp (`logicio.MAX_MS`): 10 s from 1 to 16
      MHz, and 2 s at 24 MHz, where Task 0b measured it clean too; 5 s and 10 s at 24 MHz never started, so they aren't
      offered. The tab offers only the lengths that fit the rate, and gatbox-web (400) and the job refuse the rest. The Dec
      9 captures that came back short at 24 MHz for 2 s (the spec's point 5) carry the laptop tool's wording, "the host fell
      behind the analyzer", so they were made on the laptop; on the Pi, 24 MHz for 2 s came back whole written to either.
      [x] C1 checks by signal name (old sidecars through a frozen copy of the first map), C2 READINGS, C3 the presets from the
      T2 record (pins, expectations, the clip notes), C4 + C5 5 s and 10 s and the per-rate length, C6 CLIP CHECK and the
      no-edges banner, the tab (READINGS with a sparkline per slot, CLIP CHECK beside CAPTURE lighting the clip map), the
      channel labels 1 to 8 as on the analyzer's sticker (0 to 7 a tap away; her ask), and `gatbox-logic report` (Task 7's
      cross-check, which writes nothing).
      [x] ⏸ Task 7 on the laptop (2026-12-10): `gatbox-logic report` on the four Dec 9 T2 captures, under the names the T2
      record worked out, agreed with the record on every point. 12:33:59: both handshake checks PASS by name (56 of 56),
      conversion 28.0 to 31.3 µs (29.6 on average), DB7 = 0 in all 56 readings. 13:28:02 and 13:29:15: DB6, DB4 and DB2 = 0
      in every reading, MA2 = 1 at every /WR rise. 13:32:07: no /WR or /RD clipped, so no reference edge, and nothing read.
      (13:29:15 has 178 /WR rises and 177 results: it ends after its last /WR rise, before that conversion was read.)
      [x] ⏸ Sticker 1 = D0: a capture with the sticker's input 1 on the GPIO17 test signal (the MARK button's pin) shows it on
      D0 (LOGIC v3 Task 0 B, the owner's word, 2026-12-22).
      [x] merged 2026-12-10 (#115) and installed on the Pi the same day (the owner's word). No system config: the job's unit
      already has PrivateTmp, and the labels setting is a file in gatbox-web's state directory.
      Tests: `test-logic.sh` (logic.py 78, the job 69, the API 51, the desk's drift checks 3), `test-dash.sh` 469 then
      the desk tool in a browser 10.
- [x] **LOGIC v3** (the owner's ask of 2026-12-10: "let's keep working on the logic", and all four of the gaps the v2 review
      named; spec `docs/plans/2026-12-10-logic-v3.md`, the overnight choices marked in it; built 2026-12-10 on `logic-v3`).
      [x] C1 KNOWN GOOD and COMPARE: INFO marks a capture as the machine's known-good one for its preset (a sidecar edit
      through the job, like a label); COMPARE measures a capture against it by signal name (checks that fail here only, a
      latency more than 25 % off, a line stuck or no longer moving, an edge rate more than 25 % off, a READINGS bit stuck
      here only) and the CHECKS pane opens with the verdict. [x] C2 a capture's RECORD (`/api/record?kind=logic`): the board,
      the capture, CHECKS, READINGS, KNOWN GOOD, the archive, and the bench blanks; RECORD in INFO. [x] C3 TRIGGER beside
      RATE and LENGTH: a line, RISE or FALL, NONE/10/25/50 % before it, waiting 5/10/30/60 s; NOTHING TRIGGERED when it
      never came; the waveform marks the edge with a T. [x] C4 captures to the archive: gatbox-disk-send sends each capture
      and its sidecar (an edited sidecar alone), whether or not the store is plugged in; the archive keeps them in
      `<disks>/logic`, and its weekly sweep checks them; the tab tags a sent capture ARCHIVED.
      [x] ⏸ Task 0 A: the analyzer replugged at its own end, LOGIC → SCAN → READY, then 24 MHz for 2 s comes back whole.
      [x] ⏸ Task 0 B: sticker 1 = D0 (the GPIO17 test signal on input 1, then on input 8; carries over from v2).
      [x] ⏸ Task 0 C: the laptop's 2026-12-06 captures imported (`gatbox-logic import`, `--dry-run` first).
      [x] merged (#117, 2026-12-11) [x] installed (the bootstrap from main; the archive's `archive/install.sh`).
      [x] ⏸ Task 0 D (once installed): a TRIGGER on the test signal already running puts the T on the first rise in the file;
      one started after CAPTURE puts it 25 % in with no rise before it; one on an idle input says NOTHING TRIGGERED
      after its wait (the spec's three runs).
      [x] ⏸ Task 0 E (once installed): KNOWN GOOD on a test-signal capture, a second one MATCHES, one with the wave stopped
      DIFFERS, and that one's RECORD on a phone (PHILOSOPHY.md §7: run on real hardware, with the record kept).
      [x] ⏸ Task 0 F (once installed, at home): a real capture on the archive (`--status`'s `captures_why`, ARCHIVED in the list).
      Task 0 A to F and the installs: done by 2026-12-22 (the owner's word, 2026-12-22). She sent no figures, so where run 1's T fell (the first rise,
      or 25 % in) is not recorded.
      No system config: the units are unchanged (gatbox-disk-send could already read `/srv/gatbox/logic`: `ProtectSystem=strict`
      leaves /srv readable and the captures are 664 in 2775 folders). An archive that hasn't been updated answers 404 to
      captures, and gatbox-disk-send says so and goes on with the images.
      Tests: `test-logic.sh` (logic.py 94, the job 76, the API 72, the desk's drift checks 3), `test-archive-disks.sh` 62,
      `test-disk-send.sh` 42, `test-dash.sh` 481 then the desk tool in a browser 10, `test-writelog.sh` 45,
      `test-web-api.sh` 188, `test-web-gate.sh` 13, `test-archive.sh` 108, `test-archive-check.sh` 22, `test-archive-pages.sh`
      87, `test-archive-install.sh` 49, `test-archive-layout.sh` 303, `test-disk-sweep.sh` 43, `test-dash-load.sh` 15,
      `test-bootstrap.sh` 241, `test-antislop.sh` 11.
- [ ] **LOGIC v4** (the owner's OK of 2026-12-22 on the order and the note, `docs/plans/2026-12-22-logic-v4.md`; two PRs).
      [x] v4a built 2026-12-22: B1 export (`/logic/<id>.vcd` and `.csv`, `gatbox-logic export`, INFO → EXPORT), B2
      `docs/modules/logic.md` (the table against PulseView and Saleae Logic, read from their own docs that day), B3 a source
      on every preset limit and GATBOX threshold (shown under each result and on the RECORD), B4 "check this next" on every
      finding (one table, `logic.NEXT_STEPS`), B5 `docs/build/logic-analyzer.md` (Level 1). No system config.
      [ ] the warnings' words in B5 checked by the owner (v4a's PR shows them).
      [ ] ⏸ Task 0 A (after v4a is installed): a busy capture exported as VCD and CSV from the 7" and a phone, each file's
      size and time noted; the `.vcd` opened in PulseView and GTKWave, the `.csv` in a spreadsheet; the names match the clip map.
      [ ] ⏸ Task 0 B: follow the build doc from the box to the first capture, timed; the photos; the order date.
      [x] v4b built 2026-12-22 (stacked on v4a): P1 HUNT (`POST /api/logic/hunt` and `/stop`, `gatbox-logic hunt`, the
      job's `hunt` op: captures into its /tmp until a CHECK, EXPECT, FLAGS or COMPARE stop, then files the fault capture and
      the one before it, or the last one on STOP or a cap; 30 min and 500 captures at most; the blind time between captures
      measured), P3 SHORT PULSES on MEASURE (`GET /api/logic/glitches/<id>?ch=&under_ns=`, `logic.glitches`), P4 OVERLAY on
      COMPARE (`GET /api/logic/overlay/<id>`, `logic.align`, ALIGN B ON A by hand). HUNT is on the RECORD.
      [ ] P2 (triggers on more than one line) waits for Task 0 D.
      [x] the unit change (rule 5): `gatbox-logic.service` `TimeoutStartSec=5min` → `40min`, so a 30-minute HUNT isn't
      killed. The owner OK'd it on 2026-12-22 ("I'm ok with the system change"), in v4b's PR. [ ] ⏸ the install: the bootstrap.
      [ ] ⏸ Task 0 C (after v4b is installed): a HUNT on a running board with EXPECT on, stopped by hand, then one that
      catches a fault (a hook pulled off mid-hunt); the blind time and the capture count noted.
      Tests (v4b): `test-logic.sh` (logic.py 127, the job 89, the API 96, the desk's drift checks 3), `test-dash.sh` 513
      then the desk tool in a browser 10.
      Tests (v4a): `test-logic.sh` (logic.py 111, the job 76, the API 82, the desk's drift checks 3), `test-dash.sh` 503 then
      the desk tool in a browser 10, `test-licence.sh`, `test-antislop.sh` 12, `test-rules.sh` 7.
- [x] **WRITES and RECORDS** (the owner's picks of 2026-12-08: an audit log of every hardware write, and a printable record
      for every procedure; design note `docs/plans/2026-12-08-write-log-and-records.md`; built 2026-12-08 on `write-log`,
      merged #110, installed 2026-12-08). SYSTEM → "Hardware writes" opens WRITES: every burn (`burns.jsonl`, gatbox-dump) and every disk
      WRITE, RESTORE, FORMAT and HOLES pass (`<store>/writes.jsonl`, gatbox-disk) merged newest first, a filter by kind,
      each row its record. Reads stay out of the log. RECORD on SESSIONS, the DUMP tab and the MACHINE fold opens a session's,
      dump's or burn's record; one card draws them all, DISK's job record included (unchanged: `/api/disk/record`). A phone
      reads both and PRINTs a record (black on white, a blank is a rule to write on); the 7" has no PRINT. New routes:
      `GET /api/writes?kind=&limit=` and `GET /api/record?kind=&id=`. Log changes: HOLES now appends an `op: holes` line;
      a burn line adds `written` and, from the CLI, `armed: {"by": "terminal", "typed": …}`. No system config: three new
      files in the MANIFEST (`gatboxlib/records.py`, `gatboxlib/writelog.py`, `gatboxweb/writelog.py`).
      Also fixed: the MACHINE fold's dump CHECK opened `undefined/<file>`.
      [x] code and tests [x] merged (#110, 2026-12-08) [x] installed (the bootstrap from main, with the sweep;
      on 2026-12-09 the Pi's check found the installed files matching a checkout that has #110 to #112) [x] the owner's RESTORE of
      2026-12-08 listed, verified (the Pi's audit, 2026-12-09) [x] a look at SYSTEM → WRITES on the 7" (the owner's word, 2026-12-22).
      Tests: `test-writelog.sh` (new) 45, `test-disk.sh` 228, `test-dump.sh` 74, `test-romsync.sh` 54, `test-web-api.sh` 188,
      `test-web-gate.sh` 13, `test-bootstrap.sh` 227, `test-dash.sh` 430 (WRITES and the records on the 7" and a phone, the
      print view), `test-dash-load.sh` 15, `test-archive-layout.sh` 303, `test-antislop.sh` 11.
- [x] **The integrity sweep and REFERENCES** (the owner's picks of 2026-12-08: the image integrity sweep and the test-fixture
      library; design note `docs/plans/2026-12-08-sweep-and-fixtures.md`; built 2026-12-08 on `sweep-fixtures`, merged #111,
      installed on both sides 2026-12-08). `gatbox-disk-sweep` (+ `.timer` every 4 hours, `.path` for SWEEP NOW) re-hashes each stored image against
      its sidecar's SHA-256 once a week, reading twice on a difference, and runs `chdman verify` on the CHDs in `_chd/`; it
      stops for any disk job and writes only its own state (`/var/lib/gatbox-disk-sweep`). The DISK tab's store line says
      INTEGRITY, each image carries its last check (a MISMATCH says not to write it, and whether the archive's copy matches),
      and SYSTEM has an Image integrity tile with SWEEP NOW on the Pi's own screen. REFERENCES (a segment on DISK): MARK an
      image as known good (its sidecar only), the CHDs beside them, and CHECK AGAINST THE REFERENCES, a disk job that reads a
      drive once and answers MATCHES, DIFFERS (where, and whether it reads as the game's own writes) or NO REFERENCE, writing
      nothing. The archive sweeps its copies too (`gatbox-archive sweep`, `gatbox-archive-sweep.timer`): a damaged disk image
      is moved to `<disks>/damaged/` and kept, and gatbox-disk-send sends it again when the deck's own copy matched at its last
      check; otherwise it is HELD and the DISK tab says why. The owner's answers: weekly, the automatic re-send, the FOR
      machine's references (all of them for NOT ARCADE), no MAME CHECK needed for a reference, SWEEP NOW on SYSTEM.
      System config (rule 5, shown in the PR): the `gatbox-disk-sweep` user in the `gatbox-disk-queue` group (sysusers), its
      spool `/var/spool/gatbox-disk-sweep` (tmpfiles), the three units, and two lines in `gatbox-web.service` (read the
      sweep's state, write SWEEP NOW's request). On the archive: two units and a drop-in through `archive/install.sh`.
      [x] code and tests [x] the owner's OK on the system-config diff (2026-12-08) [x] merged (#111, 2026-12-08) [x] installed on the Pi (the bootstrap from main) and the archive
      (`archive/install.sh`), 2026-12-08 [x] a sweep that reaches the CHD (2026-12-09, below) [x] a look at DISK and SYSTEM on the 7" (the owner's word, 2026-12-22).
      Tests: `test-disk-sweep.sh` (new) 43, `test-disk-refs.sh` (new) 30, `test-disk.sh` 235, `test-disk-send.sh` 33,
      `test-archive-disks.sh` 54, `test-archive-install.sh` 49, `test-bootstrap.sh` 241, `test-web-gate.sh` 13,
      `test-dash.sh` 448 (the integrity line, a MISMATCH, SWEEP NOW, REFERENCES' three answers on the 7"; a phone
      reading both without buttons).
      Task 0 (2026-12-08, the owner): the store is behind the MEGA4 at 5000M, ext4; nine images, about 324 GB as files and
      169 GB on the drive; two 75 GB images share the first eight digits of their SHA-1 (`_5706740a`), likely the same bytes
      stored twice (nothing here deletes either). Timings: `sha256sum` of CARDGL's image (`ls -h` 15G, no holes) took 3 min
      0 s, 18 s of it CPU, and printed its sidecar's SHA-256: 83 to 89 MB/s (`ls` rounds the size), about 5 GB a minute,
      twice the 11-16 rate, with the drive setting the pace (a few GB may have come from the page cache after a first,
      stopped run). RUSH2049's 149 GB image (1.8 GB on the drive) ran 1 min 31 s on 71 s of CPU before it was stopped: its
      holes cost CPU, not the drive. So a first sweep reads the store's 169 GB of data in about 33 minutes. The sweep's
      journal line gives each matched image's size, the part on the drive and the rate (`journalctl -u gatbox-disk-sweep`).
      `chdman verify -i` of the CarnEvil CHD (1.6 GB): "Raw SHA1 verification successful!", "Overall SHA1 verification
      successful!", exit 0; the sweep goes by the exit status.
      First runs (2026-12-08, times UTC). The Pi, 20:56 to 21:28: eight images matched their sidecars. Images that are nearly
      all data read at 91 to 108 MB/s: CARDGL 16.0 GB in 168 s, `simpsons/TEST2` 80.0 GB (76.8 GB on the drive) in
      842 s, the CarnEvil Quantum image 3.2 GB in 30 s, the two 65 MB CF cards under a second each. RUSH2049's 160 GB image
      (1.8 GB on the drive) took 196 s, its holes hashed as zeros; 6 min 28 s of CPU for the whole run. At 21:27:55 a disk job
      was queued (a FORMAT CHECK, the start of the owner's FORMAT and RESTORE hardware test) and the sweep stopped, as it should, ten minutes into `unassigned/wd800jd-test` (80 GB): it said it stopped
      there and carries on from there. The next run, 01:28 to 01:42 on 2026-12-09 (the RESTORE was done by
      then), read that image again from its start and matched it, then verified `_chd/carnevil.chd`: the first complete
      pass, all nine images and the CHD good. The archive, 20:55 to 21:21: "387 checked, all good" (its disk
      images and stored files), 11 min 11 s of CPU, 59 MB at most; nothing moved to `damaged/`.
- [x] **PRIVACY** (the owner, 2026-12-11: a filter to turn on in the settings for filming the screen; design note
      `docs/plans/2026-12-11-privacy-mode.md`; built 2026-12-11 on `privacy-mode`, merged that day (#119), installed by 2026-12-22). SYSTEM →
      Privacy, OFF / ON: while it is on, every open page (the 7" and a phone) shows ••• for IP and MAC addresses, web and
      email addresses, host names, Wi-Fi network names, drive serials, the names, folders and text inside a disk image and
      people's names on records, blurs the pictures from a disk image, and shows PRIVACY ON at the right end of the header. The
      roster, the machines, the hub names and the readings stay (her answer). gatbox-web keeps it (`privacy.json` in its
      state directory) and tells every page (`event: privacy`); a page opened while it is on arrives covered. A phone may
      switch it (her answer). It covers the dashboard only, not the desktop, a terminal or the address bar. New routes:
      `GET`/`POST /api/privacy`. No system config: one new file in the MANIFEST (`gatboxweb/privacy.py`).
      [x] code and tests [x] merged (#119, 2026-12-11) [x] installed [x] a look at it on the 7" and a phone, with a recording
      (the owner's word, 2026-12-22). PHILOSOPHY.md's definition of done: §7's run on the 7" with a recording is done, by her word. The rest is met or
      doesn't apply: one switch in plain words, `/api/privacy` for the full layer, the gaps (the desktop, a terminal, the
      address bar) said on the card and in the note, rules 10 and 13 checked, no hardware to build, offline.
      Tests: `test-web-api.sh` 199, `test-web-gate.py` 15, `test-dash.sh` 484 and the logic desk 10, `test-dash-load.sh` 15 (SYSTEM and FILES, on and off).
- [ ] **IC17 burn safety** (the owner, 2026-12-16: an audit for the SegaSonic IC17 repair, then "pin 00.1.32, refuse on hash
      mismatch" and "start steps 1 to 5, keep power manual"; note `docs/plans/2026-12-16-ic17-burn-safety.md`; built on
      `claude/ic17-burn-safety-1797451912`, merged 2026-12-17 (#125)). SHA-256 for every image, read and read-back; minipro
      held to the options gatbox-dump needs and the T48 pinned to firmware 00.1.32 (another version, or none named, stops the job);
      the burn allowlist (`data/gatbox-burn-profiles.json`, rules in `gatboxlib/burnprofiles.py`): a complete profile per part with
      the image it must get, a mismatch refused, the chip read all 0xFF before the write; the IC17 profile (`AM27C1024@DIP40`,
      MAME `sonic` / `epr-15787c.ic17`) with its adapter and byte order blank, so it is refused until she fills them; a run folder
      per job in `/srv/gatbox/roms/_runs/` with the bench's words and POWER-ON / WARM RESET events; the archive's new files
      read-only. Every part now needs a profile to be burned. Power stays manual (rule 8). No system config.
      [x] code and tests [x] merged (2026-12-17, #125) [x] installed [x] `minipro --version` says 00.1.32 on the Pi (2026-12-17;
      minipro's source shows that line before every chip operation, so the pin sees it) [x] `minipro -L` / `-d`:
      `AM27C1024@DIP40`, 65536 Words, no adapter (its "Available on: TL866A/CS" is minipro's print with `-q t48`, not its
      database: the note's "On the Pi" section) [x] the IC17 profile's adapter: none (2026-12-18, from that `-d` output) [x] the
      IC8 read (EPR-15786C, 2026-12-17: two jobs, identical, SHA-256 `a2933f98…`: the board's conversion IC8, not MAME's stock
      chip) [x] the IC17 profile completed from it: `as-read`, and, since this board is a desuicided conversion, the repaired
      image's SHA-256 `2850d4f2…1a2b` (131072 bytes, CRC32 82B00210) in place of MAME's stock `epr-15787c.ic17`; the original IC17
      reads `7c6eb3ac…` (CRC32 CA8A12CF) [x] the image in `_images/` (`IC17-fixup-a-v1-cc74.bin`, read-only, never in git) [x]
      installed [x] the first IC17 burn, onto her blank AMD AM27C1024-150DC, with its run and record (2026-12-17: blank check, all 0xFF,
      write, verify, two read-backs equal to the image's SHA-256, and a read after reseating that matched too; gdd-site's SegaSonic IC17 part 2)
      [x] the datasheets named (gdd-site's SegaSonic IC17 part 2): AMD Am27C1024, publication 06780 Rev I, and Am27C020, publication 11507 Rev J. VPP is
      12.75 V ± 0.25 V, so minipro's 13 V is in range, 0.5 V under the 13.5 V maximum. The programming VCC is 6.25 V where minipro
      uses 6.5 V, under the 7.0 V maximum; the tolerance sits in a DC programming table the text she read doesn't hold, so that one
      is unsettled [x] step 6, the procedure card and pinout on the 7": skipped (the owner, 2026-12-22: "skip step 6").
      The laptop agent's runbook for the three chips (IC8 read, IC9 and IC17 burns): `docs/runbooks/2026-12-18-segasonic-chips.md`.
      **IC9 (2026-12-18):** the original EPR-15780C (TI TMS27C020) has a pin broken off, so IC9 gets the owner's blank AMD
      AM27C020-120DC. The profile `segasonic-ic9` is complete: `AM27C020@DIP32` (the part this T48 burned and verified on
      2026-09-29), DIP32, no adapter, as read, MAME `sonic` / `epr-15780c.ic9`. [x] the profile [x] installed [x] the image in the
      archive or `_images/` (MAME's SHA-1) [x] the IC9 burn, with its run and record (2026-12-17, the same sequence; a read after reseating matched)
      [x] POWER-ON on the board (2026-12-21, gdd-site's SegaSonic IC17 part 2): sound but no picture at first, and the same with the original ROMs back in, so
      not the chips; the cab's sync wires weren't separated, and once they were the game ran. With the repaired IC17 in, a new
      game after the bad ending started and played normally: the path that froze before. [ ] acceptance: three cold power-ons, a
      full clear through the credits and name entry (planned for 2026-12-23), escapes won and failed without a reset, continues,
      extended play.
      A slip on 2026-12-17: the first read after reseating the new IC9 was labelled with IC17's name, so the archive holds IC9's
      bytes as `EPR-15787C_<hash>` beside the real IC17 original. The archive's files are read-only, so it stays; the hash in
      the name tells them apart.
      **IC8 (2026-12-18):** the original EPR-15786C has bent pins, so it gets a new chip too (the owner; 2026-12-18 she first said
      IC18, then corrected it to IC8, so the IC18 profile of #127 came out again). Like IC17 it is the conversion's chip, so the
      profile `segasonic-ic8` expects her own read of it (2026-12-17, two jobs, identical, SHA-256 `a2933f98…`), in the archive:
      `AM27C1024@DIP40`, DIP40, no adapter, as read. It shares the part with `segasonic-ic17`, so a burn names its profile (the 7":
      WHICH BURN PROFILE?). The part assumes another AMD AM27C1024 blank: hers to confirm. [x] the profile [x] installed. IC8 stays original (gdd-site's SegaSonic IC17 part 2: the blanks she had weren't blank, and went into the UV eraser;
      the owner, 2026-12-22: "I probably won't"). Not planned: her blank's part confirmed, the read checked for a dead pin (the
      runbook's Part 7b), the IC8 burn. The profile stays, unused.
      PHILOSOPHY.md's definition of done: the T48 runs are done, with their run folders and records, and the board has run
      (2026-12-21); acceptance is still open (step 6 skipped). The rest is met or doesn't apply (the note's last section).
      Tests: `test-dump.py` 124 (with the IC9, IC17 and IC8 profiles, 2026-12-18), `test-writelog.py` 51, `test-dash.py` (the PROFILE line, the RUN row, the run panel).
- [ ] **Owner requests (2026-09-29)**, off-spec, one at a time with her OK on each design:
      [x] + ADD MACHINE / EDIT / EXPORT ROSTER, and CAPTURE → SAVE READING (code + tests/test-roster.sh, test-dash)
      [x] installed (d578961) [x] each machine's ROM checklist from MAME's own hash data, no ROM sets downloaded
      (code + tests/test-mame.sh, test-dash) [x] manuals: MANUALS tab (viewer, search, phone upload), spec sheet
      (the manual's limits with page + words, CONFIRM, actual values from the field) (code + tests/test-manuals.sh,
      test-dash) [x] install both (owner OK'd the group, the folder, the unit) [x] the manuals list for the floor +
      fetch (396 documents for 88 of 95 machines, 389 on the Pi, 1.2 GB) [x] spec sheets read off the manuals (18
      rail limits on 10 machines, 52 facts on 42) [x] the list installed [x] project update + journal

### M0 notes (2026-09-28)
- **Spec vs reality:** the handoff and the project CLAUDE.md say the logger already writes `# mode=`, a
  `/run/gatbox/mode` file, and one file per dial mode. It doesn't: the installed logger is the 09-23 one + web
  Start/Stop (the 09-24 dial-through landed in one file). Those behaviours are built in M4b instead.
- **RTC (M1 step 1, read-only):** `rpi-rtc` rtc0, hctosys=1, `charging_voltage` 0 (min 1.3 V, max 4.4 V), no
  `rtc_bbat` line, BATT_V 3.126 V. At the 09-27 boot the RTC read 1970-01-01T00:00:13 (cell just fitted), so the
  system clock started at timesyncd's saved 09-25 16:33 until NTP at 19:31. The kernel's 11-min sync
  (`CONFIG_RTC_SYSTOHC=y`) set the RTC after that: RTC − system = 0 s on 09-28. No fake-hwclock on this image
  (timesyncd's `/var/lib/systemd/timesync/clock` plays that role); `hwclock` missing (util-linux-extra).
- `/dev/rtc0` is root-only (0600); sysfs `since_epoch` is world-readable.
- Two 09-25 files end in a run of NUL bytes (power pulled while logging); report and web both skip it.
- A 137 MB `Warp-ARM64.AppImage` sits in `~/gatbox`: not source, git-ignored, left alone.

### M1 notes (2026-09-28)
- **Charging guard (bootstrap):** `GATBOX_RTC_BATTERY` is gone and is refused if set. `GATBOX_RTC_CHARGE` accepts only
  `ML2020`, exactly, and is checked before the root check. Otherwise any active `rtc_bbat_vchg` in config.txt is
  commented out with a dated note (a combined `dtparam=` line keeps its other params). The backup goes to
  `config.txt.pre-rtc-guard`, and the bootstrap then asks for a reboot. On this Pi it's a no-op (no such line).
- **gatbox-rtc-sync** (`/usr/local/sbin`, root oneshot + timer: 2 min after boot, then hourly): only when
  `NTPSynchronized=yes`, runs `hwclock --systohc --utc` and writes `/var/lib/gatbox/rtc-synced` = `<epoch> <iso>`.
  `hwclock` comes from `util-linux-extra` (added to the packages) and keeps `/etc/adjtime` (UTC).
- **Logger clock label** (once per session start): `ntp` if NTP-synced; else `rtc (RTC-held time; last set from NTP
  <iso>)` if the stamp exists, RTC ≥ stamp, and |system − RTC| ≤ 5 s; else `unverified (…)` (wording unchanged).
  A trusted RTC skips the 90 s NTP wait. When timesyncd's `/run/systemd/timesync/synchronized` appears mid-session,
  one `# clock-sync=ntp at <iso>` line is added. That's a builtin file test, so the sample loop still doesn't fork.
  `gatbox-raillog --clock-label` prints what a session started now would get.
- **gatbox-status:** a `clock` line (what new sessions will say) and an `rtc` line (charging OFF/CHARGING,
  RTC−system, last NTP→RTC write, cell voltage). It only calls a logger that supports `--clock-label`.
- **gatbox-web:** NTP / RTC / UNVERIFIED badge per session (+ "NTP from hh:mm:ss" after a mid-session sync) on the
  list and the session page, and in the PDF header. The report needed no change: `# clock=` and `# clock-sync=`
  lines show up as `note:` lines.
- **bootstrap:** an offline `apt-get update` failure is now a warning, not a stop (rule 4).
- **Tests** (`tests/`, no root, never touch the real service/port/logs): `test-clock-label.sh` (13),
  `test-raillog-clock.sh` (10, fake sigrok-cli end-to-end), `test-rtc-guard.sh` (13).
- **Physical test (⏸):** shut down, pull power ≥10 min, boot with no internet, `date` + `gatbox-status`, start a
  session: its line 2 must be `# clock=rtc (…)`.
- **Result (2026-09-28):** unplugged 09:26 → warehouse boot 11:00 with no network: kernel set the clock from the
  RTC (11:00:34), logger said "clock from the RTC … not waiting for NTP", and `rail_20260928_110134.csv` line 2 is
  `# clock=rtc (RTC-held time; last set from NTP 2026-09-28T09:16:43)`. gatbox-rtc-sync at 11:02 correctly left the
  RTC alone (not NTP-synced). Unplugged again 12:03 → home boot 14:06: NTP corrected the clock by **+0.65 s** (RTC
  has 1 s resolution). Cell 3.12 V afterwards, charging_voltage 0.
- The warehouse file lost only its last sample to a NUL tail (Stop at 12:02:56, power pulled ~14 s later). The
  09-25 files lost ~7–15 s the same way. Possible fix: `sync` the file at session end (one fork per session).

### M2 notes (2026-09-28)
- **Layout:** `backend/` (raillog, web, rtc-sync, ap-fallback + units), `tools/` (status, rail-report), `bootstrap/`
  (installer + `files/`), `data/` (roster, machine specs: ref copies), `docs/` (spec, plan, `ref/` mockup + project
  CLAUDE.md, `journal/`, `history/` = the original Phase 1 script, its payload, the 09-23 log, the 09-24 diffs),
  `tests/`. Moved with `git mv`, so each file keeps its history.
- **Bootstrap shape: install straight from the checkout** (not the single-file heredoc build). Why:
  - one copy of each file: no generated file, and no hand-splicing into heredocs (which went wrong once on 09-24);
  - `git log` of a script is that script's real history;
  - "re-run changes nothing" is simple: `put_file` writes only when content or mode differs, and services restart
    only when their own files changed (a logger restart ends the live session);
  - offline re-runs are trivially safe: apt is skipped when every package is present, minipro when the pinned
    version is installed, fonts when their sha256 matches;
  - the spec's install line is `git clone` + `sudo bash bootstrap/gatbox-bootstrap.sh` anyway.
  The cost: the bootstrap is no longer one self-contained file for the claude.ai project. The project gets the
  GitHub repo, or the handful of files, instead. `--extract DIR` still writes everything under a scratch root for
  review, and `--check` (no root) lists what a run would change.
- **Re-run hygiene:** groups are added only if missing, I2C/SPI are toggled only if off, journald restarts only
  when its drop-in changed, `daemon-reload` runs only when a unit changed, udev reloads only when a rule changed.
- **Logger SD fix:** `sync -d` on the session file every 20 samples (~10 s) and at session end. Bounds a power-cut
  loss to ~10 s (09-25 lost 7–15 s; a Stop then a quick pull loses nothing). One fork per 20 samples.
- **minipro:** not packaged in Trixie, so the bootstrap builds the pinned upstream tag **0.7.4** (2025-08-02, commit
  3808aec) into `/usr/local` from `/usr/local/src/minipro`. It was test-built here (scratch, local libusb headers):
  it compiles clean and lists T48 among its supported programmers. Its `make install` skips the udev rules on Pi OS (no
  `udev.pc`), so `bootstrap/files/minipro-0.7.4/` carries upstream's three rules byte for byte: T48 = `a466:0a53`,
  group `plugdev` (the owner is in it) + `uaccess`. Bump the tag and the rules together.
- **MAME:** `mame` 0.276 from apt (+ mame-data, libportaudio2, libutf8proc3; ~515 MB), for `mame -romident` only.
- **GitHub (public):** `digitalunconciousness/Gatbox`, pushed over SSH with a repo-only deploy key
  (`~/.ssh/gatbox_github`, `Host github-gatbox` in `~/.ssh/config`; GitHub's ed25519 host key checked against its
  published fingerprint). Before the first push the whole history was rewritten: noreply author/committer, UTC
  timestamps, names/username/home network/timezone replaced by placeholders, the workplace roster dropped (now
  git-ignored in `data/`). Real values: `SITE.local.md` (git-ignored). A local `.git/hooks/pre-push` refuses
  personal details, the roster, `*.local.md` and non-UTC timestamps. Commit with `TZ=UTC git commit`.
- **Installed 2026-09-28 16:17** by the owner. It wrote the new logger + 3 minipro udev rules, installed
  libusb-1.0-0-dev + mame (+ mame-data, libportaudio2, libutf8proc3), and built minipro 0.7.4
  (`/usr/local/bin/minipro`, `/usr/local/share/minipro/{infoic,logicic}.xml`). Only gatbox-raillog restarted; the
  web view was untouched. Disk +0.6 GB. Afterwards `--check` said "nothing to change". Offline re-runs need no
  network: apt, minipro and fonts are all skipped when present.
- **MAME smoke test:** `mame -romident` with HOME in scratch writes no files. It takes ~8 s and peaks at **485 MB RSS**
  (don't run it in parallel with other heavy jobs). Exit 0 = match, 9 = no match. **All-FF data "matches"**:
  an 8 KB all-FF file matched a run of ColecoVision sets' blank ROM halves. M7 must flag all-FF (and all-00) *before*
  reporting a MATCH.
- **minipro part names** include the package: `minipro -q t48 -L 27C1024` → `AM27C1024@DIP40`, `AT27C1024@DIP40`, …
  (works without the T48 plugged in).
- **⏸ T48 re-verify (2026-09-28): PASSED.** Chip: SegaSonic The Hedgehog EPR-15781C, marked 27C020-15. T48 direct on a
  Pi port (not the hub), 5.0 V supply, owner has plugdev access. Generic `27C020@DIP32` refused: **Invalid Chip ID:
  expected 0x8934, got 0x9732 (TMS27C020@DIP32)**. 0x97 = Texas Instruments. Read as `TMS27C020@DIP32` (ID OK, never
  `-y`), twice, 1.3 s each: both reads identical, 262144 bytes, SHA1 `9f524012a7adbc71737f90fc556f0ce9adc2bcf8`
  CRC32 `65b06c25` = MAME 0.276 `sonic` `epr-15781c.ic18`, and `mame -romident` names it. Copy kept outside the
  repo (`~/t48-dumps/`); `*.bin` is git-ignored and the pre-push hook refuses `.bin` files.
  - For M7: minipro's chip-ID check caught a real mismatch and named the right part, so surface that message and
    re-select explicitly (never `-y`). `-z` pin check → "Pin test is not supported." for this part: handle it. Read
    progress uses `\r`/`ESC[K`: strip it from logs.
### M3 notes (2026-09-28)
- **Either HDMI port, by design:** nothing names an output. EDID gives 1024×600 @ 59.85 on HDMI-A-1 and HDMI-A-2
  (the panel identifies as "Addi-Data GmbH 0x0004"), so no `video=` in cmdline.txt. Touch is left **unmapped**, which
  with one display covers the panel on either port and any USB port. Chromium in kiosk goes full screen on the only
  output. With a second display (the future GBS path), touch and the kiosk would need pinning to the panel's output:
  find it by EDID make, not by port.
- **autotouch (Pi OS):** runs at every login from `/etc/xdg/autostart`. The first time it sees one touchscreen + one
  display with no mapping, it writes `<touch deviceName="WaveShare WS170120 (USB 1-1)" mapToOutput="HDMI-A-1"
  mouseEmulation="yes"/>` into `~/.config/labwc/rc.xml` (done 09-28 11:00, `rc.bak` = before), then never updates it.
  libinput names carry the USB port, so after replugging (now `(USB 3-1)`) it no longer even matched. It also turns
  on mouse emulation, and the dashboard needs real touch for multi-finger gestures. The bootstrap now installs a
  `Hidden=true` override (`~/.config/autostart/autotouch.desktop`) and removes that line (backup
  `rc.xml.pre-gatbox-touch`).
- **Kiosk:** `gatbox-kiosk-launch` starts from XDG autostart (`~/.config/autostart/gatbox-kiosk.desktop`). That's a
  deliberate deviation from the spec's `~/.config/labwc/autostart`: XDG autostart is additive, so the desktop's own
  startup (panel, desktop icons) always runs. It waits for gatbox-web, clears Chromium's crash state (no "Restore
  pages?" after a power cut), runs Chromium 153 with commented flags in its own profile
  (`~/.local/share/gatbox-kiosk`), restarts it if it dies, and one launcher at a time (flock). `gatbox-kiosk
  on|off|start|status` (state in `~/.config/gatbox/kiosk`, missing = on). URL: gatbox-web's `/` until M5 → `/dash/`.
- **EXIT KIOSK:** `POST /kiosk/exit` works from 127.0.0.1 only (403 otherwise). `GET /kiosk/state` gives `exit_at`,
  and the launcher polls it and acts when the value *changes* (not on a time comparison: NTP can step the clock
  after boot). A 1.5 s long-press "Hold to exit kiosk" sits at the top of `/`, shown only to the Pi's own screen.
  M5 moves it to the SYSTEM panel.
- **Blanking: never while the kiosk runs.** Today nothing blanks (no swayidle; raspi-config get_blanking = 1).
  raspi-config's blanking is a swayidle line in `~/.config/labwc/autostart`, so the launcher stops the user's
  swayidle for its login only, and the plain desktop keeps whatever is set. The (C) has a backlight switch.
- **Installed 2026-09-28 ~16:50**; `--check` afterwards: nothing to change.
- **⏸ Reboot tests (owner, 16:53–17:00): PASSED.** Reboot → kiosk on the 7"; long-press EXIT KIOSK closed it
  (logged 16:54:54 from 127.0.0.1); `gatbox-kiosk off` + reboot → plain desktop; `gatbox-kiosk on` + start → kiosk;
  reboot → kiosk. autotouch stayed off across three reboots (no touch line came back).
- **Ports:** EDID 1024×600 was seen on HDMI-A-2 (morning, with the unmapped-touch tap test: 6–19 px) and on HDMI-A-1
  (kiosk now). A kiosk boot on the other port wasn't tried, but nothing in it names a port.
- **Power under load:** kiosk Chromium up, panel powered from the Pi's USB, 60 s of 4-core busy loops: EXT5V min
  5.11 V (5.16 idle), `get_throttled` 0x0 before and after, peak 61.5 °C, arm at 2.4 GHz. No need for the 27 W PSU.
- The launcher's messages now also go to the journal (`journalctl -t gatbox-kiosk`).
- **SHUT DOWN (added 2026-09-28, owner's request):** "Hold 3 s to shut down" next to EXIT KIOSK, on the Pi's own
  screen only (`POST /kiosk/shutdown` = 403 from the network). The kiosk launcher sees `shutdown_at` change and runs
  `systemctl poweroff` from the desktop session: polkit's `org.freedesktop.login1.power-off` is `implicit active:
  yes` for the active seat0 session, so no new permissions or root service. If poweroff fails, the kiosk comes
  back. The page says to unplug only when the screen is dark and the LED is red.
- **Found in the warehouse log:** the first sample after a dial change can be junk (11:16:27: `726.4 V AC` right
  after mV DC, then 2.77 V, then 7.4 V). M4b's per-mode files should drop or flag the first sample after a change.
### M4 notes
- **The 09-25 fixture vs the spec:** the spec expected ~25 s at ~20.28 V in two bursts and a powered mean of 4.93–4.98 V.
  The file has three single-sample readings over 5.775 V (18.667 / 20.277 / 20.284 V), each at a rail power-on edge
  between mV readings, and consistent with UT61E autorange glitches (see the 09-28 journal). Gameplay 02:16–03:22:47
  is 5.020–5.024 V (mean 5.022). Off: 62 s at the start, 5 s at 02:15:09, and the 03:22:48–03:23:17 switch
  bounce.
- **DECIDED (owner, 2026-09-28):** a lone over-voltage reading next to a range change is "suspect" (listed,
  left out of stats/excursions); the live alarm needs 2+ consecutive readings (a lone one = amber SPIKE), and
  there's an **ALARM ON/OFF** switch (server-side state, default on for rail profiles) for probing around.
- **Report (M4c):** a power cycle runs from the last in-window reading before the rail drops under 0.5 V to the
  first one back in the window (≤3 s of slope each side; bounces merge). The fixture reads: 4 power cycles
  (1m32s), powered 5.009–5.024 V mean 5.020 (100% in the window, also at the GL spec 4.90–5.10), 3 suspect
  over-voltage readings, no excursions. The old report called the two switch-bounce power-downs "excursions of
  11 and 39 samples, worst +20.28 V", which is where the journal's "25 s at 20 V" came from.
- **4d JSON API (2026-09-28):** gatbox-web is now `backend/gatboxweb/` (routes table in `server.py`) behind the same
  `/usr/local/bin/gatbox-web`; every old URL answers as before, except that the phone view and PDF now use each file's
  header window unless `lo`/`hi` are given. Endpoints per the spec, plus `PUT /api/meter/alarm {"on"}` (the ALARM
  ON/OFF switch). Writes need `Content-Type: application/json` (no cross-site form posts) and bodies ≤ 4 KB.
  - **Live:** one thread follows `/run/gatbox/current` across rollovers. It keeps the file's last hour of samples
    (for the chart) and feeds every SSE client from one event log: hello, backlog, sample, session, alarm, mark,
    capture, state, heartbeat; `Last-Event-ID` resumes.
  - **The alarm rule** as decided: over `alarm_hi` (magnitude, only in the profile's own dial modes, never OL) = SPIKE;
    2+ in a row = ALARM. Events are always tracked; ALARM OFF only stops the takeover. Picking another profile turns
    the alarm back on, so an overnight log never inherits a silenced alarm from probing.
  - **New files:** a profile change, or a different machine, while a session is live writes `start-request` (the
    logger starts a new file); re-setting the same machine does nothing; nothing is written while stopped.
  - **Captures:** the live reading only (≤ 3 s old), to `captures/<slug>.csv` (or `unassigned.csv`).
  - **Roster:** critical actions name games by display name, so matching is by name (the longest wins: "Gauntlet"
    doesn't also land on Gauntlet Legends).
  - **Session list:** from `gatbox-rail-report --json --no-plot` (0.15 s a file, cached; the live one reused for 15 s).
- **Spec vs reality (4d):** `vcgencmd` on this Pi 5 opens `/dev/vcio_gencmd` (root:video 0660), not `/dev/vcio`
  (root-only). So the unit adds `SupplementaryGroups=video`, `PrivateDevices=yes`, and binds in only
  `/dev/vcio_gencmd` (tried under `systemd-run --user`: vcgencmd works, and /dev has no ttyUSB, gatbox-dmm or vcio).
  So hard rule 2 is also enforced by the unit: the web service can't see the meter's port.
- **Logger fix found by the API tests:** a mark made < 1 s before a file started was written as `# mark=`, because
  the logger compared whole seconds. It now compares milliseconds (builtins, per mark only; the sample loop is unchanged).
- **Scanner:** no USB ID yet (the EY-H2 hasn't been plugged into this Pi); `/api/devices` says so until M6.
- **After the 4d install (19:32):** `vcgencmd` works in the sandbox (throttle 0x0, EXT5V 5.14 V, cell 3.13 V), but
  `timedatectl` and `nmcli` don't: D-Bus is unreachable from the DynamicUser service (the journal shows no request
  from its uid at all). /api/system now reads NTP from the kernel (adjtimex, timedatectl's own "max error < 16 s"
  rule), Wi-Fi/hotspot from `iw dev`, and the logger/kiosk from /proc, and it names any source that fails in
  `errors`. Also fixed: a log crash on Chromium's idle pre-connects (no request line).
- **Site config, not in the bootstrap:** the home Wi-Fi's static address (09-24, `nmcli connection modify … ipv4.method
  manual …`). It belongs to the network the Pi is on, not to the Pi, and the repo is public.

### M5 notes
- **Dashboard** (`web/dash/`, installed to /usr/local/share/gatbox-web/dash, served at `/dash/`; the kiosk opens it):
  plain HTML/CSS/JS, no framework, no CDN, no browser storage. 1024x600: the METER view never scrolls; tap targets
  ≥ 56 px; a phone gets a stacked layout.
  - **METER:** the reading at arm's length, mode chip, profile chip (the picker), window and where it came from,
    session age.
  - **Banners:** SET DIAL TO, LEADS REVERSED?, HOLD/REL/MAX-MIN, the jack reminder, MOVE THE RED LEAD BACK TO VΩ,
    NO READINGS / SESSION ENDED.
  - **Buttons:** MARK (tap = now; hold = with a label), NEW FILE / START LOGGING, ALARM ON/OFF, CAPTURE (bench
    profiles).
  - **Live chart:** window band, limit line, marks, SPIKE/ALARM dots. Tap = the reading nearest in time; drag =
    pan; pinch or wheel = zoom; LIVE = follow again.
  - **SESSIONS:** the report with the same chart over a past file (`/api/rail/samples`: min/max per bucket, every
    over-limit reading kept) and the report text. PDF/CSV only off the Pi's own screen: the kiosk has no way back
    from a PDF.
  - **MACHINE:** pick from the roster (keypad filter), the merged card, CLEAR.
  - **SYSTEM:** health tiles, logger START/STOP, EXIT KIOSK / SHUT DOWN (Pi screen only).
  - **DEVICES:** DMM chain, T48, scanner (M6), touch; NOT FITTED greyed.
  - **DUMP:** greyed until the T48 is plugged in; the flow itself is M7.
- **Alarm on screen:** a run of 2+ over-limit readings takes the screen (red, latched until ACK, peak kept up to
  date); a lone reading gets an amber SPIKE toast once it's over ("likely an autorange glitch"). ALARM OFF keeps the
  events and only skips the takeover. The 09-25 burst plays back as three SPIKEs and no takeover.
- **Headless Chromium on this Pi:** `--screenshot` of any http page hangs. The net log shows the request stopping
  right after its privacy-mode step, where it needs cookies, whose key Chromium fetches from the desktop keyring over
  D-Bus. `--password-store=basic` fixes it (the kiosk already uses it). `tests/cdp.py` drives Chromium over
  `--remote-debugging-pipe` (stdlib only: there's no websocket module) so the tests can tap, wait and screenshot.
- **Report layout (owner, 2026-09-28: the report's wall of text is "ugly and distracting", but she likes the info):**
  - The phone page (`/s/…`) and SESSIONS now show a verdict (HELD THE WINDOW / LEFT THE WINDOW / OVER-VOLTAGE), stat
    tiles and short tables: over-voltage with suspect/real tags, excursions, power cycles, marks, OL, dial turns,
    gaps. A table shows at most 8 rows, then "+N more".
  - The full text sits collapsed underneath; the PDF keeps it.
  - The session list's old "left the window" tag compared raw min/max, so every power cycle looked like a failure. It
    is now the report's verdict.
- **Found in the screenshots and fixed:**
  - the empty-value dash drew as a triple bar;
  - session rows squashed in the scrolling list;
  - every recent file tagged LIVE;
  - the band stayed after a dial turn;
  - "-5.25--4.75";
  - the first reading of an alarm run stayed amber;
  - mark labels clipped at the right edge;
  - "NO READINGS" flashed while a new file started;
  - disk usage keyed by long paths.

### M6 notes
- **The EY-H2 on this Pi (2026-09-28, read with lsusb and a read-only listener on its event node):**
  - USB `af99:8002` "Totinfo TOT2D PRODUCT HID KBW", a plain USB keyboard (EV_KEY; `/dev/input/event5` at the
    time), sending Enter after each code.
  - Scans decoded right on a US layout: a product barcode (digits), and `GATBOX:MARK` from a small Katasymbol
    label, capitals and colon (Shift) included. It read that label from 4–5 inches.
- **gatbox-scand is stdlib, not python3-evdev as the spec suggests.** The grab is one ioctl (EVIOCGRAB) and an
  event is a 24-byte struct. So there's no extra package, and the daemon is testable before an install; key events
  from a file stand in for the device (GATBOX_SCAN_FAKE).
  - It finds the scanner by USB ID in sysfs (it never opens the other input devices) and re-finds it after
    unplug/replug.
  - A code ends at Enter / keypad Enter / Tab / LF, or 0.5 s of no keys (a scanner set to send no suffix).
  - It posts every code to gatbox-web: `POST /api/scan`, loopback only.
- **gatbox-web decides what a code means,** and stays the only writer:
  - a roster slug (video_games + pinball, not retired; case doesn't matter) sets the machine;
  - a cabinet label printed by the maintenance app carries `<base>/g/<slug>` instead of a bare slug; the slug
    inside it sets the machine the same way (the host is never checked -- it differs by site);
  - `GATBOX:MARK` makes a mark with source `scan`;
  - `GATBOX:NEW` = NEW;
  - anything else shows as UNKNOWN CODE on the dashboard.
- **The unit:** DynamicUser + `input` group, `DevicePolicy=closed` + `DeviceAllow=char-input` (input devices only),
  `IPAddressDeny=any` except localhost. Its state (attached, grabbed, last scan) goes in
  `/run/gatbox-scand/state.json`, which feeds DEVICES.
- **Labels (owner, 2026-09-28):** she has a Katasymbol label maker (phone app: long batches, no CSV import). The
  dashboard's MACHINE → LABEL LIST shows the exact QR text for the two commands and every machine, with COPY (it
  works on plain http). `gatbox-labels` / `/labels.pdf` is the printable fallback: command card + 20 machines a
  page, 33 mm QRs.
- **Not driven from the Pi:** the label maker's Bluetooth protocol isn't documented, and its app does the job.
- **GPIO MARK button: DEFERRED (owner, 2026-09-28: she has a momentary button, but it waits until there's an
  enclosure to mount it in).** Ready for then, read off this Pi with pinctrl:
  - **The pin:** GPIO17 = physical pin 11, with GND on physical pin 9 (the pin next to it, same column: a 2-pin
    Dupont plug fits).
  - **Why it's free:** GPIO17 is unused (input). I²C (2/3) and SPI0 (7–11) are on, so those stay free, as do UART
    (14/15), SPI1 (16–21) and the reserved GPIO3/26.
  - **Software:** gpiozero 2.0.1 + python3-lgpio are installed. gpiozero opens /dev/gpiochip4, a symlink to
    gpiochip0 (the 40-pin header, root:gpio).
  - **Plan:** a small separate service (gpiozero Button, internal pull-up, 50 ms debounce, 2 s hold-off) that posts
    a mark with source `button`. Only the button's two leads touch the header; no external voltage.

### M7 notes
- **The T48 on this Pi (2026-09-28):**
  - It reports firmware 00.1.03 (0x103). minipro 0.7.4 expects 01.1.32 (0x120, `T48_FIRMWARE_STRING` in
    src/t48.h) and warns "Firmware is out of date".
  - The T48 keeps its FPGA algorithms on the programmer, and they're updated with the firmware (minipro man page,
    ALGORITHMS).
  - The owner asked for the update. minipro's own `dump-alg-minipro.bash` pins where the matching file comes from:
    `xgproV1278_Setup.rar` from the Kreeblah/XGecu_Software mirror (official XGecu software), SHA-256
    `cf5dd277…b8eec9`, whose `UpdateT48.dat` is 01.1.32. The download matched that checksum.
  - Pi OS's 7zip can't open RAR (it wrote an empty file), so the bootstrap adds `libarchive-tools` (bsdtar, the
    script's own prerequisite).
  - The firmware file is XGecu's and never goes in the repo.
  - `minipro -F` checks the file's version, size and CRC and asks y/n before switching the T48 to its bootloader.
  - **Updated 2026-09-28 21:38 (owner ran it, socket empty):** `echo y | minipro -F ~/t48-firmware/UpdateT48-01.1.32.dat`
    (the file's SHA-256 `af7394b8…3b4a5c` is next to it, with a provenance note). Before that, minipro checked the file
    with the answer "n": "contains firmware version 00.1.32 (newer)", the same 0x120 it expects (its own print
    format). After: `Found T48 00.1.32 (0x120)`, no out-of-date warning. `minipro -t` with the socket empty: every
    VPP / VCC / GND pin driver and logic pin Good, VPP and VCC overcurrent protection OK, supply 5.03 V.
- **gatbox-dump on the real T48 (2026-09-28 21:44, the SegaSonic EPR-15781C chip, TI 27C020):**
  - `-p 27C020@DIP32` stopped at read 1 with minipro's own words, "Invalid Chip ID: expected 0x8934, got 0x9732
    (TMS27C020@DIP32)", and the suggestion to use `-p TMS27C020@DIP32`.
  - `-p TMS27C020@DIP32`: pin check not supported for this part (noted), two reads identical (262,144 bytes), SHA-1
    `9f524012…` (the same as the M2 dump, so the firmware update changed nothing), MATCH `sonic/epr-15781c.ic18`.
    Archived with its sidecar. 14 s in all.
- **The dashboard flow (why a path unit):**
  - gatbox-web can't see the T48 (private /dev), and it shouldn't: it's the always-on web server. So it only
    validates a request and drops `request.json` in `/var/spool/gatbox-dump` (group gatbox-dump, setgid 2770;
    gatbox-web joins that group).
  - `gatbox-dump.path` (PathExists) starts `gatbox-dump.service`, a oneshot running as the system user
    `gatbox-dump`:
    - it can write only `/srv/gatbox/roms` and the spool;
    - of /dev, only USB device nodes (DevicePolicy=closed + char-usb_device; only the T48's is group plugdev);
    - it talks only to localhost.
  - The job claims the request (rename → running.json) and writes progress and the outcome to `status.json`, which
    gatbox-web relays over SSE ("dump" events).
  - This mirrors the logger's flag-file pattern. systemd gives the job its own identity, sandbox, journal and
    20-minute timeout. A oneshot can't run twice, so it's one dump at a time, and gatbox-web also refuses (409)
    while one is queued or running. A crash in a dump can't take the web server down.
  - Picker: 14 family tiles (data/eproms.json: families only) → the exact names from minipro's own list, which the
    bootstrap writes at install (`minipro -q T48 -l`, regenerated when minipro changes). A name without `@` is the
    DIP package (e.g. `M27C801`).
  - A stop offers the one-tap fix: USE <the part minipro names>, READ ANYWAY (ignore the ID), ARCHIVE ANYWAY
    (blank), I CHECKED (non-JEDEC), TRY AGAIN (reseat).
- **First dashboard dumps (2026-09-29 01:2x–01:4x, the SegaSonic chip), three findings:**
  - **The kiosk kept the old page after the install** (the DUMP tab still said "arrives in M7"). The server now
    reports a fingerprint of the installed dashboard files (`dash_version` in /api/system), and the page reloads
    itself within 10 s when it changes.
  - **A one-tap mis-pick of `TMS27C020@TSOP32`** for the DIP chip: minipro answered "Invalid Chip ID: expected
    0x9732, got 0xFEFF (unknown)" and stopped before reading. The screen offered only READ ANYWAY. Now:
    - the picker lists DIP parts first and the adapter-only packages (TSOP/PLCC/SOP) apart, under an amber
      warning, and a non-DIP pick says so;
    - `gatbox-dump` tells the causes apart: (a) minipro names another part → USE it; (b) a non-DIP pick with an
      unknown ID → the adapter note + USE <the DIP version>; (c) a DIP part with an unknown ID → check the
      seating, and --ignore-id only for a part with no ID.
  - **"MAME couldn't run": `FileNotFoundError`.** Debian's MAME is `/usr/games/mame`, and a systemd service's PATH
    has no /usr/games. gatbox-dump now finds it by its full path. A dump archived without an identification gets
    it (the sidecar only; the .bin is never rewritten) when the same chip is dumped again. A MAME that runs but
    doesn't answer is reported as an error, not a NO MATCH.
  - The dump itself was right: SHA-1 `9f524012…`, the same as the two earlier dumps (the TSOP mis-pick did the chip
    no harm). It was archived under segasonic-the-hedgehog through the DUMP tab's new **FOR <machine>** choice (per
    dump; the logger's machine, DDR at the time, stays as it is).
- **Part names (minipro -q T48 -l, 32,361 entries):** generic names repeat (two `27C010@DIP32` entries), next to
  manufacturer-prefixed ones (AM27C010, M27C1001, TMS27C010…). The M2 dump showed why the exact part matters: generic
  `27C020@DIP32` refused a TI chip, "Invalid Chip ID: expected 0x8934, got 0x9732 (TMS27C020@DIP32)", and it read as
  `TMS27C020@DIP32`. The dump flow surfaces that message and re-selects; it never passes `-y`.

### Owner requests notes (2026-09-29)
- **"There is no way to import a new game/machine."** MACHINE → **+ ADD MACHINE**: name, maker, VIDEO GAME /
  PINBALL, platform (the roster's 44, or NOT SURE = platform + risk `confirm`, the roster's own convention), notes.
  - gatbox-web makes the ID from the name (lower-case, hyphens; apostrophes dropped, & → and, accents folded, `pin-`
    for pinball) and shows it before saving (a dry run), because it's permanent: it's what the QR code holds. A
    name or ID already on the roster (retired ones too) is refused before saving. `unassigned` is reserved.
  - Saved to `/var/lib/gatbox-web/roster-added.json` in the roster's entry format (all 8 fields, the file's order).
    The installed roster file is never written: the bootstrap owns it and the maintenance app is its source.
  - `gatboxlib.profiles.roster()` merges the additions, so the picker, scanner, captures, the DUMP tab's FOR
    machine, and the label sheet (`/labels.pdf` rebuilds when the additions change) all take a new machine at once.
  - EDIT (machines added here only) changes the name, maker, platform or notes; the ID and kind stay.
  - **EXPORT ROSTER**: `GET /roster.json`, the file plus the additions in the file's own layout (2-space indent,
    ASCII escapes), for the maintenance app to import. On the kiosk it shows the address to open on a phone.
  - When a newer roster file (installed by the bootstrap) has the same slug, the file's entry wins and the Pi's copy
    is ignored; a slug the file retires stays off the floor. A damaged additions file is never overwritten (503).
- **"What does capture even do?"** It saved the live reading with a label into the machine's notes, but the only
  place to see them was MACHINE → Captures. Now: **SAVE READING**, the subtitle says which machine it goes to, the
  last three show on one line under the reading, and MACHINE lists "Saved readings".
- The on-screen keypad got a shift key (abc/ABC) and ' & : ! for names. The meter's action buttons now cut long
  subtitles with "…" instead of widening the grid past the screen edge.
- **"All of the MAME files for the games that I have for easy hashing."** No ROM sets are downloaded (copyrighted;
  only piracy sites carry them). Hashing doesn't need them: MAME's driver list carries every chip's name, size,
  CRC32 and SHA-1.
  - `data/gatbox-mame-sets.json` (git-ignored: it's the floor list; the local pre-push hook refuses it by name):
    slug → the MAME **parent** set, `sure` or `check` (+ why), `prefer` (the version shown first), or `set: null` +
    why for machines MAME doesn't have. Built by hand from MAME's own list (name, maker, year, driver): matching by
    name alone put the Joust and Defender *pinballs* on the video games, a Tiger handheld on Batman, and a mahjong
    game on TMNT.
  - `gatbox-mame-roms --build` streams `mame -listxml` (~290 MB of XML) and keeps the mapped parents and all their
    clones (revisions, regions), devices and BIOS machines aside. The bootstrap runs it at install, only when the
    MAME version or the list changed (`--check`), with HOME in a throwaway dir. The real SegaSonic set built this way
    lists epr-15781c.ic18 with the SHA-1 of the owner's dump (tests/test-mame.py checks it).
  - `/api/mame/<slug>` ticks a chip when any archived dump has its SHA-1 (under any machine, `unassigned` too) and
    shows first the version the dumps match best, else `prefer`, else the parent.
  - MACHINE → "ROM chips (MAME)": the version switch, ✓ + the dump's label, size + the EPROM families of that size,
    CRC, SHA-1, board region; hard-disk / CD images listed as "not a T48 job". DUMP → WHICH CHIP?: the machine's
    chips, undumped first; a pick fills the label from the chip's printed name (MAME's name before the board spot)
    and lights the family tiles of its size. The exact part is still picked off the chip (hard rule 6).
  - `data/eproms.json` families carry `bytes` (a whole-chip dump's size) for that.
- **Manuals, "pulled in with their specs", viewable on the dashboard.** Owner's choices: every document the archives
  have (manuals, schematics, parts catalogs, kit sheets, bulletins); rails + the spec sheet; her own PDFs by folder
  and by phone upload. Plus (her addition) actual values from the field next to the manual's.
  - Sources, checked from the Pi: arcade-museum.com (TAMA) direct PDFs; archive.org arcademanual_* items, whose
    `…_text.pdf` is the scan with an OCR text layer (so scans are searchable with no OCR here); Stern's own PDFs;
    arcade.segakore.fr (Sega). `gatbox-manuals fetch` takes https from those hosts only (redirects too), a real PDF
    only (%PDF- + pdfinfo), pins sha256 (`--pin`) and refuses a changed file, writes `<id>.pdf` + `.json` sidecar +
    `.txt` (one page per form feed), one download at a time.
  - `/srv/gatbox/manuals/<slug>/` (tmpfiles, 2775 root:gatbox-manuals; the owner joins the group; gatbox-web joins it
    with ReadWritePaths for uploads only). Never in git: `*.pdf` is ignored and the pre-push guard refuses PDFs and
    `gatbox-manuals.json` (the list: git-ignored like the roster).
  - gatbox-web (`manuals.py`): documents per machine (sidecar titles/kinds, PDFs dropped in by hand as "yours"), the
    PDF itself, a page as a PNG (`pdftoppm`, widths 800/1200/1600/2400, cached in its CacheDirectory, ~1 GB cap),
    search (`pdftotext` text, made on the spot for dropped PDFs), uploads (body = the PDF, `Content-Type:
    application/pdf`, ≤200 MB, never over a file). A file is served only if it's in that machine's folder listing.
  - The spec sheet: rail limits read off a manual page (`{rail, lo, hi, doc, page, quote}`), the rest of the spec
    page (`{what, value, doc, page, quote}`). CONFIRM shows the page and the manual's words; the API confirms only a
    limit on the list, never numbers sent to it. Actual values from the field (typed or the live reading, a note,
    optionally a window of its own) sit beside the manual's, which are never changed. State in gatbox-web's state
    dir: `machine-specs-confirmed.json`, `machine-actuals.json`.
  - `gatboxlib.profiles.machine_specs()` layers them: specs file < confirmed manual limit < the machine's own actual
    window; `resolve()` names the source (`machine:<slug>` or `actual:<slug>`), so the logger's header, the meter and
    the MACHINE card show whose window it is. A change to the current machine's window while logging starts a new
    file (like a profile change). Confirmed specs stay on the Pi: the public repo keeps only the one it had.
  - Dashboard: MANUALS tab (FOR <machine>, like DUMP), the spec sheet table, the documents, ADD PDF on a phone; the
    viewer (page images, PREV/NEXT, swipe, pinch/drag/+−, double tap, page jump, SEARCH, OPEN PDF on a phone).
  - **The list (2026-09-29):** 396 documents for 88 of the 95 machines, picked by hand. Sources:
    - the Internet Archive's arcademanuals collection (4,753 items; the OCR'd `_text.pdf` when the original is an
      image-only scan, 346 of 373);
    - the Arcade Manual Archive's index (2,822 PDFs);
    - Stern's own PDFs (wp.sternpinball.com);
    - the SEGA documents database (SegaSonic 420-6095);
    - pinrepair.com (Bally D&D);
    - PrimeTime Amusements (Pac-Man Battle Royale; Bandai Namco's link is gone).

    Left out: other games, cocktail/conversion variants, older printings and Japanese-only editions.
    - Stand-ins: UMK3 gets the MK3 manual (same Wolf-unit board, MAME midwunit.cpp); NBA Jam TE gets NBA Jam's
      (T-unit); NFL Blitz 2000 gets the 1997 Blitz kit (Seattle). The Sportstation manuals were dropped: those are the
      Vegas board.
    - Two candidates side by side, with a note: Batman (Atari video / Data East pinball), Batman pinball (TDK / The
      Batman 2023), D&D pinball (Bally 1987 / Stern).
    - None found: Darkstalkers, DDR (which mix?), House of the Dead 2 (only on Manualzz/ManualsLib: ADD PDF), The
      Swarm, Retro Raccoons (glitchbit.com has it), Snow Bros 2, Super Ghouls (no arcade board). IPDB refuses
      automated downloads (403), so the regular Addams Family manual is a note pointing there.
  - **Fetch:** 389 of the 396 documents, 1.2 GB, sha256 pinned in the list. Seven are waiting on four Internet
    Archive storage nodes that answer 500; a later `gatbox-manuals fetch` gets them.
  - **Spec sheets:** found with scans of every document's text, then each read on its page.
    - Rail limits (18, on 10 machines):
      - Batman (Atari) +5 ±0.25;
      - California Speed +5 4.90–5.10, +12 11.5–12.5, −5 −4.75..−5.25;
      - Captain America +5 ±5%;
      - Defender +5 4.75–5.25 (power supply recap);
      - Gauntlet Legends +5 4.90–5.10, +12 11.5–12.5, −5, −12 (p.51: the same as the owner's specs file);
      - Hyper Sports +5.0 ±0.1;
      - RoboCop +5 4.90–5.10;
      - Super Pac-Man +5 ±0.2;
      - Tekken 3 +5 ±5% / kit +5% −1%, +12 ±5%;
      - Tetris +5 ±0.25, +12 ±0.5.
    - 52 facts on 42 machines: power, line voltage, fuses, monitor.
    - A setpoint without limits ("adjust the +5V output to 5.4V", Aliens) is a fact, never a window.
    - Each entry was checked by script against its page's text before it went in.

## Bring-up 1: bootstrap run — 2026-09-23

### What ran
1. Read all of `~/Downloads/gatbox-bootstrap.sh` (700 lines, sha256 `25d47335…6bff860`).
   Unmodified copy: `~/gatbox/gatbox-bootstrap.orig.sh`. Payload extracted to `~/gatbox/payload/`.
2. Wi-Fi: I briefly saved a `barcade` client profile with SSID ‹ssid›, then deleted it after
   the user said ‹ssid› was the name for the **hotspot**, not the barcade Wi-Fi. **No barcade profile exists yet**
   (the user doesn't know the barcade credentials yet).
3. `sudo GATBOX_AP_PSK=… bash ~/Downloads/gatbox-bootstrap.sh` exited 0 (full output in `bootstrap.log`).
   `GATBOX_RTC_BATTERY` was not set.
4. After the script: `nmcli connection modify gatbox-ap 802-11-wireless.ssid ‹ssid›` (**renamed back to
   GATBOX on 2026-09-24**, to match the script and the project docs),
   because the script hard-codes the SSID `GATBOX`. Re-running the script with GATBOX_AP_PSK set recreates
   the profile as `GATBOX`, so the rename has to be done again after any re-run.

### Checks
| Item | Result |
|---|---|
| `sigrok-cli -L` | `uni-t-ut61e-ser  UNI-T UT61E (UT-D02 cable)` ✅ (sigrok-cli 0.7.2) |
| config.txt | `[all]` / `usb_max_current_enable=1` appended ✅. Backup is `config.txt.pre-gatbox`. raspi-config also set `dtparam=i2c_arm=on` and `dtparam=spi=on` |
| EEPROM | `PSU_MAX_CURRENT=5000` staged ✅ (`/boot/firmware/pieeprom.upd` + `recovery.bin`). Existing BOOT_UART / BOOT_ORDER=0xf461 / NET_INSTALL_AT_POWER_ON kept |
| gatbox-raillog | enabled + active ✅, "waiting for /dev/gatbox-dmm" |
| udev rule | `/etc/udev/rules.d/99-gatbox-dmm.rules` ✅ (any VID 067b → `/dev/gatbox-dmm`, dialout 0660) |
| groups | dialout plugdev gpio i2c spi video ✅ (these were already present on this fresh image) |
| Hotspot | `gatbox-ap`, SSID ‹ssid› (GATBOX since 09-24), AP mode, autoconnect no; `gatbox-ap-fallback.service` enabled ✅ |
| Installed files | all 9 are byte-identical to the extracted payload ✅ |
| ModemManager / brltty | neither was installed, so nothing was removed |

### Things that were odd or need watching
- **Bootloader version upgrade.** `rpi-eeprom-config --apply` stages the config onto the *newest* image, so the
  reboot also upgrades the bootloader from 2026-01-21 to 2026-05-26 (default channel). The user OK'd this.
  To cancel before the reboot: `sudo rpi-eeprom-update -r`.
- `WARNING: SPI device /dev/spidev10.0 not found` during EEPROM staging is expected: `[pi5] dtoverlay=nospi10`
  disables the direct flash path, so the update applies through recovery.bin at the next boot.
- **5 A setting.** `PSU_MAX_CURRENT=5000` + `usb_max_current_enable=1` tell the Pi its supply is 5 A.
  This is only safe with a real 5 A supply (e.g. the official 27 W). A weaker brick can brown out overnight.
  Check `vcgencmd get_throttled` after long runs.
- **Logger gap: confirmed and fixed in bring-up 2** (see below).
- `gatbox-rail-report` defaults to a 5 V ±5% window. For the AA bench test, use `--lo 1.2 --hi 1.7`.
- **Work orders from the bench (2026-10-06).** MACHINE → *Work orders* → NEW ORDER raises one
  for the machine on the card: type the fault, pick how urgent, say whether the last finished
  trace goes with it. If the hub already has an order open for that machine the card says so
  and offers ATTACH LAST TRACE, so a second measurement lands on the order that exists rather
  than on a duplicate. Both stay available: a different fault is a different order.
  - The Pi only *queues* it. `gatbox-sync` is what reaches the hub, so an order reads **queued**
    until the next run (two minutes), then **sent**. CANCEL works only while it is queued —
    once the hub has it there is no API to take it back.
  - Needs `/etc/gatbox/hub.conf`. Without it nothing syncs and orders simply pile up queued.
  - An item the hub refuses five times is **parked** and stops being offered, with the reason
    on the SYSTEM panel's Hub tile. The usual cause is an order for a machine the hub's roster
    does not have: fix it there, then `sudo GATBOX_SYNC_UNPARK=1 systemctl start gatbox-sync`.
  - Installed on the Pi, tracker side deployed, 2026-10-07. Both bench exits passed on
    hardware that day: a real join from the Wi-Fi card, and an order typed on the 7″ that
    reached the tracker's work queue with its trace attached.
- **Several hubs (Phase 8, built 2026-10-13; installed 2026-10-26).** A second hub is
  `/etc/gatbox/hubs.d/<name>.conf` (HUB_URLS, HUB_TOKEN, HUB_LABEL), beside the original
  `hub.conf`; see `docs/network.md`. With one hub nothing changes. With two, each item goes to
  the hub whose roster has the machine; a machine on no roster is held, one on two is a
  conflict and goes to neither (SYSTEM → Hub routing). PICK MACHINE groups by hub label, a
  customer machine's `model_key` brings its model's manuals, limits and ROM list (its own
  actuals stay its own), and a hub that lists `jobs` gets the JOB card with AS-FOUND /
  AS-LEFT, which becomes the session's `# phase=` line and a new file when it changes.
  - [x] Installed on the Pi 2026-10-26 (owner OK'd the gatbox-sync unit + tmpfiles diff; with #15). The new unit's
        first run, 14:49: conditions met, both credentials loaded, one hub, 0 queued, no conflicts or held
  - [x] ⏸ Exit **passed** 2026-10-26 23:57–23:59 (owner: "The traces go through from gb to the other sites"):
        the second hub added in `hubs.d` (its own device token; health lists `jobs`), rosters 98 and 4 with no
        machine on both. One session each: the customer machine's went only to the second hub, the barcade
        machine's only to the tracker (each hub's sent ledger), and the owner saw each land on its own site
  - [x] The last-line guard (2026-10-28), code + tests: with several hubs, `gatbox-sync` looks again at
        each request just before it goes (a session by its machine, an order by its machine, a tag by
        its order's machine or else its session's) and sends only what is on that hub's roster and no
        other's. Anything else stays on the Pi: BLOCKED in the journal, `blocked` in status.json for
        the SYSTEM tile. Routing should leave it nothing to do; it is there so a routing bug can't put
        one hub's data in the other. One hub: no guard, status.json unchanged. `test-sync.sh` sweeps
        every item both stub hubs received, then forces a leak past routing. sync 115 → 137.
  - [x] Installed (bootstrap: `/usr/local/bin/gatbox-sync` only, no unit or system config); owner, 2026-11-03:
        "Merged and deployed"
- **The 7" box: a readability and touch pass (2026-10-26).** The owner: the on-screen keyboard
  crushed (PICK MACHINE), hard to read and to hit on the touch screen, taps landing above the
  buttons, and a 3D-printed box with a wide bezel coming. Plan and findings:
  `docs/plans/2026-10-26-box-touch-pass.md`. Only the kiosk's own page changes (`html.box`, set at
  127.0.0.1); a phone keeps its layout.
  - [x] Code + tests: bezel margin (20 px sides, 16 top/bottom) on every view, the sheets and the
        manuals viewer; no text under 14 px; toasts at the top that never take a tap; one keyboard,
        a fixed 274 px block always whole and in the same place, field following the cursor;
        pickers as big buttons (≤ 8 choices: no keyboard; more: SEARCH brings the keyboard);
        MACHINE with its actions first and DETAILS / SAVED READINGS / ROM CHIPS / DUMPS behind
        SHOW, and no more jumping to the top on a redraw; no links that strand the kiosk; LABEL
        LIST searchable without a text box; SYSTEM → TOUCH TEST (`/api/touchtest` keeps the runs).
        dash 96 → 125, web api 181 → 185.
  - [x] Installed 2026-10-26 (#17; program files only)
  - [x] Pinch to zoom the whole 7″ page (the owner, 2026-11-16: "the screen needs to be able to pinch and pull to zoom"), **not installed**:
        the kiosk started Chromium with `--disable-pinch`, put there when the graph got its own pinch. It is gone from `gatbox-kiosk-launch`.
        The graph and the manual and photo viewer keep their own pinch (`touch-action:none` on them), so a pinch there zooms them, not the
        page. `test-kiosk.sh`: 33 (it now checks the flag is absent). Takes effect when the kiosk restarts (EXIT KIOSK and log in, or a reboot).
  - [x] The owner: the 7" in use, and TOUCH TEST run on it. Third run 2026-12-07 22:54: (0, −8) px, spread ±5–7 px;
        the offsets still flip between runs, so no calibration. First runs, 2026-10-26 23:42 / 23:43: mean offsets
        (−7, 0) and (+6, +11) px, spread ±6–9 px — the two disagree, so no calibration; re-run once the panel
        is in its box (the viewing angle changes). A steady offset → a libinput calibration
        matrix for the WS170120 (a udev rule: shown first, rule 5); scatter only → nothing more.
- **Disk imaging, phase D2 (branch `disk-imaging`, started 2026-11-03):** the spec is
  `docs/plans/2026-11-02-disk-imaging.md` (the owner's note; §9 decided). Code goes in where it doesn't wait on the
  archive or an unread hardware fact (owner: "code slides in where it makes sense").
  - [ ] Task 0 ⏸ (`docs/plans/2026-11-02-disk-imaging-task0.sh`, read-only): stage 1 now (the dock empty), stage 2 with
        the 4 TB drive, stage 3 with a drive on the dock. The facts go here before code relies on them
    - Read so far (2026-11-06 UTC, an 80 GB donor on the dock, the CF reader empty), all `usb-storage` (no UAS), throttled=0x0,
      no resets, over-current or under-voltage in the kernel log, nothing auto-mounted for the dock's fixed disk:
      - the dock: XinTop XT-U33502 on an Innostor IS611 bridge (USB `1f75:0611`), SuperSpeed 5000M on a USB 3 port;
      - **its INQUIRY names the dock, not the drive** (`vendor=XinTop model=XT-U33502`), so identity from sysfs alone is the
        same for every drive. The drive's own model and serial do pass through, as udev properties (`ID_MODEL`,
        `ID_SERIAL_SHORT`, `ID_BUS=ata`) and the `ata-<model>_<serial>` by-id name, readable without root;
      - the CF reader: Realtek `0bda:0309` ("Generic- Multi-Card"), one LUN, 480M, a placeholder serial that is the
        reader's and not the card's (so it cannot tell cards apart);
      - the donor's reported size is exactly 80,000,000,000 bytes: check native max (`sudo hdparm -N /dev/sdX`) for a
        hidden area (HPA) before trusting any size.
    - Read on the Pi, 2026-11-14 evening, with the 80 GB WD800JD on the dock (the journal carries the clock times):
      - `hdparm -I` works through the dock: LBA and LBA48 user addressable sectors are both 156250000, the same as
        `/sys/block/sdb/size`, so the dock is not cutting the drive short. 156,250,000 sectors is exactly 80,000,000,000
        bytes; the drive's own count, as it reports it, is that (CHS current 16514064, 63 sectors/track, 512 B logical and
        physical, 8192 KB cache, the Host Protected Area feature set supported);
      - **`hdparm -N` hangs the dock.** It sat for about 16 s, the kernel then logged `usb 1-2: reset high-speed USB device`,
        and hdparm printed `The running kernel lacks CONFIG_IDE_TASK_IOCTL support for this device. READ_NATIVE_MAX_ADDRESS_EXT
        failed: Invalid argument`. That is the same pattern as smartd's SMART ENABLE on the first install (two resets), so
        the IS611 answers IDENTIFY and hangs on some other ATA pass-through commands until it is reset. Nothing here sends
        `hdparm -N`, `--dco-identify` or `smartctl` to a drive behind this dock, and the DRIVE INFO button will be IDENTIFY only;
      - so whether the drive hides area above 156,250,000 sectors (an HPA) **cannot be read through this dock**. IDENTIFY gives
        the visible size only. A drive on a direct SATA port, or the LBA count printed on its label, would settle it. It does
        not stop imaging, which reads what the drive shows.
    - Read on the Pi, 2026-11-15 night (the dock on `1-2`, a USB 2-only port; the Pi on its wall supply; `throttled=0x0`, EXT5V
      5.14–5.17 V throughout; kernel, udev and journal recorded):
      - **Two supplies on the card side wedge the dock.** A CF-to-IDE adapter on the IDE ribbon, fed from a USB charger, with the
        dock's barrel plug also in: 1 of 6 power-ups good. The rest: no reconnect at all; connected but not answering
        (`device descriptor read/64, error -110`, `device not accepting address, error -62`, `unable to enumerate USB device`); or
        up with no card (`Media removed`). Without the feed: 2 of 2 good. Feed on, barrel plug out (the bridge on the Pi's USB power,
        the card on its feed): a USB replug brought the card back 5 of 5. The mechanism is not measured; with no feed the adapter's
        light flashes at the dock's switch-on, so the dock puts power onto the adapter through the ribbon.
      - **One supply fixes it (the owner's re-test, 2026-11-16).** The dock has a Molex output that is live only with the barrel plug in.
        With the adapter fed from that Molex alone and the USB charger feed removed, the power-cycle re-test passed. The cycles were not
        counted in what was reported to me. Whether the dock's switch cuts the Molex is not measured.
      - In the stuck state the bridge kept its USB line up with the dock switched off (root hub port status `0x0501`: connect,
        high-speed, not enabled): the dock's switch does not take the bridge down. Pulling the barrel plug, the USB cable and the
        feed cleared it; so did pulling the Pi's power. No reboot needed.
      - The bridge runs on the Pi's USB power alone (barrel plug out; it declares `bMaxPower 500mA`).
      - At attach: the kernel's SCSI scan; `ata_id` IDENTIFY only for a disk the dock reports as fixed; udisks' own IDENTIFY when
        `ID_ATA=1`, answered with empty sense data (an error line, no reset); the desktop's mount for a removable card (the udev
        rule did not cover partitions: see the fix under Task 4's notes). No reset has followed an attach in any boot on record.
      - A CF card on the IDE side: the INQUIRY is the card's own model with its bytes swapped (`ASSMNU G` / `FCA/AT` for
        `SAMSUNG` / `CF/ATA`), there is no serial, and the card is reported removable, so `ata_id` does not run and the identity is
        that INQUIRY. The empty dock is `XinTop XT-U33502` with `Media removed`.
        - **Shown the right way round on the 7″** (built 2026-11-16, approved with the other small items, **not installed**): `driveName()` in `dash.js`, which every
          tile, status line and swap step uses, turns the pairs back **only when the swapped-back vendor is one of a short list of makers**
          (`MAKERS`: SAMSUNG, SANDISK, TRANSCEND, KINGSTON, LEXAR, and a few more); a vendor that is not on the list, and every drive that
          passed its own IDENTIFY (no vendor at all), stays as the bridge said it. Display only: `sameDrive()`, the sidecars, `writes.jsonl` and
          the refusal texts keep the raw strings, so no image or proof changes. DRIVE INFO's card gains a "Reported as" row with the raw name,
          only for a turned-back one. A name whose swapped form is odd in length once its pad is trimmed (`BAC` for `AB C`) is padded back to even first.
          `test-dash.sh`: 337 (was 333): a swapped CF card is named SAMSUNG CF/ATA on its card and its tile, the odd-length one is turned back whole,
          a swapped-looking name from no known maker and the plain drives are left alone, and exactly the two turned-back cards say "Reported as".
          **Not seen on the Pi,** and the list is a list of names I know, not the card's: a card from a maker that is not on it keeps
          its swapped name until the maker is added.
      - `power/level is deprecated` (2026-11-14) was a read: `udevadm info -a` reads every attribute; it prints once per boot.
      - On 2026-11-05/06 the dock ran SuperSpeed on `4-1`; since then it has been on `1-2`: another socket, not a fallback.
      - First WRITE from the 7" on real media, 2026-11-15: a 65 MB card image onto the WD800JD, armed on the screen, read back
        twice, verified, the 79,934,988,288 bytes beyond it untouched.
      - **A RESTORE of the whole 80 GB drive, from the 7", 2026-11-16 (the first real RESTORE; the job's own status timestamps, USB 2, the dock
        and the store on different root hubs):** the image checked against its checksum before the first byte: 32.7 min (40.8 MB/s); the write:
        36.7 min (36.3 MB/s); read-back 1 started 69.4 min in and was at 11.0 GB of 80 after about 5 min (about 33 MB/s). So a WRITE or RESTORE of
        this drive is four passes and about **2.5 hours** (the two read-backs' end is estimated from that speed), and the unit's `TimeoutStartSec=3h` leaves about half an hour of margin: a drive over
        about 100 GB would be stopped by systemd before it finished (the plan sized 3 h for a 40 GB drive and guessed the speed). The job then
        leaves a `running.json` behind (a SIGTERM skips its cleanup), which blocks the DISK tab and every thumbnail until it is removed. Not
        fixed yet: the timeout is a unit change, so it comes to the owner as a diff first. Meanwhile gatbox-browse may make a thumbnail while a
        WRITE is in its read-back (the store is idle then, about 80 of the 150 minutes); every other step and job keeps the rule.
      - **The second RESTORE, 2026-12-08 (the owner's FORMAT and RESTORE test; the Pi's audit, 2026-12-09):** the donor's whole 80 GB
        written and read back twice, done at 23:32 UTC. The drive has its own partitions again (ext4 and swap), WRITES lists the job
        verified, and there were no USB errors. The audit counts the FORMAT as done too; its line (the filesystem, and whether the Pi
        read the new partition table by itself) isn't copied here yet.
    - Still to read: whether the dock's switch cuts its Molex; one `reset high-speed USB device` with `error -71` while a USB cable was
      being replugged (a contact, or the bridge on the Pi's USB power alone being marginal); the bridge on the cabinet's 12 V buck; the
      dock on another port, after the MEGA4 routing.
  - [x] Task 1, the test doubles: a fake sysfs tree, plain files as devices, a fake mount table, `tests/fake-ddrescue`
  - [x] Task 2, `tools/gatbox-disk` (list, read, retry, check, write), not installed: identity from sysfs, the
        refusals, the store's mount and marker guard, READ (one pass, RETRY on bad areas, a second read for flash,
        `<label>_<YYYYmmdd>_<sha1:8>.img`, no duplicates, the archive queue), TARGET CHECK (size, 512-byte sectors, not
        the source, what's on it now), WRITE (fresh check, re-identified, O_EXCL, fsync, two O_DIRECT read-backs,
        `writes.jsonl`). `test-disk.sh`: 53, and each of 11 guards broken on purpose fails at least one of them.
        Still to come once Task 0 shows them: the drive's own serial and CHS, the HDD health line
  - [x] Audit of the write path, 2026-11-05 (before any real drive): the image's own bytes are hashed before the target is touched; what's on the target is read again at write time; the drive is identified again after the O_EXCL claim; an arm must carry a numeric expiry; one read or write at a time (flock in the store); short writes finish; a write-protected target is a stop in words; VERIFY ONLY claims read-only; an empty model can't be "typed". `test-disk.sh` 108, each new check failing against the old tool. Design note §4.3
  - [x] From the owner's bench procedure (2026-11-12), 2026-11-13: "blank" is the first 64 MiB empty, not the first MiB (a raw
        arcade card has no signature and sector 0 can be empty); the check fingerprints those 64 MiB and the write refuses a
        card that changed since, even with `--overwrite`. `test-disk.sh`: 114
  - [x] Identity, 2026-11-14 (stacked on the above): a drive behind the dock is named by its own ATA model and serial from
        udev (`/run/udev/data`, no root), the INQUIRY only as the fallback; "the drive the image came from" is the drive's
        serial, or without one its make, size and first 64 MiB; the image's fingerprint is in the sidecar and on the 7".
        `test-disk.sh`: 128, `test-dash.sh`: 196
  - [x] The four buttons from the owner's bench procedure (rev 1, 2026-11-12), 2026-11-15. None of them writes hardware or
        sends anything new to a drive (hard rule 6 is untouched); the 7" gains the segments SWAP and RECORDS beside READ,
        WRITE and CHECKLIST, and a phone gets DRIVE INFO and the records too:
        - **DRIVE INFO**, a toggle under the drive tiles in READ, WRITE and on a phone: model, serial, firmware, exact size and
          sectors, logical and physical sector size, spin speed, SATA speed, write cache and feature sets, and the dock as the
          bridge. It is what udev kept from the drive's own IDENTIFY when it was plugged in, plus sysfs
          (`gatboxlib.disks.drive_info`), so nothing is asked of the dock: `hdparm -N` hangs it (the Pi, 2026-11-14). A key
          udev did not keep says "not reported"; a drive that passed no IDENTIFY through the bridge shows only the kernel's
          facts and says so. Health (SMART) and the native size (HPA) are not read, and the card says why. `/api/disk` carries
          `info` on each disk. CHS is in IDENTIFY and udev does not keep it, so it is not shown
        - **SWAP**, procedure A7 and B5 with ground rule 7: pick the drive being replaced while it is still on the dock, then
          six steps that tick themselves from the live drive list: the dock goes off (the original leaves the list), pull the
          original and label it ORIGINAL, DO NOT WRITE (a tap), the new one seated (a drive appears), it is not the original
          (STOP when it has the same model and serial: the swap did not take; CHECK when there is no serial to tell by),
          big enough with 512-byte sectors and nothing mounted, and TARGET CHECK, which hands the new drive to WRITE as the
          target. The state lives in the page only (no storage), so a reload starts over
        - **RECORDS**, the procedure's Appendix B (`GET /api/disk/record?image=`): one page per image from its sidecar, the
          store's `writes.jsonl` (every write of the same bytes, newest first, stopped ones with why) and that image's cab
          checklist. A line the deck does not know (notes, the cab ticks not yet made) says "not recorded"; written out, it is a
          blank rule. On a phone, PRINT OR SAVE AS PDF prints only the record, black on white; the 7" has no printer and no button.
          Not in it, because the deck does not record them: the device letter, the two hash passes and times, the write's time and speed
        - **the CF adapter's warning**, procedure §2: +5 V only, red +5 V, black ground, the yellow +12 V never reaches the
          card, meter the plug first, no hot insertion. It shows when CF is chosen on READ or SWAP, and as a question on WRITE
          for any target that does not spin, because the dock cannot tell a CF card from an SSD
        `test-disk.sh`: 141, `test-dash.sh`: 228. Screenshots 23j to 23o and 24b
  - [ ] **The drive browser**: look inside stored images (partitions, folders, photos, PDFs, text) and search them, on the 7" only
        (`docs/plans/2026-11-15-drive-browser.md`, OK'd 2026-11-15 with all seven decisions as recommended).
    - [x] F0 built, 2026-11-15: `sleuthkit` and `python3-pil` in the bootstrap's package list (**the owner reads that diff and runs
          the bootstrap**), and `docs/plans/2026-11-15-drive-browser-f0.py`, read-only, which times a full listing of an image,
          its memory, how fast a file comes out, what the drive holds by kind, SQLite's FTS5 speed and Pillow's thumbnail speed,
          and prints no file name, folder name or label. `test-drive-f0.sh`: 22, on invented ext4, FAT32 and random images; each
          of six breakages of it fails a test.
    - [x] F0's report from the Pi, 2026-11-15, in the note's §3: `fls -r` 200,331 entries in 33.5 s using 19 MB; FTS5 41,000
          rows a second and 76 MB per million files; reading a file out of the image is the slow part (about 6 MB/s on a large file,
          0.2 to 3 s on a small one, three samples), so thumbnails and text extraction are background work and F3 measures first
    - [x] F1 built, 2026-11-15, **not installed**: FILES on the DISK tab (after RECORDS), 7" only. Images, then a volume's type,
          size, used and free, COUNT WHAT'S ON IT (files, folders, photos, documents, other, oldest and newest, commonest
          extensions, counted in the background and cached), folders by inode with NAME, DATE, SIZE and ALL, PHOTOS, DOCUMENTS,
          200 rows a page, a photo or a PDF in the pinch-and-pan viewer, text as text, and an answer in words for a file that
          is too large, too many pixels, damaged, or of a kind with no preview. Nothing is mounted. The service is
          `backend/gatbox-browse` (sleuthkit, Pillow, `pdftoppm`; socket-activated, idle exit, no network) behind six loopback
          GETs `/api/browse/{volumes,ls,stats,info,text,preview}`, refused to a phone. Phone: one line saying FILES is on the Pi's
          screen. A READ for no machine no longer queues for the archive (sidecar `archive: none`).
          `test-browse.sh`: 63 (invented ext4, FAT32 and swap behind DOS tables; every limit; hung tools killed; paths out of the
          store; the daemon over a real socket), `test-bootstrap.sh`: 142 (the units pass `systemd-analyze verify`), `test-disk.sh`: 142,
          `test-dash.sh`: 255, with the whole FILES flow in headless Chromium at 1024x600. Screenshots 25a to 25g (in a test run's folder).
    - [x] F1 install ⏸ **done** (the owner ran the bootstrap from main, 16341a0, at the Pi on 2026-11-15; see "Installed on the Pi" below). It was: (the owner reads this diff first, hard rule 5, then runs the bootstrap): sysusers `u gatbox-browse`;
          `gatbox-browse.socket` and `gatbox-browse.service` (units, in the MANIFEST and `svc`); `gatbox-web.service` gains
          `SupplementaryGroups=gatbox-browse`; `/usr/local/bin/gatbox-browse` and `gatboxlib/browse.py`; `--check` names the new
          socket. Nothing in udev, `/boot` or `/etc/gatbox`. **The unit's sandbox has not run on a real Pi**, only
          `systemd-analyze verify` and the daemon outside systemd. After the install, read-only checks at the Pi:
          `systemd-analyze security gatbox-browse.service`, `systemctl status gatbox-browse.socket`, `ls -ld /run/gatbox-browse`,
          then FILES on the 7": open the 80 GB image, COUNT WHAT'S ON IT, open a folder, a text file and a photo if there is one;
          `journalctl -u gatbox-browse` clean; `/srv/gatbox/disks/_browse` exists (0700, the service's); no USB reset in `dmesg`.
    - [x] F2 built, 2026-11-15, **not installed** (stacked on F1): a name index and search. On FILES → ALL IMAGES each image shows
          NOT INDEXED, QUEUED, INDEXING n, WAITING (for a disk job) or INDEXED n files, and a tap starts, stops or removes it; INDEX ALL
          and STOP INDEXING; SEARCH opens the keypad. Results: path, size, date, image, with kind chips (ALL, PHOTOS, DOCS, OTHER) and year
          chips, and a line saying how many of the store's images were searched. A result opens as from a folder, and SHOW IN FOLDER opens
          its folder on the right page with the row marked. The index is `/srv/gatbox/disks/_browse/browse.sqlite`, disposable. No new
          unit, user or system config; one more library file in the MANIFEST (`gatboxlib/browseindex.py`). `test-browse-index.sh`: 68
          (indexing, search, locate, a stop or a crash leaves nothing, the disk-job pause, a restart, the index deleted, the image moved,
          limits, the service staying up while it works, a phone's 403), `test-dash.sh`: 271. Mutation checks, each fails a test.
          **Not on a real drive yet:** the 80 GB image's 200,331 entries should take about half a minute and about 15 MB of index.
          Read-only check at the Pi after the install: index it from the 7", then `ls -l /srv/gatbox/disks/_browse/`.
    - [x] F3a built, 2026-11-15, **not installed** (stacked on F2): the text readers (`gatboxlib/browsetext.py`: text, HTML, PDF, Word,
          Excel, PowerPoint, OpenDocument, ePub, and the old Office formats through catdoc) and the measurement script
          `docs/plans/2026-11-15-drive-browser-f3.py`. **The bootstrap gains `catdoc`** (apt): `--check` lists it, and the owner reads
          that diff and runs the bootstrap. `test-browse-text.sh`: 33, `test-drive-f3.sh`: 21, `test-bootstrap.sh`: 146; each of 13
          breakages of them fails a test. Not tested here: a real `.doc`, `.xls` or `.ppt` (no tool to make one; catdoc is
          stood in for), so the Pi's report is also the first sight of them.
    - [x] F3's report from the Pi, 2026-11-15, in the note's §3: 744 documents in the 80 GB image; reading one out of the image is about 20 ms
          and extracting its text 3 ms (nothing over 0.26 s in 600 reads); inode order 15% faster against 6% noise; so 10,000 documents
          is about four minutes. The script's first version printed "0.0 h" and tried no PDF by chance; both fixed. **Re-run it** on the
          branch for the big-file rate, the PDFs and the 14 `.pdf` files' extraction time (`git pull`, then the same command; it now takes seconds).
    - [x] F3b built, 2026-11-15, **not installed** (stacked on F3a): the text phase. On FILES → ALL IMAGES each image has a second
          cell: TEXT NOT READ (with the estimate: documents, bytes, about how long), QUEUED, TEXT n of m (and the time left, from the
          running average), WAITING, PARTLY, TEXT READ n of m (and how many could not be). A short job (30 minutes or less) starts on
          its own after the names; a long one waits for a tap. SEARCH has NAMES and INSIDE DOCUMENTS; a result shows a snippet with
          the match marked, and the line under the chips says how many documents were read and why the rest could not be. Same sandbox,
          no new unit or user; the one system change is still `catdoc` (F3a). `test-browse-textindex.sh`: 39 (every kind of document,
          inode order, a disk job, a stop, a restart, names first, a long job, a reader that raises, a read that hangs, the store
          unplugged, removal, no copy left behind), `test-browse-index.sh`: 73, `test-browse-text.sh`: 33, `test-dash.sh`: 275; each of
          16 breakages fails a test (two are equivalent and say so in the PR). **Not on a real drive yet:** after the install, TEXT on the 80
          GB image should read its 744 documents in under a minute; then search a word that is in one of its `.txt` files.
    - [x] F3 re-run on the fixed script, 2026-11-15, in the note's §3: big documents read at 11.2 MB/s, PDFs 7 of 8 read (the eighth has no
          text layer) at a median 26 ms, the whole drive's 744 documents projected at 18 s.
    - [x] F4a built, 2026-11-15, **not installed**: photo thumbnails (`browse.thumb`, `/api/browse/thumb`, a JPEG of at most 192 pixels,
          made once and kept under `/srv/gatbox/disks/_browse/thumbs/`, capped at 2 GB, remembered when a photo cannot be drawn,
          refused with a 409 while a disk job runs); with the PHOTOS filter on, a folder's photos are a grid, and the viewer's
          PREV and NEXT step through the folder's photos with the title following. No new unit, user or system config.
          `test-browse.sh`: 81, `test-dash.sh`: 281. **Not on a real photo drive yet:** the first look at a folder of large photos
          fills in one thumbnail at a time (a read out of the image each), the second is instant.
    - [x] Her answers to the F4 note's six questions, 2026-11-15 ("Fine" to 1, 3, 4, 5 and 6; to 2, "no HEIC photos"): deleted files
          shown with a warning and kept out of search; HEIC skipped (nothing to look at); OCR left for a drive of scans; duplicates from names
          and sizes first and hashing only on a tap; COPY TO THE STORE built, and a write into the store's exports folder is inside hard rule 6's
          intent; no phone, FILES stays on the Pi's own screen. Order: deleted files, possible duplicates, COPY TO THE STORE.
    - [x] F4b built, 2026-11-15, **not installed**: a DELETED toggle on the folder view (`ls(..., deleted=1)`, `/api/browse/ls?deleted=1`). A deleted
          entry is a dashed row or grid cell with a DELETED tag in words; opening one shows "DELETED. Read from space the drive has marked free: it
          may be incomplete, damaged, or another file's data" (above the text, and above each photo in the viewer, following PREV and NEXT).
          An entry whose inode another file now holds (sleuthkit's "deleted-realloc") is NAME ONLY and is never read or drawn. A deleted
          folder can be opened and what is in it is shown as deleted. Deleted entries are never indexed or counted as files.
          Checked on images where files were really deleted (`mdel`, `mdeltree`, `debugfs`): a deleted FAT file reads back byte for byte;
          once something is written over its space it reads back as the new bytes; a cleared ext4 inode lists as empty and says so.
          FAT keeps no first letter for a deleted short name (`a.txt` comes back as `_.txt`) and the row says so. Also fixed: the volume
          label entry on FAT was counted as a file by COUNT WHAT'S ON IT. `test-browse-deleted.sh`: 32. No system config. **Not on a real
          drive yet:** a real NTFS volume and a card from a camera, where recovery is most likely to work.
    - [x] F4c built, 2026-11-15, **not installed**: possible duplicates from the name index alone (`browseindex.duplicates`, `/api/browse/duplicates`;
          DUPLICATES on ALL IMAGES). Files with the same name (capitals ignored) and exactly the same size, across every image whose names are
          indexed, the groups wasting the most space first, with where each copy is (a tap is SHOW IN FOLDER). Nothing is read from an image and
          nothing is hashed, so the screen says "possible": two different files can match, and a copy under another name is not found. Files under 4 KB are left out, and there
          is a minimum-size chooser (4 KB, 1 MB, 10 MB up) and a kind chooser. A comparison that takes over 30 s is stopped in words, and a disk job holds it back.
          Nothing here can delete anything. `test-browse-duplicates.sh`: 32, `test-dash.sh`: 311. No system config, no schema change (no re-index). Hashing the candidates on a tap is
          not built (the note's §5 step 2). Also fixed: a stale answer to an earlier tap could overwrite a newer one in the search and the folder list (the new
          screen showed it as a flaky check); the three now ignore a response a newer request has replaced.
    - [x] COMPARE built, 2026-11-16 (the owner approved "hashing the possible duplicates on a tap"), **not installed**: a COMPARE button on each possible
          duplicate group reads **every copy of that group in full** out of its image (`icat`, the read COPY uses), hashes it (SHA-1) as it goes and says
          what it found: THE SAME FILE (one SHA-1 for all), NOT THE SAME (each row says which set it belongs to, A, B...), or that some copies could not be read
          and nothing is proven for them. `gatboxlib/browsehash.py`, run inside `gatbox-browse` (`/hash`, GET for the state and POST to start, stop or dismiss;
          gatbox-web's `/api/browse/hash`, the Pi's own screen only). **It writes nothing:** no file, no cache, no list; the answer is in the service's memory
          and on the screen. What keeps it small: one group at a time (at most 12 copies, at most 2 GB read in all, held both on the sizes the screen sends and
          on what is actually read, so a wrong size cannot get past it); it stands still while a disk job is queued or running, refuses to start while a copy
          to the store is running, gives up on a read that stalls for 3 minutes, stops when asked, and a file the image will not give up is reported as failed
          while the rest is still compared. The duplicates screen's wording is changed to match ("Nothing is read to list them... COMPARE reads one group's
          copies and checks them"). The bootstrap's manifest gains the module (`browsehash.py`, one line; no unit, user or permission changes: the browser's
          sandbox already allows reading the store and running `icat`). `test-browse-hash.sh`: 28 (new), `test-browse.sh`: 94 (was 88: the route through gatbox-web,
          the extra key dropped, 403 from a phone), `test-bootstrap.sh`: 162 (was 160: the module is in the manifest, and the manifest's own check covers its file), `test-dash.sh`: 339 (was 333: COMPARE's button, its refusal while a disk job is queued, the same-file answer, the 7″ size check, the not-the-same answer with its sets, and OK). **Not seen on the Pi,** and the speed is a guess: about a minute for the 2 GB limit
          at USB 2 speed from the store. The service exits when idle, so an answer is not kept across a restart: the screen keeps what it was told.
    - [x] F4d built, 2026-11-15, **not installed**: COPY TO THE STORE. A file (COPY TO THE STORE in the file view, or COPY in the photo and PDF viewer) or a folder
          (COPY FOLDER) from an image into `/srv/gatbox/disks/_exports/<time>_<image>_<name>/`: a new folder each time, made as `.partial` and renamed when whole,
          so nothing already there is ever overwritten or mixed with. The screen asks first, then shows how far it is, then where it ended up. Every file is read
          out of the image with `icat`, hashed (SHA-1) as it is written, read back from the store and hashed again; a mismatch stops the copy. `_export.json` lists
          every file with its size and SHA-1, the image's SHA-1, the volume, and whether it is a recovery (a deleted file: the question warns, and the list marks it).
          A folder copy takes live files only; links are skipped and listed; names out of an image are made safe and two that collide are kept apart; a file the image
          will not give up is listed as failed and the rest is copied. It checks the free space (keeps 2 GB or 2% free), stands still while a disk job runs and carries
          on after it, stops when asked, and does one copy at a time.
          **It runs inside `gatbox-browse` and not in a new job with its own user (the note's §6 suggested one):** that service is already sandboxed (no network, no
          devices, no capabilities, the store read-only), so the system change is two lines in its unit, which is not installed yet either:
          `ReadWritePaths=-/srv/gatbox/disks/_browse -/srv/gatbox/disks/_exports`, and the same `ExecStartPre` line also makes `_exports` (owner `gatbox-browse`, group
          `gatbox-disk-queue`, mode 2775, so a member of that group, the owner, can delete a copy). No new user, group, spool or unit. If you want it as a separate
          job with its own user after all, say so. Your reading of hard rule 6 (2026-11-15) is recorded in CLAUDE.md, in the rule's own list of decisions.
          `test-browse-copy.sh`: 38, `test-browse.sh`: 87, `test-bootstrap.sh`: 148, `test-dash.sh`: 326. **Not on a real drive yet:** a large folder, and copy speed
          from an image over USB (F3's rates apply: 6 to 11 MB/s for big files). Nothing drains `archive-queue.jsonl` today (checked 2026-11-15): no disk image has left the Pi.
    - [x] Installed on the Pi, 2026-11-15 (the owner, from main 16341a0; the output was pasted into the session). The run changed **10 files, all the
          drive browser's**: `gatbox-browse.service`, `gatbox-browse`, `browse.py`, `browseindex.py`, `browsecopy.py`, gatbox-web's `server.py` and
          `browse.py`, and the dashboard's `index.html`, `dash.css` and `dash.js`. So F1 to F3b were already installed, and nothing else was pending:
          the library, hub-sending and archive-sync files (Phases B, C and D) were already current. The logger was left running (up to date);
          `gatbox-web` and `gatbox-disk.path` restarted; `gatbox-browse.socket` is listening; `/run/gatbox-browse` is `root:root` 0755; `_browse` is
          `gatbox-browse:gatbox-browse` 0700 and `_exports` is `gatbox-browse:gatbox-disk-queue` 2775, as the unit makes them. The service ran under its
          sandbox (the journal shows its requests) and a first COPY TO THE STORE completed, and `systemd-analyze security gatbox-browse.service`
          says **0.8 SAFE**. The service leaves after its 300 s idle, as designed (`Deactivated successfully`). The 80 GB donor drive had been READ
          from the 7″ earlier the same day (the first real READ), and FILES opened its volume, counted it, listed folders and showed a text file.
    - [x] The three `usb 1-2` resets in that `dmesg` are placed (2026-11-15, the owner's `dmesg -T` and `lsusb`): `usb 1-2` is the **XinTop XT-U33502
          dock** (1f75:0611), not the store, and the resets are on the evening of 2026-11-14 (18:29, 18:30 and 18:52 by the Pi's clock), before any of
          today's browsing or copying; none since. That matches the hangs the DISK notes already record that evening (smartd's SMART ENABLE twice, and
          `hdparm -N`), so I take them for those. A recheck after the second bootstrap run showed no new reset.
    - [x] Second bootstrap run on the Pi, 2026-11-15 (main a692799: the duplicate check across the store, the WRITE progress bar and the copy-folder
          fix): **3 files**, `/usr/local/bin/gatbox-disk`, `gatboxlib/browsecopy.py` and the dashboard's `dash.js`; the logger left running;
          `gatbox-web`, `gatbox-disk.path` and `gatbox-browse.socket` restarted. **Checked on the Pi that night:** a new COPY's folder lists with a plain
          `ls -l`, no sudo (`drwxrwsr-x`, group `gatbox-disk-queue`, its files `-rw-rw-r--`, with `_export.json`), and the first WRITE from the 7″ ran (see
          Task 0's 2026-11-15 night notes). **Not yet checked:** a READ of a drive already in the store under another machine (the new
          "already stored under ..." line), and how the WRITE bar's proportions looked on the screen.
    - [x] F4d fix found by that run (2026-11-15): the finished copy's folder was **unreadable to the owner** (`Permission denied`). The unit has
          `RestrictSUIDSGID=yes`, which refuses any chmod that names the setgid bit; the copy asked for `chmod 2775` on each folder it made and
          swallowed the refusal, leaving the folders 0700 (the service's umask is 0077). Outside the sandbox nothing refuses it, so no test saw it.
          Now the folders are made with the umask cleared for that one `mkdir` (0775; the setgid bit and the group come from `_exports`, which is
          2775), and a file whose mode cannot be set stops the copy with a sentence instead of being ignored. `test-browse-copy.sh`: 41, with the
          sandbox's refusal emulated; 3 breakages fail a test (a fourth is equivalent). A copy made before the fix is 0700 and needs `sudo` to read
          or delete, once.
    - [x] **Camera raw photos** (the owner first said the NIKON card's photos were `.nef`, with no thumbnails; **they turned out to be JPG**, and the
          thumbnails' real cause is the next bullet. This stays in as a real gap for a card that does hold raws; the grid keeps only the name of a
          photo it cannot draw). A NEF is a TIFF file, so it was sniffed as a photo and handed to Pillow, which cannot draw the raw data.
          `gatboxlib/rawpreview.py` (stdlib and Pillow, in the bootstrap's manifest) walks the file's TIFF directories (IFD0 and its chain, SubIFDs,
          the EXIF directory, Nikon's PreviewIFD inside the MakerNote) and draws the largest embedded JPEG, or a small uncompressed thumbnail
          when that is all the camera stored; the file's own orientation is applied. It is used when Pillow cannot open the file at all, or when
          the first image is under 640 px (a thumbnail); an ordinary TIFF is left alone and not decoded. `test-browse-raw.sh`: 28, on invented
          NEF-shaped files in both byte orders and through `thumb`, `info` and `preview` on a FAT image; 12 breakages fail a test (a 13th, the cap
          on entries in one directory, only bounds memory and time). **Not tried on a real D100 NEF**: the layout is the TIFF and EXIF one in
          general, and the first look at a card of raws on the Pi is the real test. Installed with the next bootstrap run.
    - [x] **Thumbnails flashed for a frame and left empty boxes** (the owner, 2026-11-16, JPG photos on the NIKON card). The cause is not the
          photos: `GET /api/disk` carries the image store's **free space**, which changes with every thumbnail (and index page) written to the
          store, so the DISK tab's 5 s poll saw "something changed" and redrew the tab, and each redraw made new `<img>` elements: blank for a
          frame (a lazy one, until the browser chose to fetch it). The tests never saw it, because a fake store's free space does not move. Two
          changes in `web/dash/dash.js`: the poll compares the free space in 256 MB steps, and a thumbnail's `<img>` is kept and moved into the
          next draw (`FB_THUMBS`, up to 400), so any other redraw (the copy strip, a count, the DELETED toggle) leaves the pictures alone. One
          that failed (a disk job was running) is asked for again at the next draw. `test-dash.sh`: 333 (was 331): small writes into the store
          over a poll do not redraw the grid, and a redraw that does happen (DELETED) keeps the same elements; each half fails a test on its own
          when reverted. **Not seen on the Pi yet**: the cause is read from the code and reproduced with a store whose free space moves.
    - [x] **Thumbnails still flashing after that, and the reason (the owner's screenshot, 2026-11-16).** The disk spool held a `running.json`
          from an hour earlier and a `status.json` written a minute before the screenshot, so a disk job had been running for an hour, and `_browse/thumbs` **did not exist**: not one
          thumbnail had ever been made. That is by design: `gatboxlib/browse.thumb()` makes none while a disk job runs (imaging has priority) and
          answers 409. The grid then removed the picture box of every refused thumbnail, which is what read as a flash: the dark box appeared and
          collapsed. Now a refused or undrawable thumbnail leaves a box of the same size (`DISK JOB RUNNING`, or `NO PICTURE` when no job is running),
          a line above the grid says that thumbnails wait for the disk job, the pictures already drawn stay, and the boxes are asked for again when the
          job ends (the status change redraws the grid). `test-dash.sh`: 335 (was 333): a job running, the placeholder and the line; the job ends, the
          picture is made and drawn and both go. The job in the spool was seen only as a file listing: whether it is live or left behind by a job that
          died is not known yet (a hard stop, such as a power cut, skips the job's cleanup, and nothing treats an old `running.json` as dead).
  - [x] **RESTORE TO THE ORIGINAL** (the owner, 2026-11-16: "I should be able to put an image back onto the disk I pull it from also
        with an arming button"; built the same day, **not installed**; `docs/plans/2026-11-16-restore-and-format.md`). The refusal "this is the
        drive the image came from" is lifted only by a deliberate RESTORE CHECK (`gatbox-disk check|write --restore`, the 7″'s RESTORE CHECK
        beside TARGET CHECK): another serial, another model or another size is still refused; the image must be a complete read (no unread
        areas, and a card read twice with both matching); the overwrite is **always** acknowledged, even for a blank-looking drive; the same
        5-minute check, 3 s hold, identity re-check and two read-backs; a drive that already holds the image offers VERIFY ONLY; the
        `writes.jsonl` line and the job record say `restore`. `test-disk.sh`: 173 (was 160), `test-dash.sh`: 331 (was 327); 11 breakages
        each fail a test (see the PR). Repo-only: no unit, udev or `/etc` change.
  - [x] **The disk job's time limit, and a job that dies** (found 2026-11-16 from the first real RESTORE of the 80 GB drive: image check 33 min, write
        37 min, read-backs about 40 min each, about 2.5 hours, against `TimeoutStartSec=3h`, which the plan had sized for a 40 GB drive and a guessed
        speed). **System config, shown first (hard rule 5); not installed, and not to be run while a job is running:** `gatbox-disk.service`
        `TimeoutStartSec=3h` becomes `12h` (250 GB at 30 MB/s; a ceiling for a hung dock, not a deadline), and `tmpfiles-gatbox.conf` gets
        `r! /var/spool/gatbox-disk/running.json` (removed at boot only, so a bootstrap run never touches a running job's claim). Code, repo-only:
        the job turns SIGTERM (systemd's limit, `systemctl stop`) into a normal stop: it says so, a write logs itself stopped and partly written, and
        its claim is removed, where it used to die on the spot and leave a `running.json` that the DISK tab, a new request and every thumbnail
        waited on for good; and `GET /api/disk` shows a status that says "running" with no claim behind it (a power cut, a reboot) as stopped and
        stale instead of a progress card for ever. `test-disk.sh`: 176 (was 173), `test-bootstrap.sh`: 162 (was 160, with the tmpfiles line run for
        real against a scratch root: a bootstrap run leaves the claim, a boot removes it and only it); 7 breakages each fail a test (no handler, the claim kept, no partly-written hint, a stale status shown as running, a live claim shown as stale, the `!` dropped, the limit left at 3h). One is not covered: the once-only guard in the handler (a second SIGTERM) has no test, because it is a race to time. The running job's
        own limit cannot be raised (systemd keeps the one it started with): it ends three hours after the job started, and the job was expected to
        finish about half an hour before that.
  - [x] Task 3, the MAME check (built 2026-11-17, **not installed**). `gatboxlib/chd.py`, `gatbox-disk mame -i IMAGE` and `gatbox-disk chd`, the job's
        `mame` op, `GET /api/disk/chd` and `POST /api/disk/mame`, and on the DISK tab a MAME tag on each image, MAME CHECK (the 7" only, an image
        filed under a machine) and a line counting the reference CHDs in the store's `_chd/` folder. Tier 1 only: an image is hashed over a CHD's
        logical size and compared with its Data SHA1 (MATCH); when it differs, `chdman extracthd` writes a scratch copy on the store, the two are
        compared and the scratch copy removed, and the result says how many bytes differ and in how many places (a few: the game wrote to its disk;
        many: another version or damage). It reads the image and the CHD and writes only the image's sidecar and that scratch file: no drive is
        touched. Tier 2 (building a CHD from the image with the drive's own geometry) is not built: the dock never reports a drive's geometry.
        The `chdman info` parser follows chdman 0.289's output (the owner's laptop, 2026-11-16); the Pi's `mame-tools` is the Trixie package, so
        its first real CHD confirms the format. System change: `mame-tools` in the apt list and one MANIFEST line (`gatboxlib/chd.py`).
        `test-disk-mame.sh`: 24, `test-disk.sh`: 189, `test-dash.sh`: 370, `test-bootstrap.sh`: 174; 4 breakages of `chd.py` (never MATCH, scratch copy kept, "written" always, never) each fail `test-disk-mame.sh`.
        **On the Pi:** copy a game's MAME CHD into `/srv/gatbox/disks/_chd/`, open DISK, check the CHD line counts it, then MAME CHECK on that game's image.
  - [x] **NOT ARCADE and FILE UNDER** (the owner, 2026-11-17: "an easy way to set the machine as unclassified or misc for drives not arcade
        related"; built that day, **not installed**). The DISK tab's FOR row has NOT ARCADE beside OTHER MACHINE (one tap; CURRENT goes back), and
        every machine picker on the tab lists NOT ARCADE first. Each stored image has FILE UNDER (the 7" only): a machine, or NOT ARCADE. It is a
        disk job (`op: file`, `gatbox-disk file -i IMAGE -m SLUG|unassigned`) that changes the image's sidecar only (`machine`, `realm`, a `filed`
        line); the image stays in the folder it was read into, so the drive browser's index and thumbnails stay valid. Every READ is now queued for
        the archive, NOT ARCADE ones included (the owner: "everything"), and filing an older image that was kept off the queue queues it. Nothing
        drains the queue yet (`docs/plans/2026-11-17-disk-image-drain.md`). No system config. `test-disk.sh`: 199, `test-dash.sh`: 377; with
        FILE UNDER no longer queueing an old image, `test-disk.sh` fails.
  - [x] **Disk images to the archive, over the home network only** (the owner, 2026-11-17: "only sync at home outside of the tunnel",
        "everything"; `docs/plans/2026-11-17-disk-image-drain.md`; built that day, **not installed**).
        The archive (`archive/gatboxarchive/diskstore.py`): `/api/v1/disks` on the private listener only, for the deck's device token (the tunnel
        answers 404); 8 MiB parts written in place, a background read-back against the SHA-256 before an image counts as stored, a reserve kept
        free (`ARCHIVE_DISK_RESERVE`); off until `ARCHIVE_DISKS` names a folder; nothing deletes a stored image. install.sh makes the folder and adds
        `ReadWritePaths=` for it to the drop-in. The deck: `tools/gatbox-disk-send` + `gatbox-disk-send.service/.timer` (its own user in the
        disk spool's group, the store read-only, every address denied but the archive's one, idle I/O, every 15 minutes after the last run
        ended), reading `ARCHIVE_LAN_URL` from archive.conf (an `http://` private address, or it refuses). The bootstrap writes
        `gatbox-disk-send.service.d/home.conf` with `IPAddressAllow=` that one address (checked private by Python's `ipaddress`, never loopback;
        removed when the line goes), so no address range is typed into the repo. It waits for a disk job, stops between
        parts when one is queued, resumes at the parts the archive has, and keeps its own state, which the DISK tab reads (ARCHIVED, SENDING n %,
        and a line under the images). `test-disk-send.sh`: 25, `test-archive-disks.sh`: 29, `test-archive-install.sh`: 42, `test-bootstrap.sh`: 193,
        `test-dash.sh`: 380; 2026-11-17 after: a progress line every 5 % in its journal (`test-disk-send.sh`: 26), and the bootstrap's
        `--check` under sudo is about the sudo user, not root (`test-bootstrap.sh`: 194). 6 breakages each fail a test (disk calls on the tunnel, no room check, no stop for a disk job, a public address
        allowed, FILE UNDER not queueing; and any address let into the drop-in).
  - [x] Fix from the owner's container (2026-11-17): with `ARCHIVE_DISKS` on a fresh Proxmox mount point (owned by root), the archive
        stopped answering at all, and install.sh still said it was running. install.sh now makes an existing folder the service's (not only
        a missing one) and asks the archive's health before it says "running"; and the server starts without disk images when it can't use
        the folder, the disk calls saying why. `test-archive-disks.sh`: 31.
  - [x] ⏸ Owner, done 2026-11-17: an 800 GB volume of its own for the images (`backup=0`), `ARCHIVE_DISKS` and the private
        listener set, install.sh, the deck's token check (`{"images": []}`), `ARCHIVE_LAN_URL`, the bootstrap; the first send (the donor
        drive's image) began that night. Found on the way: the new mount point was root's, so the archive could not start (fixed by
        hand, and in install.sh by #87). The steps were: the archive side first (`archive/RUNBOOK.md` step 6b: a folder for the images outside `/srv/archive`, `ARCHIVE_DISKS`
        and the private listener in archive.conf, install.sh, the `curl` check from the deck), then `ARCHIVE_LAN_URL` in the deck's
        archive.conf, then the bootstrap (the diff is in the PR: a new user, a unit and its timer, the drop-in from ARCHIVE_LAN_URL, one line in gatbox-web.service).
  - [x] Job mode (`gatbox-disk --job`, as gatbox-dump's) and the units `backend/gatbox-disk.path/.service`, written
        to §5 and **not installed**: not in the MANIFEST until Task 4
  - [x] Task 4 (built 2026-11-14 and **installed on the Pi that day**: the owner ran the bootstrap. Seen again 2026-11-16: the Pi's unit list has
        `gatbox-disk.path` enabled and `gatbox-disk.service`, `systemctl status gatbox-disk.service` showed the job running, and its status file said
        RESTORE). The diff was:
        the user `gatbox-disk` (its own group is the devices' group) and the group `gatbox-disk-queue` (sysusers); the spool
        `/var/spool/gatbox-disk` 2770 and the store's bare mountpoint (tmpfiles; its mode and owner are `-` so a mounted drive's
        root is never reset); `/etc/gatbox/disks.conf` created empty; the udev rule `98-gatbox-disk.rules` (whole disks with
        any USB parent: group `gatbox-disk` 0660 and `UDISKS_IGNORE`; **`SUBSYSTEMS=="usb"`, not `ID_BUS=="usb"`, because the
        dock's SATA drive has `ID_BUS=ata`**); `gatbox-disk.service` + `.path`, `tools/gatbox-disk`; `gddrescue`; gatbox-web
        joins the spool's group; the store's mount unit `srv-gatbox-disks.mount`, written from the UUID in `disks.conf` only
        (mounted when the drive appears, `nodev,nosuid,noexec`, nothing requires it). `mame-tools` waits for Task 3.
        `test-bootstrap.sh`: 109. Checked read-only on the Pi, 2026-11-14 (the owner's local session, from unpacked copies of the
        branches): `/run/udev/data` is world-readable and gives both drives' own model and serial; both have a USB ancestor, so
        the rule matches; `udevadm verify` said **Unknown group 'gatbox-disk'**, because step 5 loaded the rule before step 6
        made the group: the bootstrap now loads udev again after sysusers. Still before the first READ: format the 4 TB drive
  - [x] **FORMAT** (the owner, 2026-11-16: "a drive format through an arming button and a log entry"; built the same day, **not installed**;
        `docs/plans/2026-11-16-restore-and-format.md`). DISK → FORMAT on the 7″, and `gatbox-disk format-check` / `format`: FAT32, exFAT or
        ext4, quick only, one partition, MBR under 2 TiB and GPT above. A disk write under hard rule 6: FORMAT CHECK first (it reads, and
        looks in the store for an image of the drive), the acknowledgement when the drive is not blank, a 3 s hold on the Pi's own screen
        (30 s arm), the drive held with `O_EXCL` and identified again, everything written read back twice, one line in `writes.jsonl`.
        With no image in the store that the drive still starts with, it warns in capitals and offers IMAGE IT FIRST (a warning, not a refusal).
        **No mkfs touches the drive, and the unit does not change:** the job cannot open a partition, so the filesystem is made and
        fsck-checked in a sparse scratch file on the store, then copied through the one exclusive descriptor, the old table zeroed first
        and the new one written last. **System config, one line (hard rule 5):** the bootstrap's package list gains
        `dosfstools exfatprogs e2fsprogs`; all three are on the Pi already (the paste of 2026-11-16), so it installs nothing there.
        Found while building: `mke2fs` on a file leaves its zeroing as holes, which a copy would skip; it is run so that it writes them,
        and the tool refuses ext4 if the journal is not really there. `test-disk-format.sh`: 78 (new), `test-disk.sh`: 182 (was 173: the
        routes and their gates), `test-dash.sh`: 347 (was 333), `test-bootstrap.sh`: 161 (was 160); each of 30 breakages of the tool fails a test.
        **On a real drive: the owner's FORMAT and RESTORE test of 2026-12-08** (the Pi's audit counts it done; its line in WRITES
        isn't copied here yet). Whether the Pi re-reads the partition table by itself after a format is not known: the result says
        what it found, and the 7″ says to switch the dock off and on when it did not.
  - [x] READ shows where it is (2026-11-15, found on the Pi: the 7″ sat at 5% for the whole ddrescue pass and at 80% for the whole
        hash). `gatbox-disk` ticks the status file at most every 5 s: bytes ddrescue has read (`/proc/PID/io`) for a first pass,
        bytes hashed for a hash or a card's second read, as a line under the bar. `test-disk.sh`: 149, `test-dash.sh`: 229. **Not
        done then:** WRITE had the same gap, and the duplicate check did not look across machine folders: both are the next two entries.
  - [x] READ's duplicate check looks at the whole store (2026-11-16, her "Recommended" on the Pi session's finding: it looked only in the
        machine's own folder, so the same drive read under another machine, or under none, was stored twice, 40 GB each). `Read.stored_copy`
        searches every machine folder for the same SHA-1 (only a sidecar with its `.img` inside the store counts; the machine's own folder
        is tried first, so an older store that already holds two copies notes the read on the right one). The existing image **stays where
        it is**: the read is noted on it (`also_read` now records the machine it was for), nothing is moved and nothing is queued, so an
        image first read as `unassigned` and later read for a machine stays unassigned and unqueued (there is no way yet to assign it).
        The job's status carries `stored.machine` and the 7″ says "already stored under unassigned". `test-disk.sh`: 155, `test-dash.sh`: 327;
        each of 7 breakages fails a test. No system config; the tool installs with the bootstrap.
  - [x] EARLIER COPIES on the FILES card (2026-11-16, approved with the other small items), **not installed**: COPY TO THE STORE's status has always carried
        the latest eight copies in the store's `_exports` folder (`recent`), and nothing on the 7″ showed them once the strip was dismissed. A button,
        `EARLIER COPIES (n)`, appears whenever there is at least one, and opens a list, newest first: the item's name, when it finished, how many files and
        how big, its folder under `_exports`, and "N files could not be read" when some failed; a `.partial` folder (a copy that was stopped or cut off) is
        listed as UNFINISHED COPY with a dashed border, saying what is in it is partial. Read only: nothing in the list opens, deletes or moves a copy, and
        it says they are on the store, so the drive goes to another computer to use them. `test-dash.sh`: 338 (was 333: the button with its count, the list with each copy's name, size and folder, the cut-off copy, the 7″ size check, and HIDE).
        **Not seen on the Pi.** The list stops at eight because `recent()` does; older copies are on the store.
  - [x] WRITE shows where it is (2026-11-16, her "Recommended"): the same gap as READ, plus a wrong number. The bar sat at 5% for the whole
        write, the first read-back was drawn at 85% and the second at **100% while it was still reading**. Now the image's own checksum
        pass ticks 1% to 5%, the write 5% to 60% ("12.3 GB of 80.0 GB written to sda"), and the two read-backs share 60% to 97% equally
        ("read-back 1 of 2: ..."); a VERIFY ONLY has no write, so its read-backs share 5% to 97%; 100% only when verified. Ticks are the
        same at most one status write every 5 s as READ's. The 7″'s progress card already shows the detail line for any job, so no screen
        change. `test-disk.sh`: 160 (the whole bar captured in-process, monotonic, with the ranges above); each of 7 breakages fails a test.
        **Not on real media yet:** the bar's proportions are a guess from bytes (a write to an old IDE disk may take longer than its
        read-backs); the first real WRITE shows how far off.
  - [x] The store drive (**done by 2026-11-15**: the 4 TB drive is the image store, mounted at `/srv/gatbox/disks`; READs, a WRITE and a RESTORE
        have used it, and `/etc/gatbox/disks.conf` is in the owner's listing of 2026-11-16). `sudo bash docs/plans/2026-11-02-disk-imaging-store.sh /dev/sdX` ERASES
        the drive it names, makes one GPT ext4 partition (`-m 0`, `largefile4`), puts the marker and the queue group on its
        root and writes its UUID to `/etc/gatbox/disks.conf`; then the bootstrap writes and starts the mount unit. It refuses a
        non-`/dev/sdX` name, anything not behind USB, a mounted drive, anything under 1 TB (the 80 GB donor is not the store), a
        drive with no serial, and a Pi without the `gatbox-disk` user; and asks for the serial and the word ERASE, typed.
        `test-disk-store.sh`: 30, on a stand-in machine (no device is opened); six deliberate breakages of the guards each fail it.
        Read on the Pi (2026-11-14): `lsblk` shows the 4 TB drive's serial, so the script accepts it; its own model is
        `WDC WD40NMZW-11GX6S1` (not the case's "My Passport"); and the desktop had **mounted** its partition (label BATOCERA), so
        the script refuses until it is unmounted. The udev rule as installed on 2026-11-14 does **not** keep the desktop off
        USB media: it sets `UDISKS_IGNORE` on the whole disk only, and udisks reads it per block device. On 2026-11-15 the desktop
        (`pcmanfm --desktop` through gvfs-udisks2-volume-monitor) had udisks mount a CF card's FAT partition on the dock read-write
        each time it appeared (`sda` had `UDISKS_IGNORE=1`, `sda1` had none). A drive the dock reports as fixed (the WD800JD) was
        not mounted; the card, reported removable, was. The fix is a second rule line for partitions that sets only `UDISKS_IGNORE`
        (`98-gatbox-disk.rules`, `test-bootstrap.sh`: 149). **Not installed yet.** After the install, replug a card that is already
        in the dock: the bootstrap's re-trigger reaches whole disks only. Check it on the Pi with
        `udevadm info /dev/sdX1 | grep UDISKS` (it should print `UDISKS_IGNORE=1`) and by plugging a card in: nothing mounts.
  - [x] `hdparm` + `smartmontools` in the bootstrap (2026-11-13), ahead of Task 4, for Task 0's remaining reads. Two side
        effects of installing them are switched off: smartmontools enables **smartd**, which polls every disk (the
        bootstrap disables it; the tool stays), and hdparm's own **udev rule** sets APM `-B254` on each drive as it appears
        (its USB guard matches `pci-*-usb-` paths and a Pi 5's are `platform-xhci-hcd`), masked by an empty
        `/etc/udev/rules.d/85-hdparm.rules`. `test-bootstrap.sh`: 80
  - [x] Bootstrap, 2026-11-15, from the Pi's first install of Task 4 (tests: `test-bootstrap.sh` 124 as a normal user, 122 as root,
        which skips two; each new check fails against its own breakage). **For the owner to read before running it (hard rule 5):**
        - the udev rule's group: step 6 now **restarts `systemd-udevd`** after sysusers made `gatbox-disk` (the reload b601e43
          added did not mend it on the Pi: the group only took after `systemd-udevd` was restarted, and why a reload is not
          enough was not established), then re-applies the rule to drives already plugged in. It also does so on any re-run where a USB disk's
          node is still outside the group, so an install that was cut short mends itself; `--check` says so too
          (`restart    systemd-udevd and re-apply the disk rule: sdb ...`);
        - smartd on a first install: while apt installs smartmontools the bootstrap puts a temporary
          `/usr/sbin/policy-rc.d` in place that refuses (exit 101) to start `smartmontools`/`smartd` and allows every other
          unit, and takes it out again the moment apt returns, failed or not. dpkg's `deb-systemd-invoke` honours it (checked
          against this machine's, not the Pi's). It is skipped if the Pi already has a `policy-rc.d`, and a leftover of the
          bootstrap's own is removed at the start of the next run. The disable step after it stays, for a Pi that already
          has smartd enabled;
        - `--check` without root no longer says "create" for `/etc/gatbox/hubs.d`, `hub.conf` and `archive.conf` (the folder is
          0750 root, so the test failed whether or not they exist): it says once that it could not look and to run it with sudo
  - [x] Task 5, gatbox-web: `/api/disk` (+ images, read, retry, check, write, checklist, checklists, checklist/new),
        SSE `disk`, a write from the Pi's own screen only, after a passing check ≤ 5 min old; one checklist record per
        write. In the MANIFEST (`gatboxweb/disk.py`) and harmless before Task 4: the tab lists the USB drives and says
        IMAGE STORE NOT CONNECTED and that the disk service isn't installed; READ and WRITE are refused
  - [x] Task 6, the DISK tab: READ (source → what it is → machine + label → READ → STORED / BAD AREAS + RETRY),
        WRITE (image → target → TARGET CHECK → OVERWRITE IT for a non-blank drive → HOLD 3 S → VERIFIED), the swap
        checklist, the store's line, the images; a phone sees the state and can tick the checklist (owner, 11-03), but
        has no READ, WRITE or hold. The READ and WRITE screens say to run the Pi from its wall supply, not the cabinet's
        12 V buck (§1 row 10), and the checklist's 5 V line shows the machine's last saved reading with SAVE READING
        (§1 row 9). `test-disk.sh` 93 (108 after the 2026-11-05 audit), `test-dash.sh` 150 (DISK: 23, against `tests/fakedisk.py`; screenshots 23a–23i, 24)
  - [x] Task 7: CLAUDE.md (hard rule 6 as §5 words it, Owned, installed list), a journal entry
- **Phase B, the library on the deck (branch `phase-b-library`, from 2026-11-03):** spec
  `docs/plans/2026-11-03-phase-b-library.md`, approved by the owner (LIBRARY replaces MANUALS on the 7"). Repo-only
  until she says: nothing installed changes.
  - [x] B1, the store: `backend/gatboxlib/library.py` (SQLite, revisions, canonical hashes, compare-and-set, the
        feed and the digest, `model_key`, the confirmed rule) and `docs/contract/library-v1/` (README + vectors).
        `test-library.sh` 59; each of 17 guards broken on purpose fails a test (the 18th is equivalent). The ROM list
        keeps year, maker, regions, BIOS and disks (what the chip list shows), and `bulk` writes many records in one
        transaction
  - [x] B2, the seed: `tools/gatbox-library seed --plan` (read-only; a plan to your home, never git; it flags slugs that
        look like one game, ids it had to change, an http address, a confirmed limit nothing matches), `seed --apply`
        (one transaction; what's there is kept, a deleted record stays deleted, so a second run changes nothing),
        `import --kind manuals|mame-sets|specs FILE` (edits; never confirms or unconfirms a limit), `status`.
        `test-seed.sh` 38 on an invented deck; 19 of 20 guards broken on purpose fail a test (the 20th is equivalent)
  - [x] B3, the readers: once the deck is seeded, `gatboxlib/libview.py` builds today's data shapes (the manuals list,
        the CONFIRMed state, the specs file's limits, mame-roms.json) from the library, and `manuals.py`, `mame.py` and
        `roster.library` read those instead of the files, which stay the fallback for a machine the seed left out. With
        no library file nothing changes. CONFIRM / UNCONFIRM write the library, and gatbox-web keeps `library-specs.json`
        (the confirmed limits, flat) in its state dir: that file replaces the specs-file and confirmed-state layers in
        `profiles.machine_specs`, so the logger never opens SQLite. A damaged export, or no library, falls back to the
        files. Two cabinets seeded as one game share their manuals (files stay in each cabinet's folder), limits and ROM
        list; a retired game's machines read its survivor. The seed now flags a limit confirmed at other numbers than the
        list has (the logger would stop using it). `test-library-web.sh` 31 (the same answers before and after a seed,
        CONFIRM through the library to the logger, an outside change within seconds, the fallbacks, the merge), 21 of 22
        guards broken on purpose fail a test (the 22nd is equivalent); the web-api, manuals, mame, roster, raillog,
        report and sync suites pass unchanged
  - [x] B4, the LIBRARY view (it replaces MANUALS: nav, `#v-library`; the machine-keyed spec sheet and documents are
        inside it). `GET /api/library` (every game with what the library holds and whether it's missing a manual, and
        why), `/api/library/key` (the key a title would get), `POST /api/library/games` (ADD GAME) and `PUT
        /api/library/games/<key>` (EDIT: title, maker, year, notes; compare-and-set on `rev`, the key never changes),
        both the Pi's own screen only (L5). The manuals API takes a game's key as well as a machine's slug, so a game no
        roster machine is has documents and a spec sheet; actual values stay per machine. On the 7": ALL GAMES, MISSING,
        + ADD GAME (title, kind, maker, year, then the permanent key shown before saving), EDIT GAME; a phone reads. With
        no library the tab is each machine's manuals as before and says the library isn't set up. `test-library-web.sh`
        44, `test-dash.sh` 137 (LIBRARY seeded: 11; screenshots 25a–25e, 26); 18 of 21 new guards broken on purpose
        fail a test (two of the three that didn't got tests, the third is equivalent)
  - [x] B7, SYSTEM's Library tile: games and how many are missing a manual, documents on the Pi of those listed,
        limits confirmed of all, ROM images, the size on the Pi (manuals, ROM images, the database) and the room on
        /srv, with LOW (under 2 GB free, or 90% used) in red. It's there before the library is set up too: the manuals'
        size and the room are true either way. `/api/system` carries `library`
  - [x] B6, CHECK and the known-good marks. `GET /api/library/check?image=<machine>/<file>.bin` compares one archived
        dump four ways, each as a word, a level and an explanation: MAME's own answer (MATCH / NO MATCH / NOT
        IDENTIFIED), the game's chips from the library's ROM list (RIGHT CHIP / ANOTHER REVISION / NOT THIS GAME / NOT
        LISTED), her images (KNOWN GOOD / KNOWN BAD / SEEN BEFORE / NEVER SEEN) and this machine's earlier dumps of
        the chip (SAME AS LAST TIME / CHANGED / FIRST DUMP). It reads and sends nothing, and works before the library
        is set up (minus the game's chips and the marks). `POST /api/library/images/<sha256>/mark` sets known good /
        bad / unmarked with a note (the Pi's own screen only). gatbox-web adopts every archived dump into the library
        as a `rom_image` within seconds and never changes one that's there, a mark included; a sidecar missing its size,
        CRC or SHA-1 has them read from the file. On the 7": CHECK ▸ on the DUMP result and list and on each ROM chip
        that has a dump, the marks inside the sheet, and a "ROM images" card on each game in LIBRARY. A phone reads.
        `test-library-web.sh` 64, `test-dash.sh` 143 (screenshots 27a–27c, 28), `test-seed.sh` 40; 16 of 16 guards broken
        on purpose fail a test
  - [x] B5, the title search and linking a machine to a game. `gatbox-mame-roms --titles OUT` writes MAME's own game list
        (set, description, year, maker, parent; no devices, no BIOS sets) once per MAME version, and the bootstrap
        builds it like the chip list (shown in `--check`). `GET /api/library/titles?q=` searches it offline: every word
        must match, the exact title first, parents before clones; each hit carries the key a new game would get and the
        game in the library that already is it. `POST /api/library/games` takes a `mame_set` (noted for a dump to settle);
        `POST /api/library/games/<key>/machines {slug}` links a machine on this Pi's roster to a game (409 if it already
        has another, unless `replace`), and `DELETE .../machines/<slug>` undoes it; both refresh the logger's limits and
        are the Pi's own screen only. On the 7": a machine with no game says so and offers FIND GAME (MAME) (type a
        title, pick the hit, ADD IT AND USE IT); ALL GAMES offers USE IT FOR <machine>; ADD GAME offers it too.
        `test-library-web.sh` 78, `test-dash.sh` 147 (screenshots 29a–29d); 17 of 17 guards broken on purpose fail a
        test. **Not done:** a game added after the seed has its MAME set noted but no chip list until MAME's list is
        built from the library's games too (the chip list is still built from `gatbox-mame-sets.json`): the CHECK says
        "NO CHIP LIST" until then
  - [x] B8, manuals on request: FIND A MANUAL on a game with no manual (the 7" only). It types the game's title into
        the keypad, asks archive.org for texts with every word in their title (most downloaded first), lists the PDFs
        in the item you pick (biggest first), asks what kind it is, and downloads it into the game's folder. gatbox-web
        never goes online: it writes `request.json` to `/var/spool/gatbox-manuals` and a separate job (`gatbox-manuals
        --job`, its own user, the same host rules as `gatbox-manuals fetch`: https from archive.org, a real PDF only)
        answers in `status.json`, which gatbox-web relays to the screen; a finished download becomes the game's
        `document` in the library (hash, pages, bytes) and the game stops being MISSING. One job at a time (409
        otherwise); a request or claim older than 30 minutes, left by a dead job, is cleared. Without the job
        installed there's no spool and every request says so (503); an unseeded deck answers 409. `test-library-web.sh`
        93 (a fake archive.org on loopback and a runner standing in for the path unit), `test-dash.sh` 151 (screenshots
        30a–30d); each guard broken on purpose fails a test. The real archive.org's search and item listing were read
        once to confirm the shapes; no download was made from here. The unit files `backend/gatbox-manuals.path` and
        `.service` are in the repo marked NOT INSTALLED: the bootstrap doesn't touch them yet
  - [x] ⏸ Install diff for FIND A MANUAL: **made 2026-11-16** (the owner: "a find a manual button would be great"), in the bootstrap; **installed the same day,
        on the owner's word** (after the PR merged she reported finding a manual with it; no unit list from after the install is on record).
        She read it in the PR (hard rule 5) and ran the bootstrap. Items 1 to 4 below are exactly what was added (plus the manifest lines for the two
        units, `svc gatbox-manuals.path`, and the `--check` lines for the user, the spool and the enable); item 5 was already in. The Pi's unit list on
        2026-11-16 showed none of it (no `gatbox-manuals.*` unit, no `gatbox-fetch` user), while `library.sqlite` was there, seeded 2026-11-14.
        `test-bootstrap.sh`: 160; 9 breakages of the wiring each fail a test. One review, in this order:
        1. `bootstrap/files/sysusers-gatbox.conf`: `u gatbox-fetch - "GATBOX manuals job" /nonexistent /usr/sbin/nologin`
           and `m gatbox-fetch gatbox-manuals` (the manuals folder is group gatbox-manuals, setgid)
        2. `bootstrap/files/tmpfiles-gatbox.conf`: `d /var/spool/gatbox-manuals 2770 gatbox-fetch gatbox-fetch -` (the
           job's spool) and `d /srv/gatbox/library 2775 root gatbox-manuals -` (the library's folder: SQLite needs the
           directory writable for its -wal and -shm files). **The library's folder is in the bootstrap since 2026-11-05**, with
           `ReadWritePaths=-/srv/gatbox/library` in `gatbox-web.service` (item 3): `seed --apply` on the Pi stopped with
           "Permission denied" because nothing made the folder, and the 7" could not have saved a game either
        3. `gatbox-web.service`: `SupplementaryGroups=gatbox-fetch` and `ReadWritePaths=-/var/spool/gatbox-manuals`
           (it writes a request and reads the answer, nothing else), and `ReadWritePaths=-/srv/gatbox/library`
        4. New units `gatbox-manuals.path` (PathExists the request) and `gatbox-manuals.service` (oneshot as
           `gatbox-fetch`, 20 minute timeout, ProtectSystem=strict, writes only the manuals folder and its spool, no
           devices, no capabilities, AF_INET/INET6/UNIX only). It has no address filter: it must reach the internet,
           and the Pi's DNS path isn't recorded, so which hosts it may fetch from is the tool's own allowlist
        5. The MANIFEST lines already in the bootstrap: `library.py`, `libview.py`, `seed.py`, `libsource.py`,
           `games.py`, `rom_check.py`, `titles.py`, `manual_request.py`, `gatbox-library`, and the title list build
           (`/usr/local/share/gatbox/mame-titles.json`, from `mame -listxml` once per MAME version)
  - [x] The library file's mode, 2026-11-15, from the Pi's journal: gatbox-sync's `PUT /api/library/sync/records` returned HTTP 500
        `attempt to write a readonly database`, and the 7" could not have saved an added game either. `ls -ln` showed
        `library.sqlite` owned by the owner's account, mode **0644**, group 983 (the folder's setgid group), so gatbox-web
        (a different account, in that group) could read it and not write it; the `-wal` and `-shm` gatbox-web made beside it
        copied the 0644. Nothing ever set a mode: the unit gave gatbox-web the group and the folder, the file kept whatever
        umask made it. Two fixes, tests for each (`test-library.sh` 66, `test-bootstrap.sh` 111): `Library` makes its file
        group-writable whatever the umask (`_share`, and a 0644 file its owner opens again is mended), and tmpfiles gets
        `z /srv/gatbox/library/library.sqlite* 0664 - gatbox-manuals -`, which mends the files that exist now when the bootstrap
        next runs (and at each boot). **System config: the owner reads that one line before running the bootstrap (hard rule 5).**
  - [x] Owner: the seed is applied. `library.sqlite` is on the Pi (2,093,056 bytes, written 2026-11-14, in the owner's listing of 2026-11-16), so
        `gatbox-library seed --apply` ran after the install. Ticked from that file, not from memory (the owner, 2026-11-16: "I don't know what
        pause steps I actually ran"); whether the plan was read first is not recorded.
- **Phase D, the archive (branch `phase-d-archive`, stacked on `phase-b-library`, from 2026-11-04):** spec
  `docs/plans/2026-11-04-phase-d-archive.md`, approved by the owner ("OK as written"; it covers the code and the push,
  merging, installing and everything on Proxmox and Cloudflare stay hers). Repo-only: nothing installed on the deck
  changes, and nothing is installed anywhere until she runs `archive/RUNBOOK.md`. D1 to D3 go to her as a unit (with a
  dry run on her real library) before D4 on.
  - [x] D1, the server (`archive/`): stdlib, over the deck's own `gatboxlib/library.py` and a new content-addressed
        file store (`gatboxlib/filestore.py`, resumable 8 MiB parts, one implementation for the archive and the deck's
        loopback calls). `GET /api/v1/library/changes|digest`, `PUT /api/v1/library/records` (up to 100 compare-and-set
        writes), phase C's file calls (begin, parts, finish, read with Range; 400 MB). Tokens `gbx_<id>.<secret>`
        (scrypt-hashed, mode 600) for the deck (device) and one per app (reader: `models=` filter, manuals only, never a
        ROM image, no writes). Two listeners: the tunnel one (localhost) takes people through Cloudflare Access, and the
        private one (optional) takes reader tokens only. The unit is sandboxed (`IPAddressDeny=any`, `ProtectSystem=strict`).
        `archive/install.sh` is idempotent, refuses a data directory that isn't a mount point, and works offline once
        installed. `test-archive.sh` 96, `test-archive-install.sh` 29
  - [x] D2, the pages (phone-first, Synthwave): games and search, a game (documents, rail limits, facts, MAME set and
        ROM list, dumped images and their verdicts), the PDF viewer (page images by `pdftoppm`, cached), upload a PDF,
        add a game (the key shown before saving), edit game / document / fact / limit with the revision the form was
        opened at: a disagreement shows both versions and keeps what was typed. A limit added there arrives unconfirmed
        and CONFIRM stays on the 7". Forms carry an HMAC CSRF field; the CSP allows only the archive's own script, style
        and fonts. `test-archive-pages.sh` 84, `test-archive-layout.sh` 304 (headless Chromium: no sideways scroll at 195,
        320, 390, 768 and 1280 px, every control at least 44 px, no CSP violation, the pinned fonts load, a visible focus
        ring); screenshots of every page at every width were read
  - [x] Cloudflare facts read from its documentation on 2026-11-04 (the RUNBOOK uses them): Access sends its token in
        `Cf-Access-Jwt-Assertion` and the docs name **no** `Cf-Access-Authenticated-User-Email` header, so the archive
        reads the JWT's `email` claim (unverified: only the tunnel can reach that port, which the RUNBOOK makes a rule); a
        service token's JWT has no email; a service token is sent as `CF-Access-Client-Id` / `CF-Access-Client-Secret`,
        expires on the duration chosen and must be refreshed; create the Access application before the tunnel route
  - [x] D3, the deck's two-way sync (built 2026-11-04, not installed). `gatboxlib/libsync.py` is the merge: per record the
        deck's, the archive's and the last agreed state decide push, pull, agreed or CONFLICT (both changed it, an edit against
        a removal, two versions with no history): a conflict writes nothing on either side and is kept, with both versions
        and what they started from, in `state/library/conflicts.json` for the 7". Every write is a compare-and-set against
        the revision the run saw, so a record that moved meanwhile is judged again next run and never forced; a refused
        write stays pending. State thrown away, a rebuilt deck or an archive restored from an older backup (a library's
        `head` going down) means "compare both from the start": identical records agree, differing ones are conflicts.
        `gatbox-sync` runs it after the hubs when `/etc/gatbox/archive.conf` has an address and a device token (and the
        Cloudflare service token pair); with none, nothing changes. `GATBOX_SYNC_DRYRUN=1` prints the plan and writes
        nothing. The archive refusing the token (revoked, or the Access service token expired) is exit 1; out of reach is
        not. Manuals go both ways by their SHA-256 in 8 MiB parts, resumable: gatbox-web's new loopback-only
        `/api/library/sync/*` (`gatboxweb/libsync_api.py`) is the sync's only door into the deck, so the sync never writes
        `/srv/gatbox/manuals` and never opens the library. A manual that comes down is placed in its game's folder with the
        sidecar an upload makes and never over a file that's there. A limit the partner changed arrives unconfirmed and the
        logger's export drops it at once. `status.json` has a `library` block (pending, conflicts, `identical` by a
        revision-free content digest). `test-libsync.sh` 48, `test-sync-library.sh` 39 (real archive, real gatbox-web,
        real gatbox-sync), `test-library.sh` 61, `test-sync.sh` 137 unchanged; 22 of 22 guards broken on purpose fail a test (four first went uncaught and got tests)
  - [x] **A hub's machine can be given its game on the Pi; the game page lists its drive images** (the owner, 2026-11-16, on the 7″: FIND GAME
        (MAME) for her hub's Time Crisis 2 found Time Crisis II "already in the library", and USE IT FOR refused it: "isn't a machine on this Pi's
        roster (a hub's machine is linked in its app)", so the game never opened; and "No disk image." on California Speed's page). Built, **not
        installed**: `POST /api/library/games/<key>/machines` now takes a machine a hub lists too. The link is the deck's own (the library's
        `slug_keys`, which never leave the Pi): the hub is not told, and for that machine it wins over any model the hub names. The game lists
        a hub's machine by its name. The game page gains **Drive images**: every image in the store read for one of the game's machines,
        or "the image store isn't plugged in"; on the Pi's own screen a tap opens it in DISK → FILES. `test-library-web.sh`: 127 (was 121),
        `test-dash.sh`: 366 (was 364), `test-web-api.sh`: 185.
  - [x] Owner: the D3 install diff is **installed**: `/etc/gatbox/archive.conf` is on the Pi (the owner's `sudo ls /etc/gatbox`, 2026-11-16:
        `archive.conf  disks.conf  hub.conf  hubs.d`), and only this diff's tmpfiles line creates that file, so a bootstrap run has applied it;
        `gatbox-sync.timer` is enabled in the same day's unit list. The diff was (system config, rule 5). In `bootstrap/gatbox-bootstrap.sh`'s
        MANIFEST: `gatboxlib/filestore.py`, `gatboxlib/libsync.py`, `gatboxweb/libsync_api.py` (gatbox-web restarts when it
        installs them). In `bootstrap/files/tmpfiles-gatbox.conf`: `f /etc/gatbox/archive.conf 0600 root root -` (empty, like
        hub.conf, because a missing credential file fails the unit). In `backend/gatbox-sync.service`:
        `ConditionFileNotEmpty=|/etc/gatbox/archive.conf` (the job also runs when only an archive is set up) and
        `LoadCredential=archive:/etc/gatbox/archive.conf`. `bash bootstrap/gatbox-bootstrap.sh --check` lists exactly these
  - [x] Owner: run `archive/RUNBOOK.md`. **Done:** `/etc/gatbox/archive.conf` is not empty (the owner's
        `sudo test -s /etc/gatbox/archive.conf`, 2026-11-16: SET). Only the owner puts the archive's address and tokens there, so an
        archive is set up and the deck syncs with it. Whether the last sync succeeded is on the 7″'s SYSTEM tile, not checked here.
  - [x] D4, on the 7" and the rest of the deck's side (built 2026-11-04, not installed). **LIBRARY → CONFLICTS**: each conflict
        the sync kept (`state/library/conflicts.json`) as BEFORE / THIS DECK / THE ARCHIVE, the fields that differ lit and each
        side's change named in words too (CHANGED), a removal said as one (THE ARCHIVE REMOVED IT), the deck side as the library
        holds it now. KEEP THIS DECK'S / KEEP THE ARCHIVE'S, and for a game EDIT THIS DECK'S (maker, title, year, notes) first.
        A choice is a note (`library-resolutions.json`, the Pi's own screen only) that the sync reads over loopback and applies
        on its next run **only if both sides still hold the states she was shown**; it is judged on that run's own plan, so a
        game she just EDITed is judged as edited. A **CONFLICT** badge sits on the game's header, in ALL GAMES and in the bar
        (CONFLICTS (n)). **SYSTEM's Library tile** gains the archive's half: how the last sync went (the token being refused is
        said as "a person has to act"), edits waiting to go up, files to send and fetch, conflicts, and whether the two
        libraries are identical. **Every dump image** is now a `rom_image` record (B6 already) and a file to send: the sync
        uploads each by SHA-256 beside the manuals; they only go up, and an app's reader token is told there is no such file.
        **ROM lists for games added after the seed**: gatbox-web asks (a spool request, one at a time, a set not asked again
        within a day) and `gatbox-mame-roms --job` answers from MAME's driver list, hashes only, no network; gatbox-web makes
        the game's `rom_list` (create-only). `test-library-web.sh` 121, `test-libsync.sh` 50, `test-sync-library.sh` 42,
        `test-mame.sh` 37, `test-dash.sh` 164 (needs matplotlib: run here in a venv; screenshots 31a-31f, 32a-32b); 15 of 15 guards broken on purpose fail a test (one first went uncaught and got a stricter test)
  - [x] ⏸ Owner: the D4 install diff (installed with the bootstrap, 2026-11-17). **Wired into the bootstrap 2026-11-16** (the owner: "wire in the ROM-list job"), not installed:
        read the PR, then run the bootstrap. Items 1 to 4 below are now in it, plus the manifest lines for the two units,
        `svc gatbox-mame-roms.path`, and the `--check` lines for the group, the spool and the enable; the units lost their NOT INSTALLED
        header. `test-bootstrap.sh`: 172. Before that the unit list on the Pi had no `gatbox-mame-roms` unit. 1.
        `bootstrap/files/sysusers-gatbox.conf`: `g gatbox-mame -` (the chip-list spool's group). 2. `bootstrap/files/tmpfiles-gatbox.conf`:
        `d /var/spool/gatbox-mame 2770 root gatbox-mame -`. 3. `gatbox-web.service`: `SupplementaryGroups=gatbox-mame` and
        `ReadWritePaths=-/var/spool/gatbox-mame` (it writes a request and reads the answer, nothing else). 4. New units
        `gatbox-mame-roms.path` (PathExists the request) and `gatbox-mame-roms.service` (oneshot, DynamicUser, writes only its
        spool, no network, no devices, no capabilities, 20 minute timeout). 5. MANIFEST lines already made in the bootstrap:
        `libconflicts.py`, `mame_request.py` (gatbox-web imports them, so they must install with it). Until 1 to 4 are in, a
        game added after the seed simply has no chip list (SYSTEM says how many, and that the job isn't installed), as before
  - [x] D5 to D7, the apps' side (built 2026-11-04, nothing installed or deployed; each app on its own branch, stacked on its phase C
        branch). **The contract:** `docs/contract/library-v1/read/` (README, an example of every request and answer, `manual.pdf`,
        CHECKSUMS), vendored byte-identical into cabcrawl and the Tech Tracker at `contract/library-v1/` with a checksum test and a
        sibling-checkout drift test in each. `test-archive-read.py` (19) makes the real archive reproduce every example. **cabcrawl**
        (`phase-d-library`): `Game.model_key` + `library_record` / `library_state` (Alembic, registered in `check_schema.py`),
        `scripts/pull_library.py` on a ten-minute timer with a reader token (`models=` its own keys, replace, tombstones, a retired game
        followed, PDFs in 8 MiB parts that resume, a restored archive re-read from 0), the machine page's "Manual and limits", a Library
        page for any signed-in role, `scripts/link_model_keys.py` (from the seed plan; dry run first), and the roster carries each
        machine's key. **Tech Tracker** (`phase/13-library`): the same on PostgreSQL (migration 0027 with `grant_app()` and the
        expected grants, one-row `library_state`), PDFs in its file store, the asset page's section with "Edit it in the library" for
        owners and techs. Tests: cabcrawl 69 library tests (whole suite 2027 passed, 1 skipped, 1 failed), Tech Tracker 57 (606 passed, 6 skipped, 1 failed); the one failure in each is the sibling-checkout contract diff;
        every guard broken on purpose fails a test (two in the Tech Tracker cannot change behaviour). The example manual ships as
        `examples/manual.pdf.b64`, because the repositories refuse a `.pdf`; the pull never follows a redirect with the token
  - [x] ⏸ Owner, per app (done by 2026-12-22, the owner's word, 2026-12-22; read the two unit files first): mint a reader token at the archive
        (`gatbox-archive token add NAME --role reader`), put the archive's address and the token in the app's environment
        (`LIBRARY_ARCHIVE_URL`, `LIBRARY_ARCHIVE_TOKEN`, and the Access service token pair through the tunnel), deploy the release
        (cabcrawl's migration adds `game.model_key` and two tables; the Tech Tracker's 0027 adds two), install the timer
        (cabcrawl: `deploy/RUNBOOK.md`, "the game library"; Tech Tracker: `deploy/RUNBOOK.md` §12), then link the machines
        (cabcrawl: `link_model_keys.py` with the seed plan; the Tech Tracker's assets already carry `model_key`)
- **The integration plan, phase A (2026-10-28):** `docs/superpowers/specs/2026-10-28-gatbox-integration-plan.md`,
  approved by the owner. Repo-only on this side (nothing installed changes except the guard above).
  - [x] Contract v1 is GATBOX's now: the README takes the hub's 10-26 additions and writes down the Phase 8 extras
        and the five order priorities; the roster example carries `model_key`; `docs/contract/checksums.sh`
        checks and regenerates CHECKSUMS; `test-contract.sh` compares each sibling hub checkout's copy. 15 → 20.
  - [x] One set of agent rules for the three repos, `docs/agents/RULES.md` (vendored into the hubs;
        `test-rules.sh`), and CLAUDE.md points at it.
  - [x] One privacy check: `scripts/privacy_check.sh` and `.githooks/pre-push`, byte-identical in all three; this
        repo's own paths in `.githooks/privacy.conf`. New here: emails are checked, a missing patterns file refuses
        the push, and a refusal never prints the pattern. `test-hooks.sh` 17 → 24.
  - [x] ⏸ Owner: merge the three PRs together (merged 2026-11-02: #19 here, cabcrawl #41, the tech tracker #27)
  - [x] antislop (2026-11-03): a pinned copy of the anti-slop skills (UI, copy, accessibility, mobile layout, code
        comments) in `.claude/skills/`, in all three repos (`docs/antislop/PROVENANCE.md`: the upstream commit,
        and the two changes: no `allowed-tools`, no MCP server). `DESIGN.md` is the owner's direction: the deck's
        Synthwave is deliberate. RULES.md §5: the mode is during. `test-antislop.sh` (12).
- **Phase C, dumps and burns go to their world (branches `phase-c-roms` here and in cabcrawl, `phase/12-roms` in the
  Tech Tracker, from 2026-11-03):** spec `docs/plans/2026-11-03-phase-c-roms.md` (its "As built" says where the build
  differs), approved by the owner ("OK as written"). Repo-only: nothing installed changes, and **until a hub lists
  `roms` in its health the deck sends nothing new**: deploy the two apps first, then run the bootstrap here.
  - [x] C1, the contract: capability `roms`, the files calls (begin, 8 MiB parts, finish, read; 32 MiB a file), `rom_dump`
        and `burn` with their uid rules, and a read-back of a machine's dumps and burns. Ten new examples (a 32-byte
        invented image as hex), `CHECKSUMS`, and the same vendored copy in both apps. `test-contract.sh` 28 (the uids
        and hashes are reproduced from the examples; each check broken on purpose six ways fails)
  - [x] C2, the Tech Tracker (PostgreSQL): `rom_file`, `rom_dump`, `rom_burn` (migration 0026, grants SELECT and
        INSERT only, not audited), the files calls over its content-addressed store, both items with every refusal, the
        asset and job pages, login-only downloads, the read-back. `tests/test_roms.py` 35, and the three tests that
        named the old head, health or the audited list updated
  - [x] C3, cabcrawl (SQLite, and the migration round trip): `rom_file`, `rom_dump`, `rom_burn` (`e5f6a7b8c9d0`, in
        `scripts/check_schema.py`), images in `uploads/rom_files/` (no unit edit, already in the uploads backup), health
        with `app` and `capabilities`, the machine and order pages, operator-and-up downloads, the device allow-list
        honoured on every call. `tests/test_roms.py` 37
  - [x] C4, sending: gatbox-web's loopback-only `/api/sync/dumps`, `/api/sync/burns`, `/api/sync/image` (a request
        from 127.0.0.2 is 403); gatbox-sync uploads the image and then posts the item to the hub whose roster has the
        machine (the same routing and `guard()` as a session), resumes a cut-off upload, parks a refusal, holds a dump
        with no machine, an image over 32 MiB and a file that no longer matches its sidecar. Per-hub `roms.json` and one
        `roms-status.json`. `test-sync-roms.sh` 32, `test-romsync.sh` 54, `test-sync.sh` 137 unchanged
  - [x] C5, the 7": SENT TO <hub>, WAITING, HELD or REFUSED (with the reason) beside each dump and burn on MACHINE, a
        Burns list there, and a count on SYSTEM's hub tile (screenshot `14b`, `19`)
  - [x] C6, FOR ORDER on DUMP and BURN: the machine's one open order preselected (a tap clears it, several are a pick),
        refused by gatbox-web unless it's open for the machine as of the last sync; it reaches the sidecar and the
        burn line. A chip read again is "already archived" and can't be linked to a new order: the result says so.
        `test-dump.sh` 72, `test-dash.sh` 132
  - [x] C7, the read-back: built with C2 and C3, one route each way in both apps (`GET /machines/<slug>/dumps`,
        `GET /files/<sha256>` with Range). The deck's side of a rebuild is D's
  - [x] ⏸ Owner (done by 2026-12-22, the owner's word, 2026-12-22): merge the apps (each deploy runs its migration: three tables), then this repo and the bootstrap's usual
        run (one new MANIFEST line, `romsync.py`; no unit, udev or `/etc` change). Then a real dump: the 7" should go
        from WAITING to SENT TO <hub> within two minutes
- In a cabinet with no known Wi-Fi, the hotspot comes up ~90 s after boot: join **GATBOX**,
  Pi at `10.42.0.1` / `gatbox.local`. Since 2026-10-05 it also drops again by itself when a
  saved network comes back into range, and there are three ways to join a new one — see
  `docs/network.md`. (This used to say 60 s and "reboot near known Wi-Fi to go back".)

## Bring-up 2: bench test — 2026-09-23

### Checklist
- [x] EEPROM `PSU_MAX_CURRENT=5000`, bootloader 2026/05/26 (read with `vcgencmd bootloader_config` / `bootloader_version`: no sudo needed)
- [x] `vcgencmd get_throttled` = `0x0` (still `0x0` after the bench test)
- [x] `id` (dialout ✅), `hostname` gatbox
- [x] `gatbox-raillog` active; NTP synced 30 s after boot
- [x] (a) PL-2303 → `067b:23a3` (PL2303 HXN), `/dev/gatbox-dmm → ttyUSB0`
- [x] (b) AA reads **1.611 V DC**, CSV growing at 2.0 S/s, `gatbox-status` all green, ACT LED blinking. *Needed fix 1*
- [x] (c) head off → "no reading for 5 s; ending session" → head on → new file within ~6 s. *Needed fix 2*
- [x] (d) `gatbox-rail-report --lo 1.2 --hi 1.7`: plateau + both excursions correct, plot OK. *Needed fix 3*
- [x] "GATBOX Rail Monitor" under Accessories opens the live status (user checked)

### Fixes (copies in `~/gatbox`, installed to `/usr/local/bin` by the user with sudo)
1. **`gatbox-raillog`: `--continuous` → `--samples 1000000000`.** sigrok-cli in `--continuous` mode prints
   "Press any key to stop acquisition" and watches stdin. Under systemd stdin is /dev/null, so it stopped
   immediately after SR_DF_HEADER. No readings were ever logged, and the only error was the harmless
   `g_atomic_ref_count_dec` assertion on exit. 1e9 samples at ~2/s is ~15 years.
2. **`gatbox-raillog`: `read -t 5` in `session()`.** With the D02 head off, sigrok keeps the port open and goes
   quiet, so the old loop blocked and later resumed in the same file (a 20.5 s gap hidden inside one session).
   Now 5 s of silence ends the session and kills that sigrok; the main loop retries and starts a new file.
   (The exit status is caught from `read` itself, because a `while` loop's status comes from its body.)
3. **`gatbox-rail-report`: honour the unit column.** The meter autoranges to its mV range near 0 V, and the
   report treated `-1,mV` as −1 V. It now scales mV/µV to V. A dead rail logging e.g. 150 mV would
   previously have been reported as 150 V.

`~/gatbox/gatbox-bootstrap.sh` = the original script with fixes 1–3 spliced into its heredocs (bash -n OK),
plus the mode-aware gatbox-rail-report (2026-09-24, see "Remote viewing"), plus gatbox-web + its unit + font fetch
(2026-09-24, `curl` added to the packages). Use it instead of the `.orig`/Downloads copy for any re-run; the heredocs
for the other 7 files are unchanged. **Upload it to the project** in place of `claude/gatbox-bootstrap.sh`.
The installed raillog and rail-report now differ from `payload/` on purpose.

### Meter notes (original UT61E)
- There is **no RS232 button** on this model: the serial output is always on (the "hold REL 2 s" instruction in
  the UT61 manual applies to other models in the series). A quick REL/Δ press zeroes the display, so leave it off.
- The UT-D02 head slides into the slot on the **top edge** of the meter.
- Phone selfie camera at the top slot shows the IR LED flickering if the meter is sending.
- In the first tries, raw reads got 0 bytes until the D02's 9-pin end / head was reseated. If it's ever silent
  again, reseat both ends before suspecting anything else.

### Open items
- ~~A **Hauppauge** USB device (3-1.2) appeared/re-enumerated during the bench test~~ Closed 2026-11-17: the owner's capture
  card, plugged in once, not part of this project. Nothing in the repo refers to it (the Pi's audit checked).
- No barcade Wi-Fi profile yet → the GATBOX hotspot is how to reach the box in the cabinet.
- No RTC battery → timestamps depend on NTP. Offline, the file header says `clock=` accordingly.
- The 5 A settings assume a real 5 A supply (see above).

### Remote viewing (added 2026-09-23, after the bench test)
- `gatbox-web` (`/usr/local/bin`, source `~/gatbox/gatbox-web`) + `gatbox-web.service` (enabled). Stdlib Python on
  port 80, DynamicUser, read-only access to `/var/log/gatbox`, plot/PDF cache in `/var/cache/gatbox-web`.
- Pages: sessions list with live reading + in/left-window tag (refresh 30 s); per session the report + plot,
  a From/To range (Pi wall-clock) and "PDF of this view" (letter size, header + plot + report, multi-page).
  CSV download. The analysis is `gatbox-rail-report`, so the numbers match the CLI.
- Tested: phone on home Wi-Fi (http://<home-lan-ip>) ✅, **hotspot** (then named ‹ssid›) brought up by hand with
  `nmcli con up gatbox-ap`, phone got 10.42.0.198 and loaded http://10.42.0.1 ✅, PDF open + share on phone ✅,
  fake 8 h / 144-dip log → 3-page PDF in 3 s ✅.
- In `gatbox-bootstrap.sh` since 2026-09-24 (payload heredocs + `systemctl enable`); before that it was hand-installed.
- Limits: a range stays inside one session file; the plot is dark-themed in the PDF too.
- **Meter mode shown (2026-09-24).** Taken from the CSV unit + flags columns: DC/AC voltage, DC/AC current,
  resistance, continuity (closed/open), diode, capacitance, frequency, duty cycle. It appears on the live card, per
  session (min/max per mode, in that mode's unit) and in the PDF header. HOLD / REL / MAX-MIN are shown in red. The
  window tag applies only to DC voltage.
- **gatbox-rail-report is mode-aware too (2026-09-24).** It uses the same mode rules as gatbox-web (keep the two
  `mode()` functions in step). It prints a `mode:` line, stats per mode in that mode's unit (SI prefixes are scaled
  now, not just mV/µV), MODE CHANGES and a WARNING for HOLD / REL / MAX-MIN. The window and EXCURSIONS use DC
  voltage readings only. The plot has one panel per mode, with its own axis label (V DC, V AC, kΩ, mA DC, continuity
  open/closed, ...). For a DC-only session the only difference is the added `mode:` line. The same file is in the
  bootstrap heredoc. gatbox-web's plot/report cache key includes the report's mtime, so a new report takes effect
  without clearing the cache by hand.
- **Dial-through on the real meter (2026-09-24 11:02–11:05, tail of `rail_20260924_000412.csv`).** The meter sent:
  V/mV DC, V AC, Hz and % (with an AC or DC flag in the voltage positions, and none in the Hz position),
  Ω, pF/nF/µF, µA/mA DC. OL is `inf` with a `T` prefix (`inf,TΩ`, `inf,TV`, `inf,TF`). No diode or continuity rows
  appeared, so those two are still untested on real data. **sigrok writes Ω as U+2126 OHM SIGN**, not
  Greek Ω (U+03A9): both `mode()` functions map it, since without that resistance showed up as the modes "Ω" and "TΩ".
  Turning the dial doesn't end a session (the stream never stops for 5 s), so the dial-through is in the same file
  as the overnight AC log.
- **Restyled + folded into the bootstrap (2026-09-24).** gatbox-web now uses the project design tokens: violet
  gradient + scanlines, Chakra Petch headings, Share Tech Mono text, magenta buttons, cyan mode badges, amber for
  HOLD/REL/MAX-MIN, red for out-of-window. The two fonts (SIL OFL, licence files alongside) live in
  `/usr/local/share/gatbox-web/fonts` and the Pi serves them itself at `/font/…`, cached for a year, because the hotspot
  has no internet. Without them the page falls back to system fonts. The bootstrap fetches them from google/fonts
  commit `23e54b5`, checks each sha256, and only warns if offline. gatbox-web + its unit are now bootstrap payload.
- **Home Wi-Fi fixed at <home-lan-ip> (2026-09-24).** `nmcli connection modify netplan-wlan0-<home-wifi>
  ipv4.method manual ipv4.addresses <home-lan-ip> ipv4.gateway <home-lan-ip> ipv4.dns "<isp-dns> <isp-dns>"`
  (the DNS servers the router's DHCP gave out). It's saved to that profile's `/etc/netplan/90-NM-06fe…yaml`. It
  applies only on that SSID; eth0 (`netplan-eth0`, any wired network) stays DHCP (.92 at home). Why: the Arch PC
  has no `.local` lookup (no nss-mdns), so it uses the IP. **.79 is inside the router's DHCP pool:** reserve it in
  the router for wlan0 MAC `<wlan0-mac>`, or another device can get it once the Pi's 2-day lease lapses.
  Undo: `nmcli connection modify netplan-wlan0-<home-wifi> ipv4.method auto ipv4.addresses "" ipv4.gateway ""
  ipv4.dns ""`, then `nmcli device reapply wlan0`.
- **Hotspot renamed back to GATBOX (2026-09-24)** with `nmcli connection modify gatbox-ap 802-11-wireless.ssid
  GATBOX`, while the profile was inactive. The password is unchanged. It now matches the script, so a re-run no
  longer undoes a rename.

### Ready for the cabinet
The bench test passed end-to-end. To deploy: meter on **V DC**, Δ off, D02 head in the top slot, 9-pin end
seated, adapter plugged into the Pi, Pi powered. The ACT LED blinks when it's logging. One CSV per unbroken
stretch lands in `/var/log/gatbox/`. Next morning: join **GATBOX** on a phone (the hotspot is up ~60 s after
boot when no known Wi-Fi is around) and open **http://10.42.0.1**. Pick a session, narrow From/To if needed,
and use "PDF of this view" to save or share. Default window 4.75–5.25 V.

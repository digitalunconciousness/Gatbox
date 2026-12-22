# GATBOX (GDD-GAT/01) — context for Claude sessions

**Read `docs/agents/RULES.md` first.** It is the one set of agent rules for GATBOX, cabcrawl and the tech
tracker (GATBOX owns it; the other two vendor it), and it wins where this file disagrees, except on this
repository's own facts and the hard rules below. The integration plan it serves is
`docs/superpowers/specs/2026-10-28-gatbox-integration-plan.md`.

**Then read `PHILOSOPHY.md`** (the owner's, 2026-12-10): "Simple enough for beginners, powerful enough for a power
user." Every feature, module, doc and design decision follows it, and its checklist is the definition of done.

Portable arcade-board diagnostic box (Greybard Diagnostic and Design). This Raspberry Pi 5 (4 GB + Active Cooler,
Raspberry Pi OS Trixie 64-bit **Desktop**, labwc, hostname `gatbox`, user `<user>`) is a self-starting **rail
logger** that gets left inside an arcade cabinet overnight, and is becoming the bench brain: 7" touch dashboard,
T48 EPROM dumps, scanner → roster. No enclosure yet, so the Pi sits bare in the cabinet.

**Phase 2: M0–M7 done (2026-09-29); M8 (stretch) is on hold at the owner's call.** The spec is `docs/phase2-handoff.md` (the handoff's PROMPT.md), with the plan in
`docs/gatbox-phase2-plan.md`. Where they differ, the spec wins. **Resuming? Re-read the spec and
the progress checklist in BRINGUP.md, then carry on from the first unchecked milestone that isn't on hold.**

## Signal chain
UNI-T UT61E (original ES51922) → UT-D02 optical cable → CableCreation PL-2303 USB-RS232 → `/dev/gatbox-dmm`
→ sigrok driver `uni-t-ut61e-ser`. Protocol: **19200 7O1**. Serial group: **dialout**.
If readings come back as garbage, suspect the adapter chip or parity before the meter.
- The link is **one-way**: the meter's dial sets the function; software can only detect it and prompt "SET DIAL TO …".
- CSV `value,unit` are exactly as sigrok printed them, **SI prefix included** (`812.0,mV`, `4.70,kΩ`). Normalize to
  base units before any math. sigrok writes Ω as **U+2126 OHM SIGN**; OL arrives as `inf` with a `T` prefix;
  continuity rows have no unit (a flag can land in the unit column).
- A power cut mid-session can leave a run of NUL bytes at the end of a CSV (ext4). Both readers skip it; keep it that way.

## Installed by `bootstrap/gatbox-bootstrap.sh`, straight from this checkout (see BRINGUP.md)
Layout: `backend/` services + units, `tools/` CLIs, `web/dash/` the dashboard, `bootstrap/` installer + `files/`,
`data/`, `docs/`, `tests/` (`tests/cdp.py` drives headless Chromium for the dashboard tests).
The bootstrap's MANIFEST maps repo files to installed paths. `--check` (no root) shows what a run would change.
- `gatbox-raillog.service` (root) → `/usr/local/bin/gatbox-raillog`. One CSV per contiguous session **and dial mode**
  (M4b): `/var/log/gatbox/rail_YYYYmmdd_HHMMSS[_N].csv` (`iso_time,epoch,value,unit,flags,uptime_s`; header
  `# clock=`, `# mode=`, `# profile=`, `# window=`, `# alarm_hi=`, `# machine=`; `# mark=` lines; format in
  `backend/gatboxlib/csvlog.py`). `uptime_s` is monotonic, use it for durations. `/run/gatbox/current` + `mode`.
  The ACT LED blinks while it's logging. Flags, profile, machine and the marks spool live in `/var/lib/gatbox-web`.
- `gatbox-status [-f]`, `gatbox-rail-report [csv] [--lo --hi --plot|--no-plot --json]` (header window, power
  cycles, suspect glitches), `gatbox-meta`, `gatbox-replay` (tests), shared Python in `/usr/local/lib/gatbox/gatboxlib`
- `gatbox-web` + `gatbox-web.service`: the one server on port 80: phone view (live reading, sessions, report/plot,
  PDF, CSV, Start/Stop) and, from M4d, the JSON API + SSE under `/api/` (package `backend/gatboxweb`, routes table in
  `server.py`). Fonts in `/usr/local/share/gatbox-web/fonts`. Stdlib, DynamicUser, `video` group + a private /dev
  holding only /dev/vcio_gencmd (vcgencmd). No D-Bus from inside it: /api/system reads the kernel, sysfs, /proc, iw.
- The dashboard (M5) at `/dash/` (static files in `/usr/local/share/gatbox-web/dash`), which the 7" kiosk opens.
  The kiosk's own page (127.0.0.1; `?box=1/0` forces it) gets `html.box`: the 7" layout (bezel margin, ≥ 14 px text,
  one fixed-size keyboard, pickers as buttons, MACHINE's reference behind SHOW, no links out, SYSTEM → TOUCH TEST
  with `/api/touchtest`). A phone keeps the original layout. Change the 7" under `html.box` / `BOX` only.
  MACHINE → + ADD MACHINE writes `/var/lib/gatbox-web/roster-added.json` (roster entry format; the installed roster
  file is never written), merged by `gatboxlib.profiles.roster()`; the file wins a slug both have. `GET /roster.json`
  exports file + additions for the maintenance app.
- `gatbox-scand` + `gatbox-scand.service` (M6): grabs the EY-H2 (USB af99:8002) and posts each code to gatbox-web
  (`POST /api/scan`, loopback): roster slug → machine, `GATBOX:MARK` → mark, `GATBOX:NEW` → new file.
  A hub-printed label scans as `<base>/g/<slug>`; the slug inside it works like a bare one.
  DynamicUser + input group, input devices only, localhost only. `gatbox-labels` / `/labels.pdf`: QR sheet (the owner
  makes labels in her Katasymbol app from the dashboard's MACHINE → LABEL LIST).
- udev `/etc/udev/rules.d/99-gatbox-dmm.rules`, persistent journal, menu entry "GATBOX Rail Monitor"
- EEPROM `PSU_MAX_CURRENT=5000`, config.txt `usb_max_current_enable=1`
- Fallback hotspot NM profile `gatbox-ap`, **SSID GATBOX**, up only if no known network appears ~60 s after boot.
  Pi = 10.42.0.1. No barcade client Wi-Fi profile yet. The home Wi-Fi profile has a static address: site config,
  set by hand, deliberately not in the bootstrap (BRINGUP M2 notes); eth0 is DHCP.
- minipro 0.7.4 (built from the pinned upstream tag into /usr/local; T48 via udev → plugdev) and mame 0.276 (apt,
  for `mame -romident` and `-listxml` only: no gameplay, no ROM sets on the Pi).
- `gatbox-dump` + `gatbox-dump.path/.service` (M7, user gatbox-dump: the T48 and `/srv/gatbox/roms` only): gatbox-web
  writes `/var/spool/gatbox-dump/request.json`, the job does the rest. Dump = read twice → `mame -romident` → archive.
  Burn (`--burn IMAGE -p PART`, or the dashboard's DUMP → BURN): an image from the archive (or `_images/`), part size ==
  image size, pin check, BLANK CHECK (`minipro -b`), the arm (CLI: the part name typed; dashboard: POST /api/burn from
  the Pi's own screen only, after a passing blank check < 5 min old, armed 30 s, checked when the job starts), `-w`
  with minipro's verify, 2 read-backs == the image, a line in `/srv/gatbox/roms/burns.jsonl`. The IC17 rules (2026-12-16,
  `docs/plans/2026-12-16-ic17-burn-safety.md`): SHA-256 for the image, each read and each read-back; minipro gets only the options
  gatbox-dump needs (no firmware update, no erase) and the T48 is pinned to firmware 00.1.32 (`T48_FIRMWARE`); a burn needs a
  complete burn profile for its part (`data/gatbox-burn-profiles.json`, rules in `gatboxlib/burnprofiles.py`, shared with
  gatbox-web: part, package, adapter, byte order, the image it must get), any mismatch refused, and the chip read all 0xFF before
  the write; every job keeps a run folder (`<roms>/_runs/<UTC>_<op>/run.json`, written once, plus `events.jsonl`: POWER-ON and
  WARM RESET, WORKS or FAILS, and notes, from the DUMP tab or `gatbox-dump --note`); the archive's new files are read-only.
- `gatbox-mame-roms`: each machine's ROM chips (names, sizes, CRC/SHA-1, every version MAME knows) built at install
  from `mame -listxml` + `data/gatbox-mame-sets.json` (git-ignored like the roster: slug → parent set, `sure`/`check`/
  none + why) into `/usr/local/share/gatbox/mame-roms.json`; rebuilt when MAME or the list changes. The dashboard's
  MACHINE "ROM chips (MAME)" and DUMP "WHICH CHIP?" tick chips whose SHA-1 is in the dump archive (`/api/mame/<slug>`).
- Manuals: `gatbox-manuals fetch|list` (run as the owner, group gatbox-manuals) downloads each machine's documents
  from `data/gatbox-manuals.json` (git-ignored; https from the manual archives only; sha256 pinned) into
  `/srv/gatbox/manuals/<slug>/` (PDF + .json sidecar + .txt; never in git). The dashboard's LIBRARY tab (it was MANUALS): the documents
  (page images from `pdftoppm`, search, phone uploads) and the spec sheet: the manual's rail limits with page and words
  → CONFIRM (only then the logger's window) and actual values from the field beside them (own window optional). Spec
  layers in `profiles.machine_specs()`: specs file < confirmed (`machine-specs-confirmed.json`) < actual window
  (`machine-actuals.json`), both in /var/lib/gatbox-web.
- LOGIC (the logic analyzer, `docs/plans/2026-12-07-logic.md`): `gatbox-logic` + `gatbox-logic.path/.service` (user
  gatbox-logic, plugdev only: the analyzer, `/srv/gatbox/logic` and its spool) is the dump job's pattern. gatbox-web
  writes `/var/spool/gatbox-logic/request.json`; ops `scan`, `capture` (sigrok-cli as argv items, writing into the job's
  own /tmp, then the file copied into the archive: written straight to the SD card, long captures came back short; the
  samples counted from the file, a short capture filed and flagged; each rate's longest length in `logicio.MAX_MS`,
  measured on the Pi: 10 s up to 16 MHz, 2 s at 24 MHz), `clipcheck` (CLIP CHECK: 100 ms at 4 MHz, not kept: which lines
  move) and `meta` (label, notes, channel names, SWEEP, FILE UNDER: gatbox-web only reads the archive). Captures:
  `/srv/gatbox/logic/<slug>/<id>.sr` + `.json` (`_unassigned` for none), ids unique across the archive, never
  overwritten; the folder is the truth for the machine. `gatbox-logic import DIR` files the laptop's captures (`source:
  laptop`, `clock: host`). Analysis is `gatboxlib/logic.py` (pure, from the laptop tool), everything else
  `gatboxlib/logicio.py`; presets in `data/gatbox-logic-presets.json`. `gatboxweb/logic.py` serves `/api/logic/*` and
  `/logic/<id>.sr` and reads captures with sigrok-cli itself; it never opens the analyzer. The dashboard's LOGIC tab is
  `web/dash/logic.js` (on the 7″ the nav runs the full height beside the header, so nine tabs fit at 56 px). LOGIC v2
  (`docs/plans/2026-12-09-logic-v2.md`): checks and READINGS name signals, not channels (an old sidecar's ids go through
  a frozen copy of the first map); READINGS reads values at a reference edge, per slot, with sparklines; presets carry
  pins and expectations; the tab labels the channels 1 to 8 as the analyzer's sticker does, or 0 to 7 (a gatbox-web
  setting: sidecars, presets and decoder specs keep sigrok's D0 to D7); `gatbox-logic report` prints a capture's CHECKS
  and READINGS and writes nothing. A capture is a read, and it may start from a phone (PHONE_WRITES). LOGIC v3
  (`docs/plans/2026-12-10-logic-v3.md`): KNOWN GOOD (a sidecar mark per machine and preset) and COMPARE against it
  (`logic.compare`, `/api/logic/compare/<id>`), a capture's RECORD (`/api/record?kind=logic`), TRIGGER (sigrok's
  `--triggers` + `captureratio`; `logic.trigger_point` finds the edge, since the .sr file doesn't say), and captures sent to
  the archive by gatbox-disk-send (the archive's `/api/v1/captures`, `<disks>/logic`, in its sweep).
  `tools/gatbox-logic-desk` is the same tab and job on a laptop for a job away from the Pi: it serves the checkout's own
  `logic.js` and `dash.css`, and `tests/test-logic-desk.py` fails when its routes or host drift from gatbox-web's.
- WRITES and RECORDS (`docs/plans/2026-12-08-write-log-and-records.md`): WRITES (SYSTEM → Hardware writes) is an index over
  the two hardware-write logs, one writer each: `burns.jsonl` (gatbox-dump) and `<store>/writes.jsonl` (gatbox-disk: WRITE,
  RESTORE, FORMAT and HOLES lines; listed only while the store is mounted). `gatboxlib/writelog.py` merges them,
  `gatboxlib/records.py` builds every procedure's record (session, dump, burn, each disk op; a row the deck doesn't know is a
  blank to write in), `gatboxweb/writelog.py` serves `/api/writes` and `/api/record`. Reads stay out of WRITES. One card in
  dash.js (`recordInto`) draws every record, DISK's job record included; a phone prints it, the 7" has no PRINT.
- The integrity sweep and REFERENCES (`docs/plans/2026-12-08-sweep-and-fixtures.md`): `gatbox-disk-sweep` (+ `.timer`, `.path`; its own
  user in the disk-queue group, the store read-only, no network) re-hashes each stored image once a week against its sidecar's SHA-256
  and verifies the `_chd/` CHDs; it stops for a disk job and writes only `/var/lib/gatbox-disk-sweep`. `gatboxlib/sweep.py` is the
  pure half (what is due, the words), shared with the archive's own sweep. SWEEP NOW (SYSTEM, the Pi's own screen) leaves `now.json`
  in `/var/spool/gatbox-disk-sweep`. REFERENCES (`gatboxlib/refs.py`): a sidecar's `reference` mark (gatbox-disk's `reference` op)
  and the CHDs; CHECK AGAINST THE REFERENCES is gatbox-disk's `refcheck` op, a read. A reference the sweep distrusts is left out.
- PRIVACY (`docs/plans/2026-12-11-privacy-mode.md`): SYSTEM → Privacy, for filming the screen. gatbox-web keeps the switch
  (`gatboxweb/privacy.py`, `privacy.json` in its state directory, `/api/privacy`, `event: privacy`; a phone may switch it) and
  serves `index.html` with `html.priv` while it is on. dash.js's PRIVACY block swaps private values for ••• (by place, `PV_SEL`
  and `.pv`, and by shape, `PV_RULES`, through a MutationObserver that runs only while it is on) and the CSS blurs a disk image's
  pictures. A new private value goes in a `pv()` span or under `PV_SEL`; the roster, machines, hub names and readings stay visible.
- The original Phase 1 script and its payload are in `docs/history/`.
- Installs need `sudo`, which asks for a password: the owner runs the install command herself.

## Hardware
**Owned:** Pi 5 4GB + Active Cooler · UT61E + UT-D02 + PL-2303 · XGecu T48 · Eyoyo EY-H2 USB scanner (HID keyboard
wedge) · Waveshare 7inch HDMI LCD (C) (1024×600 IPS, capacitive USB-HID touch) · coin-cell holder on the RTC
connector J5 with a **non-rechargeable** cell (fitted 2026-09-26/27, BATT_V ~3.13 V) · XinTop XT-U33502 IDE/SATA
USB dock (own PSU) · a 4 TB Western Digital external drive, **bus-powered**: the disk image store (with the owner from
2026-11-04) · UUGear MEGA4 on its own 5 V USB-C supply, and a Waveshare USB 2.0 hub HAT connected by cable (USB layout, below) · a 12 V
buck converter that powers the Pi in a cabinet when there's no easy AC plug (make and output rating aren't recorded:
read them off it before anything relies on them) · an FX2 logic analyzer (a Saleae Logic clone, 8 channels, USB
**0925:3881** before and after sigrok's fx2lafw firmware loads; inputs TTL / 3.3 V, 5.25 V max; from the Amazon listing the owner pointed to, hiBCTR's "Logic Analyzer 24MHz,
8-Channel", $12.67 there on 2026-12-10, $19.99 paid (the owner, 2026-12-22); arrived 2026-12-06, read on the Pi 2026-12-07 straight into the Pi at 480M; behind the MEGA4 since the USB layout of 2026-12-08). uhubctl 2.6.0 is on
the Pi: the bootstrap installs it for POWER CYCLE T48 (`docs/plans/2026-11-22-mega4-t48-power-cycle.md`, paused), and LOGIC
doesn't use it (the analyzer is always powered). CF cards go through the CF-to-IDE adapter on the dock for now (the owner,
2026-12-22; the old CF reader has a broken pin). If a CF reader comes, read its USB ID on the Pi before code relies on it.
**Not owned: don't write code that assumes these, don't ask the owner to test with them:** ADALM2000, INA226, relays,
MAK Strike, GBS-Control, RP2350B bus driver, InfiRay P2 Pro. The build journal
(`gatbox-journal.md`) is the record of what's owned.

**USB layout (read off the Pi, 2026-12-08).** One of the Pi's two USB 3 ports is physically broken (the top one): leave it
empty. The other carries the **MEGA4** (hubs 2109:0817 and 2109:2817): the 4 TB store, the T48 and the logic analyzer.
A USB 2 port carries the **hub HAT** (1a40:0101, ganged: no per-port switching): the meter's PL-2303, the scanner and the
dock. The other USB 2 port is the 7" touch. The Pi's supply is a third-party 27 W USB-C one (the Pi reads 5000 mA).
- **Power the MEGA4 from its own supply.** UUGear's manual: bus-powered it passes 1.2 A in total; its USB-C input sits
  behind an ideal diode and doesn't feed back (stated for the Pi 4B; the manual doesn't mention the Pi 5).
- **Its plug is rigid, on the board itself:** pushing on the MEGA4 flexes the Pi's last good USB 3 port. On 2026-12-07 its
  USB 3 half dropped (`-71`, no over-current), most likely while it was being handled. Brace it or hold it.
- **Port power switching works (`ppps`) but isn't used.** `uhubctl` is installed; the T48 cycle test of 2026-11-22, on a
  bus-powered MEGA4, tripped over-current on every port and dropped the store. POWER CYCLE T48 is paused
  (`docs/plans/2026-11-22-mega4-t48-power-cycle.md`): don't run a cycle with the store plugged in.

## Hard rules
1. **Never enable RTC trickle charging.** No `dtparam=rtc_bbat_vchg`, never `GATBOX_RTC_BATTERY=1`. Only a real
   ML2020 could ever justify `GATBOX_RTC_CHARGE=ML2020`.
2. **The logger owns the serial port.** Nothing else opens `/dev/gatbox-dmm`; everything reads its CSVs and `/run/gatbox/*`.
3. **The logger always works.** Never end a turn with `gatbox-raillog` broken or half-installed. Unfinished changes
   stay uninstalled.
4. **One install path.** Every system change goes into the repo/bootstrap and is applied by re-running it. Nothing is
   hand-configured. The bootstrap stays idempotent, and an offline re-run succeeds when everything is installed.
5. **Show before you change system config** (`/boot/firmware/*`, udev, systemd units, labwc config, `/etc`): show
   the owner the diff and why, and wait for her OK. Repo-only changes don't need approval.
6. **The only hardware writes from the dashboard are a T48 burn and a disk write**, each armed at the Pi (a hold on
   the 7″ for now, a physical ARM button later), checked first (blank check / target check) and verified. Nothing else
   writes hardware. No part auto-detect. (The owner's decisions: 2026-09-29 for the burn, which overrides the spec's
   "No burn anywhere in gatbox-web"; 2026-11-02 for the disk write, `docs/plans/2026-11-02-disk-imaging.md` §5; 2026-11-15:
   a copy of a file out of a stored image into the image store's `_exports` folder is not a hardware write, it is the drive the READ
   jobs already write to, so COPY TO THE STORE is inside this rule, `docs/plans/2026-11-15-drive-browser-f4.md` §6. Nothing else
   in the drive browser writes anywhere but its own `_browse` folder. 2026-11-16: putting an image back on the drive it came
   from (RESTORE) is a disk write, armed and acknowledged like any other, with the one "this is the drive the image came from"
   refusal lifted on purpose; a quick FORMAT of a target drive is a disk write too (built 2026-11-16, installed 2026-11-17).
   `docs/plans/2026-11-16-restore-and-format.md`. 2026-11-17: a hold through Raspberry Pi Connect's screen sharing counts as the
   Pi's own screen; the owner is fine with that. 2026-12-07: sigrok loading its fx2lafw firmware into the logic analyzer's RAM
   at a scan or capture is not a hardware write (it is gone at power-off), and a capture is a read.)
7. **GPIO is 3.3 V only, Pi 5 included.** gpiozero (+lgpio), never RPi.GPIO. GPIO3 and GPIO26 reserved; keep I²C
   (2/3), UART (14/15) and SPI free. Anything at 5 V goes through a divider / opto / level shifter.
8. **The board under test is always external.** Nothing here energizes a board.
9. **apt before pip.** Trixie blocks system pip. Ask before adding a venv.
10. **Dashboard stack:** plain HTML/CSS/JS, no framework, no build step, no CDN (fonts come from the Pi), no
    localStorage/sessionStorage/IndexedDB/cookies for state.
11. **Design tokens** (below), not the mockup's flat-black palette.
12. **Don't guess hardware facts.** Read USB IDs, minipro part names (`minipro -L`), mode strings and free GPIOs off
    this Pi, or ask. Machine-spec numbers come only from a manual the owner cites.
13. **Secrets never go in git:** AP PSK, Wi-Fi credentials, SSH keys, API tokens.
    The GitHub repo is **public**: no personal info either (names, emails, username, home network, timezone,
    workplace data). Site values live in `SITE.local.md` and the roster in `data/`, both git-ignored;
    `.githooks/pre-push` (the shared `scripts/privacy_check.sh`) refuses pushes that carry them. Commit as
    digitalunconciousness (noreply email) and with `TZ=UTC git commit …` (a local timestamp gives away the
    timezone; the hook refuses those too).
14. **Backward-compatible, always.** Every existing CSV keeps loading (the 09-25 fixture
    `rail_20260925_021402.csv` is never modified), and every existing gatbox-web URL keeps working: `/`, `/s/…`,
    `/png/…`, `/pdf/…`, `/csv/…`, `/font/…`, `POST /control`.
- Keep the desktop. Don't change boot mode or bootloader settings beyond what the bootstrap does.
- On failure: find the cause first (journalctl, dmesg, lsusb) and explain it before changing system config.
- **Never suggest wiring anything from the cabinet to the Pi.** The D02 optical link is the only connection. One exception, the
  owner's (2026-12-22, "We used it from a powered machine"): the logic analyzer's hooks on the board under test, in a powered
  machine. Treat its GND hook as the Pi's ground and clip it on the board's logic ground before any signal hook.
- QR codes encode the roster `slug`; the roster (`gatbox-barcade-roster.json`) is data of record shared with the owner's
  maintenance app: never change its schema. Per-machine rail limits live in `gatbox-machine-specs.json`.
- Keep narration short; show command output when it matters.

## Design tokens (any UI)
Synthwave: neon on a deep violet gradient, scanlines, mono type, glow only on badges / active states / headline edges.
bg `#150a28`, bg2 `#1f0f3d`, panel `#1f1240`, border `#3d1e6b`, magenta (primary) `#ff2e9f`, cyan (secondary)
`#7dfaff`, lime (OK) `#5ef2b0`, red (trip/danger) `#ff4d6d`, amber (warn) `#ffb74d`, text `#ece3ff`, dim `#9080b0`.
Body `linear-gradient(180deg, bg2, bg)`. Fonts: Chakra Petch (display), Share Tech Mono (body), served from the Pi.
UI, copy and code-comment work also follows the antislop skills in `.claude/skills/` (RULES.md §5), with `DESIGN.md` as the direction: Synthwave only, and deliberate.

## Conventions
- Backend = the existing **gatbox-web, grown** (stdlib, one server on :80, DynamicUser). FastAPI only if a concrete
  wall appears, and ask the owner first.
- **Licence:** AGPL-3.0 with an attribution term (`NOTICE`). A new source file starts with the one-line header
  (`# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.`, after any shebang);
  `tests/test-licence.sh` checks every file, and the credit on SYSTEM → About and the phone pages' footer.
- Pi shell tooling: bash, `set -u`, no per-sample forks in hot loops, shellcheck-clean. Python: 4-space indent;
  JS/HTML: 2-space. Comment the hardware-facing code.
- Git: repo in `~/gatbox`, branch `main`, remote GitHub `digitalunconciousness/Gatbox` (**public**: no secrets, no
  personal details); `handoff/` is input and ignored.
- Per milestone: plan → code → install via bootstrap → tests → BRINGUP.md → journal
  (`docs/journal/journal-entry-YYYY-MM-DD.md`, the owner's format) → `PHILOSOPHY.md`'s definition of done (what it
  doesn't meet yet is said, never ticked) → commit → short summary.

## Project docs (not on the Pi)
The build journal, `gatbox-pi5-starter.md`, the master guide and the project `CLAUDE.md` live in the claude.ai
project (a copy of the project CLAUDE.md is in `docs/ref/`). Pi-side changes get folded back there by uploading
the bootstrap, CLAUDE.md, the plan/progress and journal entries.

## Status
Bring-up done 2026-09-23 (BRINGUP.md "Bring-up 1/2"). Phase 0 and Phase 1 (rail flight recorder) done and in use:
first cabinet log 2026-09-25 (Gauntlet Legends). **Phase 2 started 2026-09-28**: progress checklist in BRINGUP.md.
M0–M7 done 2026-09-29 (the first real burn from the 7″ that evening); M8 on hold.

**IC17 burn safety, built 2026-12-16 on `claude/ic17-burn-safety-1797451912`, merged 2026-12-17 (#125); the Pi's firmware and part
checks passed that day.** 2026-12-18: the chip to replace first is IC9 (EPR-15780C, a pin broken off), onto an AM27C020; its
profile `segasonic-ic9` is complete (BRINGUP). The owner's audit for the
SegaSonic IC17 repair, then her answers: pin the T48 to 00.1.32, refuse on a hash mismatch, keep power manual, build steps 1 to 5
(Components, gatbox-dump, above). The IC17 profile is complete: adapter `none` (her `minipro -d`, 2026-12-17), `as-read` from
her IC8 read (2026-12-17), and, since this board is a desuicided conversion, it expects the repaired image's SHA-256 rather than
MAME's stock chip (the image is on the Pi in `_images/`). IC8 (bent pins) gets a new chip too: profile `segasonic-ic8`,
expecting her own read of the conversion IC8, on the same part as IC17, so a burn names its profile. Every part now needs a profile to be burned. No system config. Installed;
IC9 and IC17 burned and verified 2026-12-17 (the laptop agent's runbook, `docs/runbooks/2026-12-18-segasonic-chips.md`), and
fitted. First power-on 2026-12-21: the board ran, and a new game after the ending played normally (gdd-site's SegaSonic IC17
part 2, the repair's own record); acceptance is still to do (BRINGUP). IC8 stays original; its profile stays, unused. Step 6 (the
procedure card and pinout) is skipped (the owner, 2026-12-22).

**PRIVACY, built 2026-12-11 on `privacy-mode`, merged that day (#119), installed and checked on the 7" and a phone with a test recording by 2026-12-22 (the owner's word, 2026-12-22).** SYSTEM → Privacy covers the dashboard's private values while the
screen is filmed (Components, above). The owner's answers: the roster and the barcade's name may show, a phone may switch it,
a PRIVACY ON mark (at the header's right end). No system config.

**LOGIC v4, approved 2026-12-22 (`docs/plans/2026-12-22-logic-v4.md`); v4a and v4b built that day and merged that day (#134, #135).** v4a: VCD and CSV export
(`/logic/<id>.vcd|.csv`, `gatbox-logic export`), "check this next" on every finding (`logic.NEXT_STEPS`), a source on every
limit (`logic.source_text`, `THRESHOLDS` in logic.py and logicio.py), `docs/modules/logic.md` (against PulseView and Saleae
Logic) and `docs/build/logic-analyzer.md` (Level 1). No system config. v4b, stacked on v4a: HUNT (the job's `hunt` op,
`gatbox-logic hunt`, `/api/logic/hunt` and `/stop`: capture until a CHECK, EXPECT, FLAGS or COMPARE stop, file the fault
and the capture before it; `logic.hunt_verdict`, `logicio.judge`, 30 min and 500 captures at most), SHORT PULSES
(`logic.glitches`, `/api/logic/glitches/<id>`) and OVERLAY (`logic.align`, `/api/logic/overlay/<id>`). Its one system change
is `gatbox-logic.service`'s `TimeoutStartSec` 5min → 40min, which she OK'd on 2026-12-22. Still to do: the install, her check of
the build doc's warnings, Task 0 A to C, and triggers on more than one line (they wait for Task 0 D).

**LOGIC v3, built 2026-12-10 on `logic-v3`, merged 2026-12-11 (#117), installed on the Pi and the archive, Task 0 A to F done by 2026-12-22 (the owner's word, 2026-12-22).** The owner's ask that day: keep
working on the logic, the four gaps the v2 review named (Components, above). Her OK to build all four came with it; the
choices that were hers (the 25 % thresholds, a reference per preset, the trigger's choices, captures on the home network
only) were made overnight and are marked in the spec. No system config. Task 0 D to F (TRIGGER, COMPARE and RECORD, the archive send) ran on real hardware; she sent no
figures with it (BRINGUP).

**LOGIC v2, built 2026-12-09 on `logic-v2`, merged 2026-12-10 (#115) and installed on the Pi that day (the owner's
word).** What the T2 gun board's job (2026-12-09) showed the tab lacked: checks by signal name, READINGS, the T2
presets, 5 s and 10 s, CLIP CHECK and the channels labelled 1 to 8 (Components, above; the owner's answers are in the
spec). Its Task 0 on the Pi (BRINGUP) found the SD card, not the MEGA4, cut long captures short: written to /tmp, every
rate up to 16 MHz returned 10 s whole and 24 MHz 2 s, so a capture goes through the job's /tmp and the 48 M cap became a
length per rate. Her cross-check of the Dec 9 captures on the laptop (`gatbox-logic report`, 2026-12-10) agreed with the
T2 record. Sticker 1 = D0 on the GPIO17 test signal: checked (LOGIC v3 Task 0 B, the owner's word, 2026-12-22).

**LOGIC (the logic analyzer), built 2026-12-07, merged and installed on the Pi 2026-12-08 (the owner's word; the first capture
on the 7″ and the import of the 12-06 captures done by 2026-12-22, her word).** The FX2 analyzer's first job (2026-12-06) ran
from the owner's laptop with the stand-alone gatbox-logic 0.1.0; this ports it into a job, an archive, an API and a ninth
tab (Components, above). The owner's answers (2026-12-07): no MEGA4 arming (the analyzer is always powered), the laptop
tool kept as `tools/gatbox-logic-desk` sharing the code, phone captures allowed, the rule 6 line on firmware, meta edits
through the job, and a ninth tab rather than LOGIC inside DUMP. Task 0 and 0b on the Pi are in BRINGUP: without
`sigrok-firmware-fx2lafw` every capture failed; with it, 8 to 24 MHz for 250 ms to 2 s each returned every sample asked for,
so the cap was 48 M samples (LOGIC v2 made it a length per rate). The packaged libsigrok udev rules give the analyzer to plugdev, so there is no rule of ours.

**The integrity sweep and REFERENCES, built 2026-12-08 on `sweep-fixtures`, merged that evening (#111), installed on the Pi and the archive the same evening; the first complete pass on the Pi (2026-12-09) found all nine images and the CHD good, and the archive's all 387 of its files and images.** The owner's picks of 2026-12-08 (Components,
above). Her answers: weekly per image, the deck sends a damaged archive copy again when its own matched, the FOR machine's references
(every one for NOT ARCADE), no MAME CHECK needed for a reference, and SWEEP NOW on SYSTEM. She OK'd the system-config diff in the
PR on 2026-12-08 (a user, a spool, three units, two lines in gatbox-web.service; on the archive, two units); the install is the
bootstrap from main.

**WRITES and RECORDS, built 2026-12-08 on `write-log`, merged that evening (#110), installed with the sweep (the Pi's check, 2026-12-09, which found the RESTORE of 2026-12-08 listed, verified); a look at WRITES on the 7" done by 2026-12-22 (the owner's word, 2026-12-22).** The owner's picks of 2026-12-08: an audit log of every
hardware write and a printable record for every procedure (Components, above). Her answers: WRITES under SYSTEM, reads out of
the log, the session record's blanks are what was found, what was done and tech, and a phone reads WRITES and every record.
No system config: three new Python files in the MANIFEST.

**Drive browser (FILES on the DISK tab), F1 to F4d built 2026-11-15 and installed on the Pi the same day (main a692799; the unit's sandbox ran, `systemd-analyze security` 0.8 SAFE).** Look inside a stored disk image on the 7" only:
volumes, folders by inode, counts by kind, photos, PDF pages and text, with nothing mounted. `backend/gatbox-browse` is a
socket-activated stdlib service (its own user, no network, no devices, the store read-only except its own `_browse` and `_exports` folders, idle exit) that runs sleuthkit
(`mmls`, `fsstat`, `fls`, `icat`), Pillow and `pdftoppm`; gatbox-web forwards the loopback routes `/api/browse/*` (GETs, and three POSTs: start or stop an image's index, COPY TO THE STORE, and COMPARE, which reads and writes nothing) and refuses a
phone. `gatboxlib/browse.py` is the logic. It sends nothing to a drive and never changes an image; its one write is a copy into the store's `_exports` folder (F4d, below), so hard rule 6 is unchanged. F2 (an
index and name search) is built on top (`gatboxlib/browseindex.py`: a disposable SQLite and FTS5 index in `_browse/` on the store, one volume
per pass, searchable only when whole, standing still for a disk job). F3 (text search inside documents) is built on top: `gatboxlib/browsetext.py` reads the documents (text, HTML, PDF, Office, OpenDocument,
ePub, and the old Office formats through catdoc) and the index's text phase reads them out of the image one at a time, on its own when the
estimate is short; F4a (photo thumbnails, a grid under PHOTOS, PREV and NEXT through a folder's photos) and F4b (a DELETED toggle: deleted entries shown dashed
and tagged, with a warning that what comes back may be incomplete or another file's data, and never indexed) and F4c (possible duplicates from names and sizes, nothing read; COMPARE then reads one group's copies and checks their SHA-1, writing nothing) and F4d (COPY TO THE STORE: a file or a folder out of an image into `<store>/_exports/<time>_<image>_<name>/`, a new
folder each time, every file read back from the store and its SHA-1 listed in `_export.json`; it runs inside gatbox-browse, so the system change is two lines in that unit) are built.
Camera raws (a Nikon NEF, 2026-11-16, installed): the picture embedded in the file is drawn (`gatboxlib/rawpreview.py`), not tried on a real camera's file yet.
The owner's answers on F4 (2026-11-15): HEIC is skipped, OCR waits for a drive of scans, and there is no phone (FILES stays on the Pi's own screen);
`docs/plans/2026-11-15-drive-browser-f4.md`; spec `docs/plans/2026-11-15-drive-browser.md`, progress in BRINGUP.md.
Every READ is queued for the archive, a machine's or not (the owner, 2026-11-17: "everything", sent over the home network only; `docs/plans/2026-11-17-disk-image-drain.md`). `gatbox-disk-send` (+ `.timer`, its own user, the store read-only, the archive's one address only: a drop-in the bootstrap writes from `ARCHIVE_LAN_URL`) sends them to the archive's private listener (`ARCHIVE_LAN_URL` in archive.conf; the archive's `/api/v1/disks`, off until `ARCHIVE_DISKS` is set): installed 2026-11-17 on both sides, and the first send (the donor drive's image) began that night. IMPORT (built 2026-11-17, installed that day: the Pi's audit found it in use): an image file copied into the store's `_incoming` folder from a laptop is hashed, filed and queued like a READ, its sidecar saying "imported from a file". HOLES (built 2026-11-17, installed that day: the Pi's audit found it in use): a stored image's all-zero 64 KiB blocks are holes (`gatboxlib/sparse.py`), made in READ's hashing pass and IMPORT's copy, by `gatbox-disk holes` for older images, and on the archive for all-zero parts; the bytes and hashes never change. NOT ARCADE on the DISK tab (the FOR row and FILE UNDER on each stored image) files a drive under no machine; FILE UNDER changes the image's sidecar only (installed 2026-11-17).

**Disk imaging (phase D2), built 2026-11-03, installed on the Pi 2026-11-14.** Hard disks, CF and SD cards on the
USB dock or a reader: READ into the image store, TARGET CHECK, WRITE from the 7″ (a hold arms it, two read-backs verify
it), RESTORE (the same write onto the drive the image came from, through RESTORE CHECK: installed 2026-11-17, and the 7″ has run two real RESTOREs, the second on 2026-12-08: the 80 GB donor, verified), FORMAT (a quick FAT32, exFAT or ext4 through FORMAT CHECK and the same hold; the filesystem is made in a scratch file on the store and copied through the job's one exclusive descriptor, so no mkfs opens a drive: installed 2026-11-17; first run on a real drive in the owner's test of 2026-12-08, the Pi's audit says), the swap checklist, MAME CHECK (an image against the reference CHDs in the store's `_chd/`, through `chdman` from `mame-tools`: installed 2026-11-17; first run with a real CHD in the Pi's audit that day, where it answered "no disk" because the library game `carnevil` had no MAME set). Spec: `docs/plans/2026-11-02-disk-imaging.md`; progress: BRINGUP.md. `gatbox-disk` (a CLI
and the job), `gatboxlib/disks.py` and gatbox-web's `/api/disk` + the DISK tab; the units, the udev rule, the sysusers and
tmpfiles entries and the store's mount unit install with the bootstrap. The 4 TB drive is the image store and is mounted;
as of 2026-11-15 the 7″ has run a real READ of the 80 GB donor drive, a READ of a 65 MB CF card, and the first WRITE (that card's image onto the donor, read back twice and verified). The DISK tab also has DRIVE INFO (what udev kept
from the drive's own IDENTIFY, plus sysfs), SWAP (the procedure's steps, ticking themselves from the live drive list), RECORDS
(the bench procedure's job record) and the CF adapter's +5 V warning. None of them sends anything to a drive. **This dock's
bridge hangs on SMART and native-max commands and resets the USB device** (`hdparm -N`, smartd's SMART ENABLE: the Pi,
2026-11-14), so nothing here asks a drive behind it for them; `hdparm -I` works. **A CF-to-IDE adapter on the dock needs one +5 V
supply, the dock's own Molex (live with the barrel plug in):** with a separate feed beside the dock's power, only 1 of 6 power-ups
came back right; fed from the Molex alone, the owner's re-test passed (the mechanism is not measured; BRINGUP Task 0, 2026-11-15). The store's UUID is site config in
`/etc/gatbox/disks.conf` (git-ignored territory, like `hub.conf`). Facts about the dock and the store (USB IDs, serials, what
the bridge passes through) come from Task 0's output, never from a guess.
`hdparm` and `smartmontools` are installed by the bootstrap, with smartd disabled and hdparm's own udev rule masked
(neither may touch a drive unasked). The dock's INQUIRY names the dock, so a drive's identity comes from its own model and
serial (udev), not from sysfs alone.

**Integration with the hub (arcade-tracker), 2026-10-01 → 10-06.** Phases 0–4 merged and in
use; 5 (network: three ways onto a new Wi-Fi, hotspot recovery) and 6 (orders from the bench)
merged 2026-10-06. The contract both sides share is `docs/contract/v1/`, vendored from the
tracker and checksum-tested in both repos. `gatbox-sync` pushes finished sessions, orders and
session tags on a 2-minute timer and caches the roster and open orders for the 7″. From phase C (built 2026-11-03; the apps deployed, the
bootstrap run and a real dump SENT by 2026-12-22, the owner's word, 2026-12-22: `docs/plans/2026-11-03-phase-c-roms.md`) it also sends each dump and burn, image first, to the hub whose roster
has the machine, and the 7″ says where each one stands (SENT / WAITING / HELD / REFUSED).
Phase 6 installed on the Pi and the tracker side deployed 2026-10-07; both bench exits passed
on hardware that day — a real join from the Wi-Fi card, and an order typed on the 7″ reaching
the work queue with its trace attached.
**Phase 8 (several hubs), built 2026-10-13, installed 2026-10-26, exit passed that night:** `/etc/gatbox/hubs.d/<name>.conf`
beside `hub.conf`, routing by roster, per-hub state under `/var/lib/gatbox-sync/hubs/<name>/`,
`model_key`, the capability-gated JOB card and `phase`. Design: `docs/plans/2026-10-13-phase8-multi-hub.md`.
A second hub is live in `hubs.d`; one session each went to its own hub only.

**Phase B (the library on the deck), built 2026-11-03 on `phase-b-library`; on the Pi, seeded, since 2026-11-14 (`library.sqlite` is there). Its manuals job (FIND A MANUAL: the `gatbox-fetch` user, its spool and units) was wired into the bootstrap on 2026-11-16 and installed that day, on the owner's word (she found a manual with it):** one SQLite file of games,
documents, MAME sets, ROM lists, ROM images and rail limits (`backend/gatboxlib/library.py`, format and vectors in
`docs/contract/library-v1/`), seeded from the roster and manuals by `gatbox-library seed --plan|--apply` (the plan is
read by the owner first). The logger never opens it: gatbox-web exports the confirmed limits to `library-specs.json`.
LIBRARY replaces MANUALS on the 7" (games, MISSING, ADD/EDIT, title search over MAME's list, CHECK with known-good marks,
FIND A MANUAL through a spool job, and READ LIMITS: the rail limits read off a manual's pages, OCR for a scanned page, proposed on the spec sheet until the owner CONFIRMs one on its page; `gatboxlib/railread.py`, built 2026-11-17, installed that day: the Pi's audit found it in use). A hub machine's game key the library hasn't got becomes a game on the deck, or waits under LIBRARY → FROM THE HUBS when it reads like one the library has (`gatboxweb/hubgames.py`, `docs/plans/2026-11-17-hub-games.md`, built 2026-11-17, installed that day: the Pi's audit found it in use). An unseeded deck behaves as before. Spec `docs/plans/2026-11-03-phase-b-library.md`;
the manuals job's install diff is in BRINGUP.md and in the PR that wired it into the bootstrap.

**Phase D (the archive), D1 to D7 built 2026-11-04 on `phase-d-archive` (stacked on `phase-b-library`). The deck's side of D3 is installed (`/etc/gatbox/archive.conf` is on the Pi, 2026-11-16); an archive is set up (the file is not empty: the owner's check, 2026-11-16); the ROM-list job for games added after the seed (`gatbox-mame-roms.path`) was wired into the bootstrap on 2026-11-16 and installed with it (`gatbox-mame-roms.path`, 2026-11-17):**
`archive/` is a stdlib server in its own Debian 13 container (the deck's own `library.py` plus a content-addressed file
store, `backend/gatboxlib/filestore.py`), reached through a Cloudflare tunnel with Access in front, with phone pages for
her partner (games, manuals and a PDF viewer, limits that arrive unconfirmed, facts, upload, add and edit). `gatbox-sync` syncs
the deck's library with it both ways (`gatboxlib/libsync.py`: a conflict writes nothing and waits side by side on the 7" under
LIBRARY → CONFLICTS; manuals and dump images go up as files), and gatbox-web gains loopback-only `/api/library/sync/*`. The
apps' side is built too: cabcrawl (`phase-d-library`) and the Tech Tracker (`phase/13-library`) each keep a **read-only copy**
of the games their machines name, read every ten minutes with a reader token (`models=` for their own keys, replace, tombstones,
manuals in 8 MiB parts that resume, a restored archive re-read from 0), and show the game's manual, limits and facts on the
machine / asset page. The format they read is `docs/contract/library-v1/read/`, vendored byte-identical into both with drift
tests (this repo's `test-archive-read.py` makes the real archive reproduce every example; their stubs start from the same
files). Her steps are `archive/RUNBOOK.md` and each app's RUNBOOK; both apps have their reader token and timer (the owner's word, 2026-12-22). Spec `docs/plans/2026-11-04-phase-d-archive.md`.

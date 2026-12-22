# GATBOX — Project Memory

Arcade-repair + homelab cyberdeck (unit **GDD-GAT/01**, Greybard Diagnostic and
Design). A Raspberry Pi 5 drives a touch dashboard, a rail logger, an EPROM
programmer, a logic analyzer and a disk imager today; a scope and a JAMMA supergun
are planned. It also doubles as a Proxmox crash cart. This file is context for the
**software**; full hardware/build detail lives in `docs/gatbox-master-guide.html`.
**Hardware acquisition status lives in `gatbox-journal.md` — check it before
assuming a device is on the bench.**

## Where the build is (2026-12-08)
- **Phase 0 (bench bring-up) and Phase 1 (rail flight recorder) are done** and in use
  since 2026-09-25. The enclosure (the Mule, `gatbox-mule-2.scad` rev d) is not
  finished yet, so the Pi sits bare in the cabinet.
- **Phase 2: M0 to M7 done 2026-09-29** (RTC, repo + bootstrap, the 7" kiosk, data
  model + API, the dashboard, the scanner, T48 dumps and burns). **M8** (Sync, the
  war-room panel) is on hold until the owner sorts out her server setup. A second
  on-hold list sits beside it (a physical ARM button, a GPIO MARK button, SMART reads
  off the dock's bridge, a search page on the archive, a phone status page with
  sign-in): don't start any of them, or ask about them, until she brings one up.
- **Built since (on the Pi unless it says otherwise):**
  - **The hubs** (October): `gatbox-sync` pushes finished sessions, work orders and
    session tags to the hubs: **cabcrawl** (the barcade's app, called Arcade Tracker
    until October) and the **ArcadeTech Tracker** (the repair business's system of
    record). Several hubs, routed by the roster (phase 8, installed 2026-10-26). The
    contract is `docs/contract/v1/`, owned by GATBOX since 2026-10-28 and vendored
    byte-identical into both apps.
  - **Disk imaging** (installed 2026-11-14): hard disks, CF and SD cards on the USB
    dock or a reader. READ into the image store, TARGET CHECK, WRITE, RESTORE,
    FORMAT, MAME CHECK against reference CHDs, IMPORT of an image from a laptop, and
    HOLES (all-zero blocks stored sparse). Every READ is queued to the archive over
    the home network.
  - **The drive browser** (FILES on the DISK tab, installed 2026-11-15): look inside
    a stored image without mounting it. Folders, name and document-text search,
    photos, deleted entries, possible duplicates, and COPY TO THE STORE.
  - **The library** (on the Pi, seeded, since 2026-11-14): the LIBRARY tab replaced
    MANUALS. Games, documents, MAME sets, ROM lists and rail limits in one SQLite
    file; FIND A MANUAL; READ LIMITS (the limits read off a manual's pages, OCR for a
    scan, nothing applied until the owner CONFIRMs on the page); FROM THE HUBS; SET
    MAME SET.
  - **The archive**: its own container behind a Cloudflare tunnel with Access. It
    syncs the deck's library both ways, has phone pages for her partner, and
    receives the disk images. cabcrawl and the Tracker are built to keep read-only
    copies of the games their machines name.
  - **LOGIC** (installed 2026-12-08; LOGIC v2 installed 2026-12-10): the logic
    analyzer's job, capture archive and a ninth tab. v2: checks and READINGS by
    signal name, the T2 presets, 5 s and 10 s captures, CLIP CHECK, the channels
    labelled 1 to 8 as on the analyzer's sticker. v3 (built 2026-12-10, not merged):
    KNOWN GOOD and COMPARE, a capture's RECORD, TRIGGER on an edge, and captures
    sent to the archive. Next on the Pi: v3's Task 0 (the sticker check on the
    GPIO17 test signal, the first capture on the 7", importing the laptop captures,
    a trigger on the test signal).
  - Also: the write gate (every change comes from the Pi's own screen, except the
    phone's cabinet actions: Start/Stop, marks, a new file, profile, alarm, machine,
    a capture), releases (a `v*` tag CI passes becomes a GitHub release; SYSTEM →
    Software shows what's installed), and TOUCH TEST (third run 2026-12-07: offsets
    still flip between runs, so no calibration).
- **Phase C** (each dump and burn sent to the hub whose roster has the machine) is on
  main, so the Pi has it, but the deck sends nothing new until a hub lists `roms` in its
  health, so the apps' side goes first.
- **Paused:** POWER CYCLE T48 (the MEGA4 switching the T48's port). The 2026-11-22
  test, with the MEGA4 bus-powered, tripped over-current on every port and dropped
  the store. A retry needs the MEGA4's own supply (fitted 2026-12-07), the store
  unplugged, and the owner present.
- **Next-phase picks** (`docs/FEATURE-IDEAS.md`): four built, merged and installed
  2026-12-08: WRITES (one log of every hardware write) and RECORDS (a printable
  record for every procedure), #110; the image integrity sweep and REFERENCES (the
  test-fixture library), #111, on the Pi and the archive (the first complete pass,
  2026-12-09: every image and the CHD good). Still to start: a power-loss indicator (needs hardware
  first), session templates, help on each tab. **Phase 3:** M2K, INA226 and the rest,
  as the hardware arrives.
- Code: GitHub `digitalunconciousness/Gatbox` (public: no personal info, no roster,
  no ROMs, no manuals). The Pi's own `CLAUDE.md` in the repo is the detailed contract
  for Pi-side work, and `docs/agents/RULES.md` is the one set of agent rules for
  GATBOX, cabcrawl and the Tracker (GATBOX owns it; the others vendor it).

## Components
- `bootstrap/gatbox-bootstrap.sh` in the repo: **the way a Pi gets set up.** It
  installs straight from the checkout (a MANIFEST of repo file → installed path),
  writes only what differs, restarts only what changed, `--check` shows what a run
  would change. Re-runnable and offline-safe. Change the repo, then re-run it; never
  hand-configure a Pi. (The old self-contained script with `payload()` heredocs is in
  `docs/history/`.)
- **Rail flight recorder (shipped, Phase 1)**, all installed by the bootstrap:
  - `gatbox-raillog` (systemd `gatbox-raillog.service`, root): sigrok → one CSV per
    contiguous session and dial mode in `/var/log/gatbox/rail_YYYYmmdd_HHMMSS.csv`,
    current session path in `/run/gatbox/current`, ACT LED blinks ~1 Hz per sample.
    CSV: `iso_time,epoch,value,unit,flags,uptime_s` plus `# clock=`, `# mode=`,
    `# profile=`, `# window=`, `# alarm_hi=`, `# machine=` and `# mark=` lines.
    `uptime_s` is monotonic: use it for durations.
  - `gatbox-status` (`-f` = live follow) · `gatbox-rail-report` (Python; excursions,
    power cycles, suspect glitches, gaps, clock steps, house-style PNG).
- `gatbox-web` (Python stdlib, one server on port 80, sandboxed): the phone view,
  the JSON API + live stream under `/api/`, and the dashboard at `/dash/`
  (`web/dash/`: vanilla HTML/CSS/JS, no framework, synthwave tokens). Nine tabs; on
  the 7" the nav runs the full height beside the header so they fit at 56 px:
  - METER: live reading, profiles, the over-voltage alarm, marks, saved readings;
  - SESSIONS: reports and zoomable charts;
  - MACHINE: the roster card, add machine, ROM chips from MAME;
  - LIBRARY: games, the manual viewer, the spec sheet, sync conflicts;
  - SYSTEM (TOUCH TEST, software), DEVICES;
  - DUMP: T48 reads, and BURN;
  - DISK: READ, WRITE, RESTORE, FORMAT, MAME CHECK, FILES, the swap checklist,
    records;
  - LOGIC: capture, CLIP CHECK, the clip map with the analyzer's limits, the
    captures list, the waveform, CHECKS / READINGS / MEASURE / DECODE / INFO, and
    (v3) TRIGGER, KNOWN GOOD, COMPARE and RECORD.
- **Jobs** follow one pattern: gatbox-web writes a request into a spool, a path unit
  starts the job under its own user with only the devices and folders it needs.
  `gatbox-dump` (the T48: read twice → MAME romident → `/srv/gatbox/roms`; `--burn`:
  blank check → write + verify → 2 read-backs → `burns.jsonl`), `gatbox-disk` (the
  disk jobs), `gatbox-logic` (scan, capture, clip check, edits, import into
  `/srv/gatbox/logic/<slug>/`, and `report`, which writes nothing), `gatbox-fetch` (FIND A MANUAL), `gatbox-mame-roms`
  (each game's chips from `mame -listxml`).
- **Services:** `gatbox-scand` (the EY-H2 scanner: roster slug → machine,
  `GATBOX:MARK`, `GATBOX:NEW`), `gatbox-browse` (the drive browser, socket-activated,
  no network), `gatbox-sync` (the hubs and the archive, on a timer),
  `gatbox-disk-send` (images, and from v3 LOGIC captures, to the archive, on a timer). `gatbox-manuals` is a CLI
  the owner runs (the floor's documents into `/srv/gatbox/manuals`).
- `archive/`: the archive server (stdlib, its own Debian 13 container).
  `tools/gatbox-logic-desk`: the LOGIC tab and job on a laptop, for a job away from
  the Pi.
- `firmware/` (planned; not in the repo yet) — two targets:
  - **Stick injector** — Pico (RP2040/RP2350) USB-host → JAMMA control injector.
    Arduino-Pico core + Adafruit TinyUSB (host mode). Ref: `gatbox_stick_injector.cpp`.
  - **Bus driver mainboard** (planned) — RP2350B module (Olimex PICO2-XL or
    Waveshare Core2350B; **A4-stepping silicon only** — earlier steppings have the
    E9 GPIO pull-down erratum). Drives 74LVC4245A transceivers for C.A.T.-style
    active bus tests. Per-CPU pods are **passive** pin-remap cards; all logic lives
    here. V1 scope: DIP-40 **6502 and Z80** only. 68000 = v2 (FPGA).

## Tech stack & conventions
- Dashboard: plain HTML/CSS/JS. NO build step, NO framework, NO CDN, NO
  localStorage / sessionStorage / IndexedDB / cookies — state lives in JS memory.
- Firmware: Arduino-Pico (earlephilhower) + Adafruit TinyUSB host. C++.
- Backend: the existing `gatbox-web`, grown (Python stdlib, systemd, DynamicUser).
  FastAPI only if a concrete wall appears, and ask the owner first. Call the
  CLIs/libraries below — don't reimplement.
- Pi shell tooling: bash, `set -u`, no per-sample forks in hot loops; shellcheck-clean.
- Python on the Pi: apt before pip (Trixie blocks system-wide pip, PEP 668); ask
  before adding a venv.
- Indent 2-space JS/HTML, 4-space Python. Comment the hardware-facing code.
- UI, copy and code comments follow the antislop skills in `.claude/skills/`, with
  `DESIGN.md` as the direction.

## Design tokens (match these in any UI)
- Aesthetic: synthwave cyberpunk — neon on a deep violet gradient base (not
  flat near-black), scanlines, mono type. Glow via `text-shadow`/`box-shadow`
  in the accent colors below, used with restraint (badges, active states,
  headline edges) rather than blanket-applied.
- Palette: bg `#150a28`, bg2 (gradient top / recessed surfaces) `#1f0f3d`,
  panel `#1f1240`, panel border `#3d1e6b`, magenta/hot-pink (primary accent)
  `#ff2e9f`, cyan (secondary accent) `#7dfaff`, lime/mint (OK/pass) `#5ef2b0`,
  red/coral (trip/danger) `#ff4d6d`, amber (warn) `#ffb74d`, text `#ece3ff`,
  dim `#9080b0`.
- Body background is a gradient (`linear-gradient(180deg, bg2, bg)`), not a
  flat fill — that's the synthwave tell vs. the older flat-black direction.
- Fonts: display **Chakra Petch**, mono/body **Share Tech Mono** (unchanged), served
  from the Pi.

## Hardware the software drives
**Owned today:** Pi 5 4GB + Active Cooler, T48 (firmware 01.1.32, minipro 0.7.4),
UT61E + UT-D02 + PL-2303, Eyoyo EY-H2 barcode scanner, Waveshare 7inch HDMI LCD (C),
RTC coin cell (non-rechargeable: never enable charging), XinTop XT-U33502 IDE/SATA USB
dock (own PSU), a 4 TB WD external drive (bus-powered: the image store), UUGear MEGA4
(on its own 5 V supply), a Waveshare USB 2.0 hub HAT, a 12 V buck converter for
cabinets without an easy AC plug (make and rating not recorded: read them off it
before anything relies on them), and an FX2 logic analyzer (a Saleae Logic clone from
Amazon, arrived 2026-12-06, $19.99 paid). CF cards go through the CF-to-IDE adapter on the dock for now. Everything else below is **planned,
not purchased**. Don't write code that assumes it's attached, and don't tell the
owner to test against it.
- EPROM: XGecu T48 via `minipro`, exact part names only (never auto-detected). The
  dashboard reads, and burns a blank chip, armed at the Pi (a 3 s hold on the 7″ for
  now, a physical ARM button later), blank-checked, verified.
- Logic: the FX2 analyzer through sigrok (`fx2lafw`, firmware from
  `sigrok-firmware-fx2lafw`), USB `0925:3881`, 8 channels, TTL / 3.3 V inputs,
  **5.25 V max**, ground first, an unconnected channel reads HIGH. 8 to 24 MHz for
  up to 2 s returned every sample on the Pi (48 M samples is the cap). Captures are
  filed per machine; CHECKS knows the T2 gun ADC's ADC0844 handshake; DECODE runs
  sigrok's decoders (I2C and others).
- Scope / AWG: ADALM2000 (M2K) via libm2k / Scopy. *(planned)*
- DMM: UNI-T UT61E over the **UT-D02 serial optical cable + PL-2303 adapter** —
  sigrok driver **`uni-t-ut61e-ser:conn=/dev/gatbox-dmm`** (udev symlink to the
  ttyUSB node; 19200 7O1). The plain `uni-t-ut61e` HID driver is for the UT-D04
  cable — wrong hardware. **`gatbox-raillog` owns this port**: the dashboard/backend
  reads its CSV (`/run/gatbox/current`, mode in `/run/gatbox/mode`) and never opens the
  serial port concurrently.
  - The link is **one-way**. The meter's dial sets the function; software can only
    detect it (mode = base unit + AC/DC/DIODE) and prompt "SET DIAL TO …".
  - CSV `value,unit` are exactly as sigrok printed them, **SI prefix included**
    (`812.0,mV`, `4.70,kΩ`). Normalize to base units before any math.
  - A machine's window: its confirmed manual limit (the spec sheet, page cited) or
    its own actual window from the field; machine-spec numbers only ever come from a
    manual, and nothing applies until the owner confirms it.
- Disks: the USB dock and the 4 TB store. WRITE, RESTORE and FORMAT are the
  dashboard's disk writes: each checked first (TARGET / RESTORE / FORMAT CHECK),
  armed by a 3 s hold on the 7″, and read back. **The dock's bridge hangs on SMART
  and native-max commands and resets the USB device**: nothing asks a drive behind it
  for them (`hdparm -I` works). **A CF-to-IDE adapter on the dock takes its +5 V from
  the dock's own Molex only.**
- **USB layout (read off the Pi, 2026-12-08):** the top USB 3 port is broken (leave
  it empty). The other USB 3 port carries the MEGA4: the store, the T48 and the logic
  analyzer. A USB 2 port carries the hub HAT (ganged, no per-port switching): the
  meter's PL-2303, the scanner and the dock. The other USB 2 port is the 7" touch.
  The MEGA4's plug is rigid and flexes the Pi's last good USB 3 port: brace it.
- Instrument power: the MEGA4's per-port power switching works (`uhubctl` is
  installed) but isn't used: POWER CYCLE T48 is paused (above).
- Board current + protection: INA226 over I2C; trip a relay (GPIO) on overcurrent. *(planned)*
- Thermal: **InfiRay P2 Pro** (256×192, USB **UVC camera** → V4L2/OpenCV video
  pipeline). *Eventual choice — not yet purchased.* Do NOT build against the old
  MLX90640/I2C plan; that part is superseded.
- Video: GBS-Control (board→LCD upscale; downscale→CRT for 15kHz test patterns). *(planned)*
- Supergun: ArcadeForge MAK Strike V3 (JAMMA). Board under test is ALWAYS external. *(planned)*

## Hard rules / gotchas
- Board under test is external, always. BOARD POWER is a guarded rail — never
  auto-energize it.
- **Never suggest wiring anything from the cabinet to the Pi.** The meter's optical
  link is the only connection. One exception (the owner, 2026-12-22): the logic
  analyzer's hooks on the board under test, in a powered machine. Treat its GND hook
  as the Pi's ground and clip it on the board's logic ground first.
- **The dashboard's only hardware writes are a T48 burn and a disk write** (WRITE,
  RESTORE, FORMAT), each armed at the Pi (a hold through Raspberry Pi Connect's screen
  sharing counts as the Pi's own screen), checked first and verified. sigrok loading
  its firmware into the logic analyzer is not a hardware write, and a capture is a
  read.
- **All Raspberry Pi GPIO are 3.3V-only. No Pi model — Pi 5 included — is
  5V-tolerant.** Anything at 5V (ignition-key aux, JAMMA-side signals) goes
  through a divider / optocoupler / level shifter first.
- Injector safety: JAMMA control lines idle at ~5V; the Pico is 3.3V and NOT
  5V-tolerant. Drive JAMMA contacts through a ULN2803 buffer
  (GPIO HIGH = press = sink line to GND). NEVER wire a GPIO straight to JAMMA.
- Injector reads HID gamepads in **DInput** mode. XInput (Xbox / 8BitDo X-mode)
  needs a separate host driver — prefer DInput.
- Main display is the **Waveshare 7inch HDMI LCD (C)**: IPS **capacitive** touch,
  1024×600, USB HID touch (owned). HDMI, not DSI. DSI breaks the GBS-Control video path. Still design
  big-tap UI for greasy fingers; capacitive won't register most gloves.
- Pi 5 display modes are **KMS**: config.txt `hdmi_*` settings are ignored. Use
  EDID or `video=HDMI-A-1:...` in `/boot/firmware/cmdline.txt`.
- The Pi **keeps the desktop**. Don't switch it to console boot.
- The Pi's ACT LED belongs to `gatbox-raillog` while it runs.
- Signature workflow: dump ROM → verify vs MAME hash → probe the delta (the logic
  analyzer today, the M2K when it arrives).
- QR codes encode the roster **`slug`** (stable, rename-proof). The roster
  (`gatbox-barcade-roster.json`) is data of record shared with cabcrawl: never
  change its schema, and don't build a competing database.
- Multi-platform: Mode A = JAMMA bay (JAMMA / CPS+kick / Neo Geo MVS);
  Mode B = universal patch panel (Atari / Sega Sys32 / pre-JAMMA). Vector games
  (Asteroids, Tempest) need an external vector monitor — out of scope for the LCD.

## Homelab / crash-cart mode
The deck doubles as a Proxmox field-service rig: PiKVM (HDMI+USB capture),
e-ink cluster status, a "war-room" LCD mode (nodes/CTs/ZFS via the Proxmox API),
alert annunciator (ntfy/Alertmanager), and a portable network/Kali diagnostic.
On hold with M8.

## Deep reference
Full spec, schematics, BOM, phases, fabrication: `docs/gatbox-master-guide.html`
(Rev C pending — see the punch list in `gatbox-journal.md`). Pi bring-up and the
rail logger: `gatbox-pi5-starter.md`. Consumer-sale constraints:
`gatbox-manufacturing-plan.md`. In the repo: `BRINGUP.md` (progress, resume from the
first unchecked box), `docs/plans/` (each feature's spec), `docs/journal/` (the
dated entries), `docs/PI-AUDIT.md` (the end-of-phase-2 hardware audit). Keep settled
decisions there; this file is the behavioral contract for the code.

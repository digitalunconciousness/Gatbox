# GATBOX: features for the next phase

The owner's picks on 2026-11-17, from a list written at the end of phase 2. Each one gets its own plan note and the owner's OK
before any code, as every milestone has. As of 2026-12-09 four are built, merged and installed, and three are still to start.
The owner added a fourth on 2026-12-10: a GATBOX image and an installer.

## Built

**An audit log of every hardware write: WRITES** (built 2026-12-08, merged #110, installed 2026-12-08). SYSTEM → "Hardware writes"
lists every burn (`burns.jsonl`, written by gatbox-dump) and every disk WRITE, RESTORE, FORMAT and HOLES pass
(`<store>/writes.jsonl`, written by gatbox-disk), newest first, with a filter by kind; each row opens its record. It is one
index over the two logs, not a third log. The owner's answers: WRITES lives under SYSTEM, reads stay out of it, and a phone can
read it. Plan: `docs/plans/2026-12-08-write-log-and-records.md`.

**A printable record for every procedure: RECORDS** (built 2026-12-08, merged #110, installed 2026-12-08). RECORD on SESSIONS, the
DUMP tab and the MACHINE fold opens a session's, a dump's or a burn's record, and the same card draws DISK's job record. A
blank on the sheet is a rule to write on; a session's blanks are what was found, what was done, and the tech. A phone prints it
black on white; the 7" has no PRINT. Same plan note as WRITES.

**An image integrity sweep** (built 2026-12-08, merged #111, follow-ups in #112, installed 2026-12-08). `gatbox-disk-sweep` wakes
every 4 hours and re-hashes each stored image against its sidecar's SHA-256 once a week, and runs `chdman verify` on the CHDs.
It reads only, and stops for any disk job. The DISK tab's store line shows the result, each image carries its last check (a
MISMATCH says not to write it), and SYSTEM has an Image integrity tile with SWEEP NOW on the Pi's own screen. The archive sweeps
its copies too: a damaged copy there is kept aside, and the deck sends it again when its own copy matched at the last check.
The first complete pass (2026-12-08 and 09): all nine images on the Pi matched, at 91 to 108 MB/s, and the CHD verified; the
archive checked 387 files and images, all good.
Plan: `docs/plans/2026-12-08-sweep-and-fixtures.md`.

**A test-fixture library: REFERENCES** (built 2026-12-08, merged #111, installed 2026-12-08). A segment on the DISK tab: MARK a stored
image as known good (its sidecar only), the CHDs beside them, and CHECK AGAINST THE REFERENCES, a disk job that reads a drive
once and answers MATCHES, DIFFERS (where, and whether it reads as the game's own writes) or NO REFERENCE. It writes nothing.
It checks against the FOR machine's references, or every one for NOT ARCADE. One change from the idea above: the owner decided
a reference needs no MAME CHECK result. Same plan note as the sweep.

Left on these four: a look at SYSTEM and DISK on the 7".

## Still to do

**Power-loss indicator.** In a cabinet the Pi runs from a 12 V buck converter, and nothing tells it when the converter's
input sags or drops. A voltage reading on the converter's input, logged beside the rail readings, would show whether a
glitch in a session was the cabinet's supply or the Pi's. *Needs hardware that isn't owned yet:* a divider (or an isolated
sense) from the 12 V side onto a 3.3 V input (hard rule 7), and the converter's make and rating read off it first
(CLAUDE.md). The plan starts with that part list; no code assumes it before then.

**Session templates.** A preset per machine or platform (the rail limits, the dial modes to expect, the usual marks), so a
new session starts with the right window and the 7" says which mode to set next.

**Help on each tab.** One short line per tab on the 7", in the owner's words, saying what the tab is for and what to press
first, so the screen explains itself without the manual.

**A GATBOX image and an installer** (the owner, 2026-12-10). A card image built from this repo that is flashed the way
Batocera's is (gnome-disks, Imager or Etcher) and fills the card on first boot; an installer at first boot with a Recommended
install and a Custom one, as granular as it can be; and a boot splash of an arcade machine coming to life. The pieces, in the
order proposed:
1. ⏸ A fresh-card test of today's bootstrap on a new SD card (the working card set aside, the 4 TB store unplugged, no
   hub or archive tokens copied over). What the new card lacks afterwards is the list the installer has to ask for.
2. Per-component switches in the bootstrap, the logger always on, with the dashboard hiding the tabs that are off. Useful
   before any image: a re-run adds or removes a component.
3. The splash: a short Plymouth animation at 1024×600 in the design tokens. It changes `cmdline.txt` and the initramfs, so
   rule 5 applies, and it must not make boot slower.
4. The image, built with Raspberry Pi's rpi-image-gen running the bootstrap itself, so there is still one install path
   (rule 4). Built from a fresh clone, never from a checkout holding git-ignored site data.
5. The installer, on the 7" or on a phone joined to the GATBOX hotspot (phase 5's Wi-Fi join flow). Recommended installs
   everything and offers the hardware steps for what is plugged in; Custom is a switch per component with its dependencies
   ticked for you (the drive browser needs disk imaging, the sweep needs a store). Then Wi-Fi, hostname, user, timezone,
   hubs, archive and the store, all site config and never in git, and a summary before anything is applied. The EEPROM's
   5 A setting lives on the Pi, not the card, so first boot shows it and then applies it.

Hers to decide: who the image is for (Pi firmware, MAME and minipro travel in it, so sharing it brings their licences), the
full desktop or a stripped kiosk (CLAUDE.md says keep the desktop, and Raspberry Pi Connect's screen sharing must keep working
for the holds), updates by git and the bootstrap or by reflashing with a Batocera-style data partition kept, and who makes the
splash art. Each piece gets its own plan note and her OK first.

**LOGIC, fully featured** (the owner's question, 2026-12-10: "what features can we add to make it really fully featured?").
v3 built the four gaps the v2 review named (below). What else would make the tab a complete bench instrument, grouped by
what it is for. Each is a plan note and her OK first. The analyzer's own limits stay: 8 channels, TTL or 3.3 V inputs
(5.25 V at most), 24 MHz for 2 s on the Pi; anything faster or analog needs hardware that isn't owned.
LOGIC v4 (`docs/plans/2026-12-22-logic-v4.md`, a plan; the order is hers, 2026-12-22) takes 1 to 4 and the CSV and VCD
half of 10, after the beginner side `PHILOSOPHY.md` asks for.

*Finding the fault faster*
1. HUNT: capture again and again until a check fails or a READINGS bit changes, and keep that capture and the one before
   it. TRIGGER waits for an edge; HUNT waits for a wrong answer, which is what an intermittent board needs.
2. Pattern triggers: two or more lines at once (a chip select low and /WR falling). sigrok's `--triggers` takes a list, so
   this is mostly the picker.
3. Glitch and pulse-width search: every pulse on a line shorter than a width she sets (a datasheet's minimum), listed and
   one tap from the waveform.
4. Overlay: the known-good capture drawn faintly under this one, lined up on the trigger or the first reference edge.

*Reading the board*
5. A bus lane on the waveform: the data lines drawn as one row of hex values at each strobe, beside the decoders.
6. Saved decodes: a decoder and its settings kept in the sidecar, so the capture reopens decoded and its words can be
   searched across the archive.
7. Notes on the waveform: a marker and a few words at a time ("/WR stops here"), kept in the sidecar and listed on the
   RECORD.
8. Chip pinouts: a chip's pins from a datasheet she names (rule 12), so the clip map starts from "U12, a 74LS245" rather
   than a blank, and the preset's pins say which leg each clip goes on.

*Keeping the record*
9. A picture of the waveform on the RECORD (the window on screen, as a PNG), so the printed record shows what was seen.
10. Export as CSV or VCD for other tools (sigrok-cli writes both) and a PNG of the view.
11. A capture's record sent with a hub's work order, the way a rail session's trace goes now. This adds to contract v1,
    so it is an additive change on both sides, like phase C.
12. The rail session beside the capture: a capture made while a session runs on the same machine shows the rail reading
    at that moment (both carry the time).
13. Trends: one check's latency over every capture of a machine, so a part drifting shows before it fails.

*At the bench*
14. A test-signal button on SYSTEM: the GPIO17 square wave the sticker and trigger checks use, without typing Python.
    Driving a pin from the dashboard is a new kind of output, so it is hers to decide under rule 6, and rule 7 holds
    (3.3 V, gpiozero; GPIO17 is the MARK button's chosen pin).
15. Guided procedures: a preset's steps (clip these lines, CLIP CHECK, capture at this rate with this trigger) walked
    through on the 7", ticking themselves the way DISK's SWAP checklist does.

## Done outside this list

- **LOGIC**, the logic analyzer as the ninth tab: built 2026-12-07 (#107), installed on the Pi 2026-12-08. The first capture
  on the 7" and the import of the laptop captures are done (the owner's word, 2026-12-22). Plan: `docs/plans/2026-12-07-logic.md`.
- **LOGIC v2**, what the T2 gun board's job showed the tab lacked: checks and READINGS by signal name, the T2 presets,
  5 s and 10 s captures, CLIP CHECK and the channels labelled 1 to 8. Merged 2026-12-10 (#115) and installed that day; the
  sticker check on the GPIO17 test signal is done (her word, 2026-12-22). Plan: `docs/plans/2026-12-09-logic-v2.md`.
- **LOGIC v3**, the four gaps from the v2 review: KNOWN GOOD and COMPARE, a capture's RECORD, TRIGGER on an edge, and
  captures sent to the archive. Merged 2026-12-11 (#117); installed, and its Task 0 done (her word, 2026-12-22).
  Plan: `docs/plans/2026-12-10-logic-v3.md`.
- **POWER CYCLE T48** through the MEGA4: the design note and uhubctl in the bootstrap (#106). Paused: the cycle test of
  2026-11-22, on a bus-powered MEGA4, tripped over-current on every port and dropped the store.
  Plan: `docs/plans/2026-11-22-mega4-t48-power-cycle.md`.

## Punted, on hold beside M8

Recorded in BRINGUP next to M8. Not started, not asked about, until the owner brings one up.

- **A physical ARM button.** Hard rule 6 names it as the later replacement for the 7" hold.
- **A GPIO MARK button.** Deferred since 2026-09-28: the momentary button is owned and its pin is chosen (BRINGUP), and it waits for an enclosure to mount it in.
- **SMART reads on a path that isn't the dock's bridge.** The XinTop dock resets on SMART commands (2026-11-14).
- **A search page on the archive** across games, manuals and images.
- **A phone status page with sign-in**, behind the archive's Cloudflare Access.

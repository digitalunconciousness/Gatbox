# WRITES and RECORDS: one log of the hardware writes, and a printable record for every procedure (design note, 2026-12-08)

Two of the owner's picks for the next phase (`docs/FEATURE-IDEAS.md`, 2026-11-17), taken together on 2026-12-08: "an audit
log of every hardware write" and "a printable record for every procedure". They share their data: every line of the log is a
job, and each job's record is the page you print. Nothing here changes system config or writes to hardware.

## What the deck writes down today

| Job | Where it is recorded | Written by | gatbox-web reads it today |
|---|---|---|---|
| BURN (T48) | `/srv/gatbox/roms/burns.jsonl`, one line per burn, verified or stopped | gatbox-dump | yes (`romsync.burns()`, keyed `burn:…`) |
| DUMP (T48, a read) | `/srv/gatbox/roms/<machine>/<label>_<sha1:8>.json` sidecar | gatbox-dump | yes (`romsync.dumps()`, keyed `dump:<folder>/<name>`) |
| WRITE, RESTORE | `<store>/writes.jsonl` (`restore: true` for a RESTORE), verified or stopped | gatbox-disk | yes (`disks.writes()`) |
| FORMAT | `<store>/writes.jsonl`, `op: format` | gatbox-disk | yes |
| READ, IMPORT (reads) | the image's sidecar in the store | gatbox-disk | yes (`/api/disk/record`) |
| HOLES | **nowhere**: the job's `status.json` only, gone at the next job | gatbox-disk | no |
| A rail session | the CSV's header and `# mark=` lines; the report is computed | gatbox-raillog | yes (`/api/rail/sessions`, `/pdf/…`) |

Each line carries what the job knew: the image and its SHA-1, the part or the drive (model and serial from udev), the machine,
the arm's time, the result and why a stopped job stopped. Two gaps: HOLES leaves nothing behind, and `writes.jsonl` lives on the
store, so with the store unplugged the disk writes can't be listed (a disk write can't run without the store, so none is lost).

## WRITES: the log

**An index over the logs that exist, not a new file.** That is how the pick describes it ("one index over them"), and it keeps
one writer per log: gatbox-dump for burns, gatbox-disk for the store. gatbox-web merges them when asked.

- `gatboxlib/writelog.py` (pure): `entries(burn_lines, store_lines)` → one list, newest first. Each entry: `kind` (BURN,
  WRITE, RESTORE, FORMAT, HOLES), `epoch`, `result` (verified / stopped + the reason, and whether anything was written),
  `target` (the part and the programmer for a burn; the drive's model, serial and size for a disk job), `image` (name, SHA-1),
  `machine`, `armed` (when the hold armed it), and `record` (the id of its record, below). A line that isn't JSON is skipped,
  as `disks.writes()` does now.
- **HOLES gets a line:** `gatbox-disk holes` appends `{"op": "holes", …}` to `writes.jsonl` beside the others (the images it
  looked at, the room freed, any it couldn't change). From then on only; earlier passes left nothing to recover.
- `GET /api/writes?kind=&limit=` (gatboxweb/writelog.py), read-only. When the store isn't mounted, the burns still list and the
  reply says the disk writes are on the store.
- **Where:** SYSTEM → WRITES on the 7" (a tile on SYSTEM opens the list), newest first, a filter by kind, each row tappable to
  its record. A phone sees the same list.
- **"From which screen":** every arm is the Pi's own screen (loopback), and a hold through Raspberry Pi Connect is that same
  screen (rule 6, 2026-11-17), so the deck cannot tell them apart. The log says "armed on the Pi" and adds no column that would
  always say the same.

## RECORDS: a printable record for every procedure

The DISK tab's job record (`/api/disk/record`, the bench procedure's Appendix B) is the pattern: sections of rows from what the
deck wrote down, a row the deck doesn't know left blank to write in by hand, printed from a phone (PRINT OR SAVE AS PDF; the 7"
has no printer, so no button). It stays exactly as it is (rule 14).

- `gatboxlib/records.py` (pure): one builder per kind, each returning `{title, sections: [{title, rows: [{label, value, at, ok}]}]}`,
  the shape `/api/disk/record` already returns.
- `GET /api/record?kind=&id=` for the new kinds:
  - **session** (id: the CSV's name): machine, start and end (and the clock: ntp, rtc or unverified), the window and where it
    came from, the dial modes it saw, the marks, power cycles, excursions and suspect glitches (the report's own numbers), and
    blanks: what was found, what was done, tech.
  - **dump** (id: its `dump:` key): part, label, machine, size, SHA-1, CRC32, MAME's answer, reads compared and identical,
    blank, pin and ID checks, programmer, date and clock; blanks: where it sits on the board, the label on the chip.
  - **burn** (id: its `burn:` key): image and SHA-1, size, part, VPP, machine, blank check, armed, result (or why it stopped),
    programmer, the order it was for; blanks: the socket it went into, whether the board ran with it.
  - **write / restore / format / holes** (id: the line's epoch): what the line holds, as WRITTEN TO A DRIVE does now; a WRITE's
    image links to that image's own job record.
- **On the dashboard:** a RECORD button where each procedure already lives: a session on SESSIONS, a dump or a burn on DUMP, and
  every row of WRITES. One renderer for all of them: the job record's card, moved out of the DISK code so every tab uses it,
  with the same print view (black on white, a blank is a rule to write on). The print class becomes a shared one; DISK's own
  print keeps working.

## Risks

- **The log is only as whole as its sources.** A burn line goes missing only if gatbox-dump can't append to `burns.jsonl` (today
  that is one line in the journal); a disk line only when the store isn't mounted, which no disk write allows. Said on the
  WRITES page. Worth adding: a burn whose line couldn't be written says so in its status too, so the 7" shows it.
- **Time:** every record shows epochs in the browser's zone, as RECORDS does; burn lines carry a local-offset date too, which
  is never shown raw.
- **No new writer and no new permission:** gatbox-web already reads `burns.jsonl`, the dump sidecars, `writes.jsonl` and the
  CSVs. The only new write is the HOLES line, from the job that already writes `writes.jsonl`.
- **Rule 14:** `/api/disk/record`, `/pdf/…` and every existing URL stay as they are; the new routes are additions.
- **The logger:** untouched. A session record reads the CSV like the report does.

## Tests

- `tests/test-writelog.sh` (new): the merge from fixture logs (burns verified and stopped, a WRITE, a RESTORE, a FORMAT, a
  HOLES line, a broken line), newest first, the filter, the store-unmounted reply; each record builder against fixtures (an
  invented rail CSV for a session, a dump sidecar, a burn line, each disk op), with blanks where the deck doesn't know. The
  09-25 CSV isn't in the repo, so the session's CSV is invented.
- `tests/test-disk.sh`: HOLES appends its line, and a stopped HOLES says why.
- `tests/test-dash.py`: SYSTEM → WRITES on the 7" and a phone; a record from SESSIONS, from DUMP and from a WRITES row; the
  print view on a phone (black on white, blanks as rules); no print button on the 7"; the DISK job record unchanged.
- Screenshots: the 7" and a phone, for each new view.

## Questions for the owner

**Answered 2026-12-08: "OK on the note, go with your recommendations."** WRITES goes under SYSTEM; reads stay out of the
log; the session record's blanks are what was found, what was done and tech; WRITES and every record are readable from a phone.

1. **WRITES under SYSTEM?** (Recommended: a tenth tab won't fit beside the nine at 56 px, and SYSTEM already holds the deck's
   own facts.) The alternative is DEVICES.
2. **Reads in the log too?** (Recommended: no. WRITES is the hardware-write log; dumps, READs and IMPORTs get their records on
   their own tabs.)
3. **The session record's blanks:** "what was found", "what was done", "tech". Any others you write on a job sheet?
4. **Readable from a phone?** (Recommended: yes. It's read-only, and a phone is how a record gets printed. FILES stays the one
   Pi-only view.)

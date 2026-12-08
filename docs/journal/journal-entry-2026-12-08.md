## 2026-12-08: LOGIC merged and installed
- CI failed one check on the LOGIC pull request: on the 7″, the FOR button beside CURRENT read "FOR: / Gauntlet…" instead
  of the machine's whole name. The runner falls back to a wider font than the build container does, and the Pi's own
  Chakra Petch is wide as well, so the container's run had passed by luck. CURRENT now uses FOR's 15 px text and padding,
  which leaves the name two full lines. Checked in the runner's fallback font (the old CSS failed the same check, the new
  one passed) and in the Pi's pinned fonts before the push. CI then passed.
- The owner OK'd the system-config diff (the firmware package, the `gatbox-logic` user and group, the capture folder and
  spool, the path and service units, gatbox-web and the owner joining the group), merged the pull request and installed it
  on the Pi.
- The bench's USB layout was read off the Pi the same day: the analyzer now sits behind the MEGA4 with the store and the
  T48, not straight on the Pi as in Task 0, and the MEGA4 has its own supply. Task 0b's capture rates were read with the
  analyzer on the Pi, so the first capture through the hub is a check of those too.
- Next: the checks after the install, a first capture on the 7″ at 24 MHz (the first time the job uploads the analyzer's
  firmware inside its own sandbox, and the first time through the MEGA4), and importing the 12-06 T2 captures from the
  laptop.

## 2026-12-08: WRITES and RECORDS
- The owner's next two picks, taken together: an audit log of every hardware write, and a printable record for every
  procedure. They share their data: each line of the log is a job, and each job's record is the page that gets printed.
  Design note: `docs/plans/2026-12-08-write-log-and-records.md`.
- Her answers: WRITES goes under SYSTEM (a tenth tab won't fit beside the nine at 56 px); reads (dumps, disk READs and
  IMPORTs) stay out of the log and keep their records on their own tabs; the session record's blanks are what was found, what
  was done and tech; and a phone reads WRITES and every record, since a phone is how a record gets printed.
- WRITES is an index, not a new file: gatbox-web merges `burns.jsonl` (gatbox-dump's) and the store's `writes.jsonl`
  (gatbox-disk's) newest first, with a filter by kind. With the store unplugged only the burns list, and the page says why.
- HOLES used to leave nothing behind once the next job started. It now appends its own line to `writes.jsonl`: the images
  it looked at, the room freed, and why it stopped if it did. A burn line now records whether anything was written, and a
  burn from the terminal records that its part name was typed.
- RECORD buttons on SESSIONS, the DUMP tab and the MACHINE fold, and on every WRITES row. One card draws every record,
  DISK's job record included, and a phone's PRINT OR SAVE AS PDF prints the card alone in black on white, each blank a line
  to write on. A WRITE's record links to the record of the image it put on the drive, while that image is still in the store.
- Found on the way: the MACHINE fold's dump CHECK opened `undefined/<file>`. Fixed.
- Built on `write-log`, not installed. No system config: three new Python files go in through the bootstrap.
- Next: the owner's review and merge, the install, and a look at SYSTEM → WRITES on the 7″. The LOGIC first capture is
  still to come.

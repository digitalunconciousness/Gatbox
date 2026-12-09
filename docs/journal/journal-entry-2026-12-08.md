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

## 2026-12-08: the integrity sweep and REFERENCES
- The owner's next two picks, taken together: an image integrity sweep and a test-fixture library. A reference image is only
  worth checking a card against if its own bytes are still the ones read, so both re-read images against the SHA-256 kept
  when they were read. Design note: `docs/plans/2026-12-08-sweep-and-fixtures.md`.
- Her answers: each image re-hashed once a week (the sweep looks every 4 hours and checks only what is due, so a store that is
  often unplugged still gets checked); a damaged copy on the archive is sent again by the deck on its own when the deck's copy
  matched; CHECK AGAINST THE REFERENCES uses the FOR machine's references, all of them for NOT ARCADE; a reference needs no MAME
  CHECK; and a SWEEP NOW button on SYSTEM ("a sweep now button in the settings could be good").
- Task 0 on the Pi: the store is behind the MEGA4 at 5000M, ext4. Nine images, about 324 GB as files and 169 GB on the drive
  (RUSH2049's 149 GB image takes 1.8 GB: the rest are holes). Two 75 GB images, `simpsons/TEST2` and `unassigned/wd800jd-test`,
  end in the same eight digits of SHA-1, so they are most likely the same bytes stored twice. Nothing here deletes either; the
  choice is hers.
- Task 0's timings: `sha256sum` of CARDGL's 15 GB image (no holes) took 3 min, 18 s of it CPU, and printed the SHA-256 in
  its sidecar: about 5 GB a minute (83 to 89 MB/s), twice the 11-16 rate, the drive setting the pace. RUSH2049's 149 GB
  image ran 1 min 31 s on 71 s of CPU before it was stopped: its holes cost CPU, not the drive. A first sweep reads the
  store's 169 GB of data in about 33 minutes. The sweep's journal line now gives each matched image's size, the part on
  the drive and the rate. `chdman verify -i` of the CarnEvil CHD (1.6 GB) printed
  "Overall SHA1 verification successful!" and exited 0, which is what the sweep reads as good.
- The deck's sweep is its own job and user, reads the store and nothing else, and stops whenever a disk job is queued. An image
  that differs is read again before it is called a MISMATCH; two reads that disagree are their own answer (the drive or its
  link is failing). The DISK tab says INTEGRITY on the store line and the last check on each image, and an image that failed
  says not to write it and whether the archive's copy matches.
- REFERENCES is a segment on DISK. MARK changes the image's sidecar only; the check reads a drive once and answers MATCHES,
  DIFFERS (with where, and whether it looks like the game's own audit writes) or NO REFERENCE. A reference whose own last check
  failed is left out of every check, saying why.
- The archive sweeps its copies the same way, a disk image that fails is moved aside and kept, and the deck sends it again or
  holds it and says why.
- Built on `sweep-fixtures`, not installed. It needs system config (a user, a spool, three units, two lines in gatbox-web's
  unit; two units on the archive), shown in the pull request; she OK'd it the same evening.
- Next: the merge, the install on both sides, and a first SWEEP NOW on the 7″.

## 2026-12-08: the sweep installed, and its first runs
- Merged (#111, then the follow-ups in #112) and installed on both sides the same evening: the bootstrap on the Pi,
  `archive/install.sh` in the archive's container. Each timer had passed its after-boot delay, so each sweep started as
  soon as it was enabled. Times below are UTC.
- The Pi, 20:56 to 21:28: eight images matched their sidecars. Images that are nearly all data read at 91 to 108 MB/s
  (CARDGL 16.0 GB in 168 s; `simpsons/TEST2` 80 GB in 14 min), a little faster than Task 0's `sha256sum`. RUSH2049's
  160 GB image, 1.8 GB of it on the drive, took 196 s. 6 min 28 s of CPU for the run.
- At 21:27:55 a disk job was queued (a FORMAT CHECK, the start of her FORMAT and RESTORE hardware test) and the sweep stopped ten minutes into `unassigned/wd800jd-test`, saying so, which is
  what it is for. The next run reads that image again from its start and then verifies the CarnEvil CHD.
- The archive, 20:55 to 21:21: "387 checked, all good". Nothing was moved aside.
- Next: that next run (the last image and the CHD), a look at DISK and SYSTEM on the 7″, and the duplicate pair
  (`TEST2` and `wd800jd-test`), hers to decide.

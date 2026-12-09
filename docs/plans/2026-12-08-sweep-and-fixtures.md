# The image integrity sweep and the test-fixture library (design note, 2026-12-08)

Two of the owner's picks for the next phase (`docs/FEATURE-IDEAS.md`, 2026-11-17), taken together on 2026-12-08: "an image
integrity sweep" and "a test-fixture library". They lean on each other. A reference image is only worth checking a card against
if its own bytes are known to be intact, and both features work by re-reading images against the SHA-256 recorded when they were
read. Nothing here writes to a drive.

**Status: built 2026-12-08 on `sweep-fixtures`, merged that evening (#111), installed on the Pi and the archive the same evening; first complete pass 2026-12-09, everything good (BRINGUP).** The owner's answers are under Questions. She OK'd the
system-config diff (System config, below) on 2026-12-08; the install is the bootstrap from main. Progress is in BRINGUP.md.

## What the deck and the archive do today

| Piece | What it holds | Checked when |
|---|---|---|
| A stored image | `<store>/<machine>/<label>.img` and its sidecar: `sha1`, `sha256`, `bytes`, `fingerprint` (the first 64 MiB), `mame` (MAME CHECK's answer), `archive` | READ and IMPORT hash it as they make it. After that, only WRITE and RESTORE check it, against its checksum, before their first byte: 32.7 min for the 80 GB image on 2026-11-16 (40.8 MB/s, USB 2, before its zero blocks were holes) |
| `_chd/` on the store | The owner's MAME CHDs. MAME CHECK compares a stored image with its machine's MAME disks, through `chdman` | Never on their own. chdman reads them when MAME CHECK runs |
| A drive or card in the dock | Nothing until it is READ. A READ of bytes the store already has makes no second copy and says which image it is (`also_read`) | Only by READing it in. Telling whether a card is a known-good one, or where it differs, is done by hand |
| The archive's copy | `/srv/archive/stored/<sha256[:2]>/<sha256>.img`, named by its SHA-256. Manuals and ROM images in the file store, named the same way | Once, on arrival: the whole file is read back and must hash to its name. Never again |

So a bad sector on the store is found at the worst moment: when the image is wanted for a WRITE. On the archive it isn't found at all.

## The sweep

### On the deck

- **`gatbox-disk-sweep`** (`tools/`), started by its own timer. It follows `gatbox-disk-send`'s pattern: its own user in the disk
  spool's group (to read the images, and to see a disk job queued), the store read-only, no network, no devices, `Nice=19` and idle
  I/O. Its one write is its own state, `/var/lib/gatbox-disk-sweep/state.json`, which gatbox-web reads. It writes nothing to the
  store, a sidecar or an image.
- **What it checks:** each image's bytes against the SHA-256 in its sidecar, and its size against the sidecar's `bytes`; each CHD in
  `_chd/` with `chdman verify` (the CHD's own checksums). A hole reads as zeros, so a sparse image hashes the same as before: its
  holes cost CPU, not the drive.
- **Each image's result:** `match`; `mismatch` (the bytes changed: a bad sector, or the file was changed); `unreadable` (a read
  error, and where); `size` (the file isn't the sidecar's size); `gone` (the sidecar is there and the image isn't). A read error is
  tried again at the next run before it's shown as a problem: the MEGA4's plug dropped the store's USB 3 link once (2026-12-07).
- **When:** each image is due when its last check is older than the interval (Q1: a week). The timer starts a run some hours after
  the last one ended (as disk-send's does), and a run checks only what is due, the longest-unchecked first. An unplugged store means
  nothing runs; its images are checked the next time it's in.
- **It gives way.** A disk job queued or running stops it at once (disk-send's `disk_job_waiting()`), and the image it was on stays
  unchecked, not failed. It never takes the disk job's lock, so it can't hold up a READ or a WRITE.
- **A mismatch changes nothing.** The image stays where it is, and WRITE's own check still refuses it before the first byte. The
  DISK tab says what was found and what to do.
- **The logger** is untouched, and the sweep runs at idle priority (rule 3).
- **Time:** on the MEGA4's USB 3 port (12-08) an image with no holes reads at about 5 GB a minute, twice the 11-16 rate (Task 0,
  below); an image with holes reads only its data from the drive.

### On the archive

- **`gatbox-archive sweep`** and `gatbox-archive-sweep.{service,timer}` in the archive's container, installed by
  `archive/install.sh`: each stored disk image and each file in the file store (manuals, ROM and dump images) re-hashed against the
  SHA-256 that names it, on the same interval, at idle priority. Results in `<root>/sweep.json`.
- **The deck sees it.** `GET /api/v1/disks` (the private listener, the deck's token; not library-v1) gains `checked: {at, state}`
  per image, an addition. gatbox-disk-send keeps it in its own state, and the DISK tab shows the archive copy's last check beside
  the deck's.
- **A damaged copy** is moved to `<root>/damaged/` (kept, never deleted) and leaves the list. Then the deck sends it again on its
  next run, if the deck's own copy matched at its last check (Q2). The other way round, a damaged image on the deck with a good copy
  on the archive, has no way back yet: nothing brings an image down from the archive. The DISK tab says the archive's copy is good,
  and the step to fetch it is a later piece of work.
- The archive's status page gets one line: the last sweep and anything that didn't match.

### Where it shows

- **The DISK tab's store line:** "INTEGRITY: 14 images and 2 CHDs, all match · last check 2026-12-08 03:12 · the archive's copies:
  12 checked, all match". Amber for a read error waiting for its retry, red for a mismatch, each saying what to do.
- **Each image:** "checked 2 days ago: matches", or "MISMATCH, 2026-12-08: its bytes no longer hash to the SHA-256 read on
  2026-11-15. Don't write it. The archive's copy (checked 2026-12-06) matches." On the image list and as a row in its job record
  (RECORDS).
- **SWEEP NOW on SYSTEM** (the owner, Q4: "a sweep now button in the settings could be good"), on the Pi's own screen: a tile with
  the last sweep and the button, which checks every image and CHD, due or not. gatbox-web leaves `now.json` in the sweep's own spool
  (`/var/spool/gatbox-disk-sweep`), and `gatbox-disk-sweep.path` starts the sweep, which removes it as it begins. Pressed while a
  sweep runs, the next one starts when it ends. A phone sees the tile without the button.

## The test-fixture library (REFERENCES)

- **A reference** is a stored image the owner marks as known good ("this card ran the game"), with a note. MAME's CHDs in `_chd/`
  are references already: they are MAME's own disks.
- **MARK AS REFERENCE** on an image (DISK, the Pi's own screen), and UNMARK, go through the disk job as FILE UNDER does, since the
  sidecar is the job's: `"reference": {"at", "note"}`. The image's bytes never change. A reference doesn't need a passing MAME
  CHECK (Q5): many machines have no MAME disk. The list shows the MAME answer beside each.
- **REFERENCES on the DISK tab**, by machine: each reference's label, media, size, SHA-256, MAME CHECK's answer (or MAME CHECK to run
  it), its last sweep check and its note, with the machine's MAME CHDs beside them.
- **CHECK AGAINST THE REFERENCES**, on a drive in the DISK list: one button. The disk job reads the drive once, read-only (O_DIRECT,
  as TARGET CHECK and the read-backs read), and hashes as it goes at each reference's size: a reference image by its SHA-256, a
  MAME CHD by its data SHA-1 over its logical size. Then one of:
  - **MATCHES** the reference, exactly over its bytes. A drive bigger than the reference is read only as far as the reference
    goes, and the answer says how much of the drive wasn't read;
  - **DIFFERS**: a second pass against the reference of the drive's size says how many places differ and where, the way MAME CHECK
    says it (`chd.differences`), with WRITE THE REFERENCE beside it. That opens the usual WRITE with the reference picked: TARGET
    CHECK, the hold and two read-backs (rule 6 as it is);
  - **NO REFERENCE** for that machine and size, said as such.

  It stores nothing and writes nothing but the job's status. READ is still how a copy of the drive is kept.
- **The right reference** is the FOR machine's, as READ uses (Q3); with no machine picked, every reference the drive could hold.
- **The sweep checks references** like every image. A reference whose last check didn't match is shown as not to be trusted, and a
  drive is never reported as matching it.
- **A phone** reads REFERENCES. CHECK and the marks are the Pi's own screen's (the write gate), as READ is.

## System config (rule 5): what the install will change

Shown as a diff in the PR, and nothing installed before the owner's OK:

- **sysusers:** a `gatbox-disk-sweep` user, in `gatbox-disk-queue`.
- **units:** `gatbox-disk-sweep.service`, `.timer` and `.path`, shaped like `gatbox-disk-send`'s: the store and the disk spool
  read-only, its own state directory, no network (`IPAddressDeny=any`, `AF_UNIX` only), no devices, `Nice=19`, idle I/O, a memory
  cap. The path unit is SWEEP NOW's.
- **tmpfiles:** `/var/spool/gatbox-disk-sweep`, 2770 `gatbox-disk-sweep:gatbox-disk-queue`, where gatbox-web leaves `now.json`.
- **gatbox-web.service:** `ReadWritePaths=-/var/spool/gatbox-disk-sweep` for that file, and `ReadOnlyPaths=-/var/lib/gatbox-disk-sweep`
  for the results.
- **gatbox-disk.service is unchanged:** the drive check and the marks are new ops in the job that already reads drives and edits
  sidecars.
- **The archive's container:** `gatbox-archive-sweep.service` and `.timer` through `archive/install.sh`, run as `gatbox-archive`.

## Task 0 on the Pi (read-only, before the timings in the code are set)

```bash
lsusb -t
findmnt /srv/gatbox/disks
ls -lsh /srv/gatbox/disks/*/*.img
time sha256sum /srv/gatbox/disks/<machine>/<the largest image>.img
chdman verify -i /srv/gatbox/disks/_chd/<a CHD>.chd; echo "exit $?"
```

**Run 2026-12-08** (the first and the listing; the timings follow): the store is on bus 2 behind the MEGA4's hub at 5000M,
mounted from `/dev/sdb1` (ext4). Nine images, about 324 GB as files and about 169 GB on the drive: RUSH2049's 149 GB image takes
1.8 GB (the rest are holes), and two 75 GB images (`simpsons/TEST2` and `unassigned/wd800jd-test`) both end in `_5706740a`, the
same first eight digits of SHA-1, so they are likely the same bytes stored twice. Most images are `gatbox-disk:gatbox-disk-queue`
0660; the CarnEvil image is the owner's (0644) and the WD800JD test image root's (0664 in the group), so the sweep's user, in the
group, can read every one.

The first two say the store is on the MEGA4 at 5000M; the listing gives each image's size and the room it takes (holes); the
`sha256sum` time is the sweep's real rate on the MEGA4, and its output should equal the image's sidecar `sha256`; `chdman verify`
shows what a good CHD prints and that it exits 0. Nothing here writes.

**Timings, 2026-12-08:** `sha256sum` of `gauntlet-legends/CARDGL` (`ls -h` 15G, no holes) took 3 min 0 s, 18 s of it CPU, and
printed the SHA-256 in its sidecar. That is 83 to 89 MB/s (`ls` rounds the size), about 5 GB a minute: twice the 11-16 rate, and
the drive sets the pace, not the hash (a few GB may have come from the page cache after a first run that was stopped). RUSH2049's
149 GB image (1.8 GB on the drive) ran 1 min 31 s on 71 s of CPU before it was stopped: the holes read as zeros without the
drive, so they cost CPU only. A first sweep of the store reads its 169 GB of data in about 33 minutes. The sweep's journal line
gives each matched image's size, the part on the drive and the rate. `chdman verify -i` of
`_chd/carnevil.chd` (1.6 GB, the owner's file, 0644) printed "Raw SHA1 verification successful!" and "Overall SHA1 verification
successful!" and exited 0. The sweep goes by chdman's exit status, so nothing in the code changes for it.

## Risks

- **Load on the store:** idle priority, it stops for any disk job, and disk-send may read the store at the same time (both idle).
- **A false mismatch:** only READ and IMPORT write a sidecar's SHA-256, and nothing rewrites it. HOLES never changes an image's bytes
  or hashes (`gatboxlib/sparse.py`).
- **Rule 6:** CHECK AGAINST THE REFERENCES is a read, and the marks change a sidecar only. Nothing here writes a drive.
- **Rule 14:** every route and URL stays; the new ones are additions, and `/api/v1/disks` only gains a field.
- **The archive:** reading 80 GB images inside the container at idle priority; the hash is streamed, so its 512 MB memory cap holds.

## Tests

- `tests/test-disk-sweep.sh` (new): a fake store with images that match, one with a flipped byte, a truncated one, a sparse one, one
  whose image goes away, a CHD that verifies and one that doesn't (`tests/fake-chdman` learns `verify`). Also which images are due,
  the stop when a job is queued, and the state file.
- `tests/test-disk.sh`: MARK and UNMARK through the job; the drive check against a fake drive (a match, a difference with its places,
  a match with a CHD by its data SHA-1, a drive smaller than every reference).
- `tests/test-archive-disks.sh`: the archive's sweep, a damaged copy moved aside and left off the list, and `checked` in the list.
- `tests/test-disk-send.sh`: a damaged copy sent again when the deck's copy matched, and not when it didn't.
- `tests/test-dash.py`: the store line, an image's status and its RECORDS row, REFERENCES, the drive check's three answers, a phone
  reading REFERENCES with no buttons. Screenshots of the 7" and a phone.
- `tests/test-bootstrap.sh`: the new user, units and files in the MANIFEST.

## Build order

One branch (`sweep-fixtures`) and one PR, in three parts: the deck's sweep, then REFERENCES, then the archive's sweep. The deck's
install is the bootstrap from main (the owner OK'd the system-config diff above on 2026-12-08). The archive's is `archive/install.sh`
in its container, which she runs.

## Questions for the owner

**Answered 2026-12-08: "Recommendations are fine. Although a sweep now button in the settings could be good."** Weekly; the deck
sends a damaged archive copy again when its own matched; the FOR machine's references (all of them with none picked); a reference
needs no MAME CHECK; and SWEEP NOW on SYSTEM (above).

1. **How often should each image be re-hashed?** (Recommended: every week. The sweep runs every few hours and checks only what is
   due, so a store that's often unplugged still gets checked.)
2. **A damaged copy on the archive: should the deck send it again by itself** when its own copy matched at its last check?
   (Recommended: yes. Otherwise it's reported and waits for you.)
3. **CHECK AGAINST THE REFERENCES: the FOR machine's references only?** (Recommended: the FOR machine's, and every reference when no
   machine is picked.)
4. **SWEEP NOW on the 7"?** (Recommended: not now. It needs a trigger from gatbox-web to a unit, as the disk job has, and the sweep
   catches up on its own.)
5. **Does a reference need a passing MAME CHECK first?** (Recommended: no. Many machines have no MAME disk, and REFERENCES shows the
   MAME answer beside each.)

## 2026-12-09: the sweep's first complete pass
- The sweep's second run started at 01:28 UTC, four hours after the first stopped for the FORMAT CHECK; the RESTORE was done
  by then. It read `unassigned/wd800jd-test` (80 GB) from its start and matched it, then verified `_chd/carnevil.chd`, and
  finished at 01:42. With the eight from the evening before, all nine stored images matched their sidecars and the CHD is
  good: the first complete pass. The archive's pass had already checked its 387 files and images, all good.
- The Pi's own check the same night: nothing failed, the web server and the logger running, the disk and logic jobs ready,
  and the installed files matching its checkout, which has everything up to #112 (the commits after it are docs). So WRITES
  and RECORDS went in with the sweep's install.
- The owner's FORMAT and RESTORE hardware test of 2026-12-08 passed (the Pi's audit). The RESTORE wrote the donor's whole
  80 GB and read it back twice, done at 23:32 UTC; the drive has its own partitions again (ext4 and swap), WRITES lists it
  verified, and there were no USB errors. It is the second real RESTORE (the first, 2026-11-16). The audit counts the FORMAT
  as done too, the first on a real drive; its line (the filesystem, and whether the Pi read the new partition table by
  itself) is still to copy here.
- Next: LOGIC on the 7″ (RESCAN, then a first capture of a known signal), the meter's current fuse, the FORMAT's line
  from WRITES, and a look at WRITES, DISK and SYSTEM on the 7″; the duplicate pair (`TEST2` and `wd800jd-test`), hers to
  decide.

## 2026-12-09: LOGIC v2, what the T2 gun board asked of the tab
- The T2 gun-ADC job ran on the laptop tool, and its record said what LOGIC lacked: checks that judge a line by its name
  whatever channel it's clipped to, a screen for the value each reading returns (that question was answered by hand, bit
  by bit, across four captures), presets for the board, captures longer than 2 s for a gun sweep, and a warning before a
  capture when a hook is off. The owner wrote it up as LOGIC v2 (`docs/plans/2026-12-09-logic-v2.md`), took every
  recommendation, and added one of her own: label the channels 1 to 8, as the analyzer's sticker does.
- Task 0 on the Pi (20:24 UTC), the analyzer on its MEGA4 port: written to /tmp (RAM), every rate up to 16 MHz returned
  10 s whole; written to the SD card, 11 captures came back short, from 22 % to 80 %. So on the Pi it is the SD card, not
  the MEGA4, that cuts long captures short. A capture now goes into the job's own /tmp and is copied into the archive
  after, and each rate has its own longest length: 10 s up to 16 MHz, 2 s at 24 MHz, where three captures to /tmp never
  got going past 1.2 s. The logger ran throughout. The Dec 9 captures that came back short at 24 MHz for 2 s carry the
  laptop tool's wording ("the host fell behind"), so they were the laptop's; on the Pi, 24 MHz for 2 s came back whole
  both ways.
- Built on `logic-v2`: checks and readings by signal name (old sidecars still read the same), READINGS with a sparkline
  for each gun axis, the T2 presets with pins and the clip notes (DGND first, the 5.25 V limit), 5 s and 10 s, CLIP CHECK
  beside CAPTURE lighting the clip map, a banner on a capture where nothing moved, and `gatbox-logic report`, which reads
  captures under the names you give it and writes nothing.
- Next: the owner runs the report on the four Dec 9 captures on the laptop, then the GPIO17 test that shows the sticker's
  1 is sigrok's D0, then review and merge.

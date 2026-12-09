## 2026-12-09: the sweep's first complete pass
- The sweep's second run started at 01:28 UTC, four hours after the first stopped for the FORMAT CHECK; the RESTORE was done
  by then. It read `unassigned/wd800jd-test` (80 GB) from its start and matched it, then verified `_chd/carnevil.chd`, and
  finished at 01:42. With the eight from the evening before, all nine stored images matched their sidecars and the CHD is
  good: the first complete pass. The archive's pass had already checked its 387 files and images, all good.
- The Pi's own check the same night: nothing failed, the web server and the logger running, the disk and logic jobs ready,
  and the installed files matching its checkout, which has everything up to #112 (the commits after it are docs). So WRITES
  and RECORDS went in with the sweep's install.
- The owner's FORMAT and RESTORE hardware test of 2026-12-08 finished without a problem, in her words. Its lines in WRITES
  are not written down here yet: SYSTEM → Hardware writes on the 7″ is the next look, and would be the first FORMAT on a real
  drive.
- Next: that look at WRITES, DISK and SYSTEM on the 7″; the duplicate pair (`TEST2` and `wd800jd-test`), hers to decide.

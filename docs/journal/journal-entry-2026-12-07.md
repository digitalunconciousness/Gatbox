## 2026-12-07: The logic analyzer becomes the LOGIC tab
- The FX2 logic analyzer (a Saleae Logic clone, 8 channels) arrived 2026-12-06 and did its first job the same night from the
  laptop, with the stand-alone gatbox-logic 0.1.0. Two of that night's captures had no site data in them and are now test
  fixtures: Pi GPIO17 software PWM (1 kHz, 25 %) and an `i2cdetect` sweep of an empty I2C bus (112 addresses, all NACKed).
- Task 0 on the Pi: the analyzer is USB `0925:3881`, straight into the Pi at 480M. `sigrok-firmware-fx2lafw` was not
  installed, and every capture failed in about a tenth of a second on the missing firmware, while a scan still listed the
  analyzer and exited 0. The packaged libsigrok udev rules already give it to plugdev. uhubctl 2.6.0 is on the Pi, for the
  T48's POWER CYCLE.
- Task 0b, with the firmware unpacked under /tmp: the ID stays `0925:3881` once the firmware runs, and the sysfs strings
  turn to `sigrok` / `fx2lafw`. 8 to 24 MHz for 250 ms, 1 s and 2 s each came back with every sample, twice, with the logger
  running, so a capture can be up to 48 M samples. sigrok-cli reads and decodes captures inside gatbox-web's sandbox; only
  GLib's complaint about a missing home needed a `HOME`.
- The owner's answers: no MEGA4 arming (the analyzer is always powered; arming it through the MEGA4 would be its own
  change, like the T48's POWER CYCLE); keep the laptop tool, sharing the code; captures from the phone are fine; sigrok
  loading its firmware into the analyzer is not a hardware write (one line in rule 6); edits to a capture go through the
  job, so gatbox-web only reads the archive; and a ninth tab, LOGIC, with LOGIC inside DUMP as the fallback.
- Built on the `logic` branch, not installed: the `gatbox-logic` job (scan, capture, edits, import from the laptop) on the
  dump job's pattern; captures filed under the machine in `/srv/gatbox/logic`; gatbox-web's `/api/logic/*`; and the LOGIC tab
  from the laptop tool's page: the capture card, the clip map with the analyzer's limits (ground first, TTL or 3.3 V,
  5.25 V the most, a loose hook reads HIGH), the captures list, the waveform with zoom and A/B cursors, and CHECKS,
  MEASURE, DECODE and INFO. The T2 examples read 60 / 60 PASS healthy and 60 / 60 FAIL with a dead ADC.
- Nine tabs at 56 px did not fit under the header on the 7″ (516 px), so the nav now runs the full height beside it.
- The laptop tool is now `tools/gatbox-logic-desk`: the same tab and job on a laptop, serving the checkout's own files,
  with a test that fails when it drifts from gatbox-web.
- Next: the owner's OK on the system-config diff, the install, a first capture on the 7″, and importing the 12-06 T2
  captures from the laptop.

## 2026-12-16: IC17 burn safety
- The owner is starting the physical phase of a SegaSonic IC17 repair and asked for an audit of the T48 workflow, power,
  logging, safety and the dashboard against her list, with a plan before any change. Her answers: pin the T48 to firmware
  00.1.32, refuse a burn on a hash mismatch, keep power manual, and build steps 1 to 5.
- Built: SHA-256 for every image, read and read-back; minipro held to the options gatbox-dump needs, and every chip job stops if
  the T48 names another firmware or none; a burn allowlist (a profile per part with the image it must get, MAME's own list for
  IC17's), a mismatch refused, and the chip read all 0xFF before the write; a run folder per job with the operator, board
  revision, video time and notes, and POWER-ON / WARM RESET events after it; the archive's new files read-only.
- The IC17 profile's adapter and byte order are blank on purpose: a dump of the original chip says the byte order, and the
  adapter is how it sits on the T48. Until both are filled in, the burn is refused and the DUMP tab says why.
- Every chip now needs a profile before it can be burned, not only IC17.
- Power stays manual (hard rule 8). The INA226, relays and the e-ink strip aren't owned. No system config.
- Next: merge and install, read the firmware and the part off minipro on the Pi, dump the original IC17, fill the profile, then
  the first burn. Step 6 (the procedure card and pinout) waits for the datasheet she names.

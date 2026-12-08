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

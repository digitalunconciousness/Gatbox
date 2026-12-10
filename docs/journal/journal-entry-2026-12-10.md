## 2026-12-10: LOGIC v2 merged and installed
- The cross-check (Task 7) ran on the laptop: `gatbox-logic report` on the four Dec 9 T2 captures, under the names the T2
  record worked out, agreed with the record on every point the spec asked. 12:33:59: both handshake checks PASS by name,
  conversion 28.0 to 31.3 µs, DB7 = 0 in all 56 readings. 13:28:02 and 13:29:15: DB6, DB4 and DB2 = 0 in every reading,
  MA2 = 1 at every /WR rise. 13:32:07: no /WR or /RD clipped, so no reference edge, and nothing read.
- The owner kept READINGS' ALL ZERO and ALL ONES wording as it is when some data bits aren't clipped; the "not clipped"
  line beside it says how much higher each value may be.
- CI found two things before the merge. The 7″ tab row spilled in the runner's fallback font (DejaVu Sans Bold): it is now
  a grid of equal columns, none narrower than its word, which looks the same in Chakra Petch. And a race in the WRITES and
  RECORDS test: DUMP empties its panel and refills the dump list from a fetch, so the test now finds RECORD and clicks it in
  one step. dash.js is unchanged.
- Merged (#115) and installed on the Pi the same day (the owner's word). No system config.
- Next: the sticker check (input 1 on the GPIO17 test signal should show on CH1), the first capture on the 7″, and
  importing the laptop's captures with `gatbox-logic import`. The laptop runs the same tab with `tools/gatbox-logic-desk
  --dir ~/gatbox-desk` from a checkout of main.

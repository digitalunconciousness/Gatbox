# Logic analyzer

The LOGIC tab captures a board's digital signals with an FX2 logic analyzer (a Saleae Logic clone,
8 channels, USB `0925:3881`) through sigrok, then checks them. Mine cost $19.99. Its first real job
was a Terminator 2 gun board with both guns dead, and a lot of the tab came out of that job.

## Before you clip on

- The inputs take TTL or 3.3 V logic, and 5.25 V at most. Where there's liquid damage, meter the pin
  first.
- The analyzer's ground clip is the Pi's ground, through USB. Clip it on the board's logic ground
  first, then the signal hooks. We use it on boards in powered machines, so it's the one exception to
  my rule that nothing from a cabinet gets wired to the Pi.
- A hook that's come loose reads HIGH whatever the line is doing. CLIP CHECK (100 ms, nothing kept)
  shows which lines actually move.

## A capture

Pick a preset if the board has one (the ADC0844 on Terminator 2's gun board, for one). A preset knows
the pins, what each line should do, and the checks to run. Then CAPTURE.

| Rate | Longest capture on the Pi |
|---|---|
| up to 16 MHz | 10 s |
| 24 MHz | 2 s |

TRIGGER waits for an edge on one line before keeping the capture, with up to half of it from before
the edge.

## Reading it

- **CHECKS:** timing between two signals, by name, with a next step when one fails. On the ADC0844,
  /INTR has to fall within 60 µs of /WR rising (the datasheet's limit), and past 40 µs is a warning.
- **READINGS:** the values on the data lines at each strobe, per slot, with sparklines.
- **MEASURE**, the A and B cursors, and **DECODE** with any of sigrok's protocol decoders.
- **KNOWN GOOD and COMPARE:** mark a good board's capture, and compare any other capture of the same
  kind against it.

Every capture is filed as a sigrok `.sr` file that opens in PulseView. LOGIC v4 will add
VCD and CSV export, HUNT (capture over and over until something fails), a search for short pulses,
and the known-good capture drawn faintly under the new one
([the plan](https://github.com/digitalunconciousness/Gatbox/blob/main/docs/plans/2026-12-22-logic-v4.md)).

## What it can't do

It sees 8 digital lines and nothing analog. Nothing shorter than one sample shows up: 42 ns at 24 MHz.
For levels, ringing or a glitch that narrow, use a scope.

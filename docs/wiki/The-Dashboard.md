# The dashboard

The 7-inch screen and a phone show the same dashboard, served by the Pi. The 7-inch gets bigger
text, one on-screen keyboard and buttons in place of menus. A phone keeps the compact layout.

## The nine tabs

| Tab | What it's for |
|---|---|
| METER | The live reading, the dial the meter is set to, and the session that's running |
| SESSIONS | Every logged session: the report, the plot, a PDF and the CSV |
| MACHINE | Which machine you're on, its rail limits, its ROM chips, and adding a machine |
| LIBRARY | Each game's manuals, the spec sheet, and limits read off a manual's pages |
| SYSTEM | The Pi's health, the network, the hardware-write log, privacy mode, and About |
| DEVICES | Each device GATBOX knows (the meter chain, the T48, the logic analyzer, the scanner, the touch panel) and whether it's plugged in |
| DUMP | Reading, identifying and burning EPROMs on the T48 |
| DISK | Reading, checking and writing drives and cards, and looking inside an image |
| LOGIC | The logic analyzer: captures, checks, readings, decoders |

## What only the Pi's own screen can do

A burn and a disk write are the only things the dashboard writes to hardware. Both are armed by a
hold on the 7-inch screen, checked first (a blank check or a target check) and verified after. A
phone can read everything and start a capture, but it can't arm a write. A hold through Raspberry Pi
Connect's screen sharing counts as the Pi's own screen.

## Privacy mode

SYSTEM → Privacy is for filming the screen. While it's on, addresses, network names, drive serials
and what's inside a disk image show as •••, and a disk image's pictures are blurred. The roster,
machine names and readings stay visible. A phone can switch it too.

## The record of every job

Every session, dump, burn and disk job has a RECORD: a card with what was done, what was found and
by whom, which a phone can print. SYSTEM → Hardware writes lists every burn and disk write in one
place.

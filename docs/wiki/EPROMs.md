# EPROMs

The DUMP tab reads, identifies and burns chips on an XGecu T48, through minipro.

## Dump

Pick the part, seat the chip, and DUMP. GATBOX reads it twice, and the two reads have to match. Then
it asks MAME which ROM it is (`mame -romident`) and files the image in the archive with its SHA-256.
The archive's files are read-only once filed.

MACHINE → "ROM chips (MAME)" lists every chip a machine's board should have, every version MAME
knows, and ticks the ones already in the archive.

## Burn

A burn writes to a chip, so it has the most checks of anything in GATBOX. Most of them came from one
job: before we burned a new IC17 for a SegaSonic board in December 2026, I had the whole burn path
audited. In order:

1. The part needs a **burn profile**: the part, the package, the adapter, the byte order and the
   image it has to get. Anything that doesn't match is refused.
2. The image comes from the archive, and its size has to equal the part's.
3. A **blank check**, and the chip has to read all 0xFF.
4. The **arm**: a hold on the 7-inch screen, within 5 minutes of a passing blank check. It stays
   armed for 30 seconds.
5. The write, with minipro's own verify, then two read-backs that both have to equal the image.

Every job keeps a run folder with what happened, and you can add POWER-ON, WARM RESET and WORKS or
FAILS to it afterwards. Every burn gets a line in the hardware-write log.

The T48 is pinned to firmware 00.1.32. A job stops if the programmer reports anything else. GATBOX
never updates the T48's firmware and never erases a chip.

## Power

Board power stays manual. Nothing in GATBOX switches a board on.

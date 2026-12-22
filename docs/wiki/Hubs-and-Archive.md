# Hubs and the archive

GATBOX works on its own, and it can also send its work onward.

## Hubs

A hub is a shop or floor app that speaks GATBOX's contract (`docs/contract/v1/`): Cabcrawl for an
arcade floor, the ArcadeTech Tracker for a repair shop. `gatbox-sync` sends each finished session,
order and dump to the hub whose roster has the machine, every two minutes, and keeps a copy of the
roster and open orders for the 7-inch screen. The screen says where each dump stands: SENT, WAITING,
HELD or REFUSED. Several hubs can be set up at once, one file each under `/etc/gatbox/hubs.d/`.

## The archive

The archive is a separate server that keeps the library, the dumps, the disk images and the logic
captures. Disk images and captures go to it over the home network only. The archive runs its own
integrity sweep. Cabcrawl and the Tracker read a copy of each game's manuals and limits from it.

Setting up either one is in the repository: `docs/contract/v1/` for a hub, and `archive/RUNBOOK.md`
for the archive.

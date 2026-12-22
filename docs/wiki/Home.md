# GATBOX

GATBOX is my diagnostic deck for arcade boards: a Raspberry Pi 5 with a 7-inch touch screen. It
started as a rail logger I could leave inside a cabinet overnight. Now it logs a cabinet's supply
rails off a bench meter, dumps and burns EPROMs on a T48 programmer and checks them against MAME's
hashes, captures logic signals, and images the hard drives and CF cards some games boot from. All of
it works offline, at the cabinet.

The rule I build it on: simple enough for beginners, powerful enough for a power user. Every part has
a guided layer, an everyday layer and a full layer, all reading the same data
([PHILOSOPHY.md](https://github.com/digitalunconciousness/Gatbox/blob/main/PHILOSOPHY.md)).

## Start here

- [Getting started](Getting-Started): what you need, the install, the first boot
- [The dashboard](The-Dashboard): the nine tabs, the phone view, privacy mode

## The modules

- [Rail logger](Rail-Logger): a meter on the cabinet's supply, logged all night
- [EPROMs](EPROMs): dump, identify and burn chips on a T48
- [Logic analyzer](Logic-Analyzer): capture a board's signals and check them
- [Disk imaging](Disk-Imaging): read, check and write hard drives, CF and SD cards
- [Library and manuals](Library-and-Manuals): each game's manuals and rail limits
- [Scanner and labels](Scanner-and-Labels): QR labels on the cabinets, scanned at the deck
- [Hubs and the archive](Hubs-and-Archive): sending sessions, dumps and images onward

[License](License): AGPL-3.0, version 3 or any later version, with a credit term.

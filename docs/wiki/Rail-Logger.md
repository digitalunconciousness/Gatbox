# Rail logger

The rail logger records a cabinet's supply voltage overnight, so a sag or a dropout that only
happens after three hours of play shows up in the morning. That's where GATBOX started. The first
real log was a Gauntlet Legends cabinet on 2026-09-25.

## The signal chain

UNI-T UT61E → UT-D02 optical cable → PL-2303 USB-RS232 adapter → the Pi. The optical cable is the only
connection between the meter and the Pi, so nothing from the cabinet is wired to the Pi.

The link only goes one way. The meter's dial sets what it measures, and GATBOX can only read it. If
the dashboard says SET DIAL TO DC V, turn the dial.

## A session

- The logger starts a session when the meter starts sending, and a new file each time the dial
  changes mode.
- Each file is a CSV: the time, the reading with its unit, the meter's flags, and the time since boot.
  The header says which machine, which profile and which limits it was logged against.
- MARK (the screen, or a scanned MARK label) drops a note into the running session: "cab door
  opened", "game froze".
- The Pi's green light blinks while it's logging.

## The report

SESSIONS → a session shows the minimum, maximum and average, a plot with the limits drawn on it,
each time the rail left its window, power cycles, and readings that look like glitches. The same
report comes as a PDF, and the CSV is there to download. On the Pi itself:

```bash
gatbox-rail-report /var/log/gatbox/rail_YYYYmmdd_HHMMSS.csv --lo 4.90 --hi 5.25
```

Where the limits come from: the machine's manual, read off its page and confirmed on the spec sheet
([Library and manuals](Library-and-Manuals)), or the limits you set for that machine.

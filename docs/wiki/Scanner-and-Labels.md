# Scanner and labels

Each cabinet gets a QR label with its machine's short name (its slug, from the roster). Scan it with
the USB scanner at the deck and GATBOX switches to that machine.

| Scan | What happens |
|---|---|
| A machine's label | That machine becomes the current one |
| `GATBOX:MARK` | A mark in the running session |
| `GATBOX:NEW` | A new session file |

A label printed by a hub (a web address ending in `/g/<slug>`) works the same as a bare slug.

MACHINE → LABEL LIST gives the list to print labels from, and `/labels.pdf` is a sheet of QR codes.

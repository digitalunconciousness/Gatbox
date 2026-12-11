# PRIVACY: a switch that covers the private values while the screen is filmed (2026-12-11)

The owner's ask (2026-12-11): "is there a way to add a privacy filter I can turn on to blur or redact the privacy details for
screen capturing footage in the settings?" Her answers to the three questions:

1. "The barcades name and roster is fine." The roster, the machines and the hub names stay visible.
2. "It doesn't matter." A phone or the Pi's own screen may turn it on or off.
3. "Fine." A small PRIVACY ON mark while it is on (asked as "in the corner": it went to the header's right end, below).

No system config, no hardware, no new unit: one Python file in the MANIFEST and the dashboard's own files.

## What it does

SYSTEM gets a Privacy card with OFF and ON. gatbox-web keeps the switch in `/var/lib/gatbox-web/privacy.json` (`{on, at}`),
not the browser (rule 10), and tells every open page through the event stream (`event: privacy`). While it is on:

- **Text is swapped for `•••`**, not blurred: blurred short text can be read back. dash.js keeps what the element held and
  puts it back when the switch goes off. Printing prints what is on screen, so a record printed while it is on prints the dots.
- **Pictures from a disk image are blurred** (FILES thumbnails, and a photo or PDF page from an image in the viewer). A manual
  in the viewer is a public document and is left sharp.
- **PRIVACY ON** sits at the right end of the header, and of a sheet's or the viewer's title bar while one covers the
  header, so the footage shows it. It is part of the row, not laid over it: a mark in a fixed corner lay over the keypad's
  SAVE on the 7".
- A page opened while it is on starts covered: gatbox-web sends `index.html` with `html.priv` already set, so nothing shows
  for a moment before the script has asked.

It covers the dashboard only. The desktop, a terminal and the browser's address bar are not the dashboard; the card says so.

## What is covered

| Value | Where it shows | How it is covered |
|---|---|---|
| IP addresses (v4 and v6), MAC addresses | header, SYSTEM Network, EXPORT ROSTER, messages | tagged in the header and Network; by shape everywhere |
| Web and email addresses, host names | Hub "reachable", archive errors, messages | tagged on the Hub tile; by shape everywhere |
| Wi-Fi network names, this Pi's and the ones in range | header, Network, Wi-Fi card (saved, in range, its messages, FORGET and KEY FOR titles) | tagged in the lists; every name the page has seen is then covered wherever it appears |
| The Wi-Fi key being typed | the keypad after JOIN | shown as dots while the switch is on |
| A drive's serial | DRIVE INFO, every record's drive line ("serial …") | tagged in DRIVE INFO; by shape ("serial" and a word with a digit) |
| Names, folders, text and pictures inside a disk image | FILES: rows, grid, breadcrumbs past the image, volume labels, search snippets, text preview, copies, the viewer's title | by place (FILES' own classes), tagged where a name sits inside a sentence |
| People's names | LIBRARY → CONFLICTS (who changed it), a record's Tech line | tagged |

Left as they are: the roster and every machine name, the hub names (her answer 1), the readings, the rail limits, LOGIC's
captures, the game and manual titles, the image labels she typed, and the hotspot's own name GATBOX (printed on everything).
A time (20:58:12) is never taken for an address.

## How it is built

- `backend/gatboxweb/privacy.py`: `state()`, `set_request()` (400 for anything but `{on: true|false}`), the file written
  through a temp file and `os.replace`. `GET`/`POST /api/privacy` in `server.py`; the POST is in `PHONE_WRITES` (answer 2)
  and still refused from another site's page. `/api/system` carries `privacy`; `get_dash` adds `class="priv"` to the page.
- `web/dash/dash.js`, the PRIVACY block: `PV_SEL` (where a private value sits), `PV_RULES` (what one looks like),
  `pvCover`/`pvUncover`, and a MutationObserver that runs only while the switch is on and covers what any redraw writes before
  the screen is drawn. No lookbehind in the patterns: an older phone's Safari can't parse it, and that would stop the page.
- `web/dash/index.html`: the Privacy card at the top of SYSTEM, and the header's mark. `dash.css`: the covered look, the blur,
  the mark in the header and in the title bars.

## Tests

- `tests/test-web-api.sh`: off by default, on and off, the event, the page served covered and plain, `/api/system`, bad
  bodies, the log line, a broken file reads as off.
- `tests/test-web-gate.py`: a phone may switch it; another site's page may not.
- `tests/test-dash.py`: on SYSTEM, the card, the mark (header and title bar, 14 px on the 7"), the Wi-Fi names and this machine's addresses gone from the whole page
  and still gone after the 5 s repaint, the readings and tabs untouched, a message with addresses, a web address, a serial and
  a time, text written into a covered value later, OFF bringing everything back, and a switch from elsewhere followed at
  once. In FILES, the photo in the viewer blurred and its name covered, the grid's thumbnails and names, the breadcrumbs past
  the image, and everything back when it goes off.

## Not done

- No QR code is drawn anywhere on the dashboard today, so there was none to hide. Anything that draws one later should be
  covered while the switch is on.
- The phone view (`/`) shows sessions and readings only, nothing on the list above, so it is not covered.

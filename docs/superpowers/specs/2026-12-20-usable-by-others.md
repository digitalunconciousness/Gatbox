# Usable by others: niches, licences, cabcrawl locations and player labels

Status: design note, 2026-12-20, waiting for the owner's OK. It covers all three apps, so each change
it leads to still lands as its own PR in its own repository (RULES §3, §4). Nothing here is built yet.

The background is a comparison the owner asked for on 2026-12-20, of her apps against four hosted
products for operators: Report Desk, PinFixIt, Pinventory and Coin-Op Repairs. That report is not in
git. Its short version: those products are ahead on money and routes (partner splits, counted cash,
several venues, QR reports from players, messages to people outside the staff). This stack is ahead at
the machine and the bench (GATBOX, cabcrawl's stockroom and rotation planner, the Tracker's billing),
and none of the four can be self-hosted.

## 0. Decided (the owner, 2026-12-20)

1. **All three apps aim to be usable by whoever needs them in their niche,** not only by the barcade
   and the side business. Up to now they were built for the owner's own work. §1 outlines the other
   niches, and §7 is how to check that outline.
2. **Licences: as permissive as possible, picking whichever best gets others to credit the apps.**
   That is Apache-2.0 with a NOTICE file (§3). It replaces the AGPL-3.0 recommendation in the
   integration plan (§14 there).
3. **cabcrawl gets locations** (§4).
4. **cabcrawl gets player labels** (§5) beside the coin-door label, which stays exactly as it is.
5. **The copyright holder is Greybard Diagnostic and Design,** in every LICENSE and NOTICE
   (`Copyright 2026 Greybard Diagnostic and Design`). Never a legal name (RULES §2.1).
6. **cabcrawl should read Stern Insider Connected** (§9). The owner expects it to be the feature that
   gets cabcrawl deployed, so it comes early in §6.

## 1. Who runs arcade machines

This outline comes from general knowledge plus trade sites and forums. Its numbers are examples, not
standards.

| Niche | Who owns the machines | Where the money goes | What their software has to do | App |
|---|---|---|---|---|
| **Route operator** (the "classic" model) | The operator, placing them in other people's businesses: bars, restaurants, laundromats, bowling alleys | Split with the location, negotiated per site (forum examples run from 60/40 to 80/20; older, paid-off games usually earn the operator more) | Locations, splits, scheduled cash collections with a receipt for the location, counted cash against meters (catches theft), per-machine licence decals and amusement tax, which vary by city and state, game rotation between sites, service calls from location staff | cabcrawl, after §4 |
| **Venue that owns its games** (a barcade) | The venue | All to the venue; a few new games may be on revenue share with a distributor | Uptime, repairs, parts, rotation between floor and storage | cabcrawl today |
| **Chain** | The company, across several venues | As above, per venue | The above for each venue, plus a shared warehouse, techs who move between sites, and games rotated between venues | cabcrawl, after §4 |
| **Family entertainment center** | The venue, often with leased or revenue-share games | Card systems (prepaid cards), redemption tickets and a prize counter | Card-system data, payout settings, prize stock | Not planned |
| **Pinball venue or route** | Either of the above | Either | Stern Insider Connected, Pinball Map, leagues and tournaments | cabcrawl, later |
| **Independent tech or repair shop** | The customer (operators, venues, collectors) | The tech bills the work | On-site calls, bench and mail-in board repair, estimates, invoices, warranty | ArcadeTech Tracker; GATBOX at the bench |
| **Collector, club or museum** | The collector or club | Little or none | Maintenance logs, manuals, parts, value; clubs add members and dues | cabcrawl could serve with a simple mode; not a target yet |

## 2. What each app needs for its niches

**cabcrawl** fits a single venue well.
- **Chain and route:** locations (§4) come first. Everything else for these two builds on them.
- **Players:** player labels (§5).
- **Route:** splits, counted cash next to the meter reading, a collection receipt for the location, and
  decals with renewal dates. Hold these until §7.
- **Floor money:** "cost to keep" (integration plan, phase G) and counted cash turn "token value" into
  revenue per machine, which two of the four products already report.
- **Family entertainment centers:** card systems and redemption are a large lift with no user yet. Not planned.

**ArcadeTech Tracker** fits an independent tech.
- **Mail-in board repair:** intake photos, the carrier and tracking number, a test report, and the
  return shipment.
- **Service contracts:** a route operator paying a monthly fee for regular visits.
- Card payments, email and SMS stay parked, as in its `docs/PLAN.md`.
- **The licence** (§3) is the blocker today: it is view-only, so nobody else may use it.

**GATBOX** fits techs and serious hobbyists.
- **The licence** (§3). It has none today, which means nobody else may reuse it.
- **A build guide and a flashable image** (planned, integration plan §14). The guide names parts of
  the owner's home network, so it gets scrubbed first.
- **Running without either app.** The deck already works offline-first; what's missing is a first-run
  path that doesn't assume a hub, and docs that say so.
- **Other hardware.** Today it supports exactly what the owner owns: the UT61E, the T48 and the FX2
  analyzer. Another meter or programmer gets added only when someone has one in hand to read its facts
  off (CLAUDE.md hard rule 12).

**All three:**
- One-step install with demo data. cabcrawl has Docker files and the Tracker has an LXC script; both
  need a beginner's path that ends with a working page.
- A first-run question, "what kind of business are you?", that hides what doesn't apply
  (PHILOSOPHY.md: simple enough for beginners).
- Settings instead of fixed values: currency, and how the games take money (tokens, coins, cards or
  free play).
- Import from a spreadsheet.

## 3. Licences

**The choice: Apache-2.0, with a NOTICE file, in all three repositories,** including the shared files
GATBOX owns (the rules, contract v1, the privacy check).

Why Apache-2.0:
- It is as permissive as MIT: anyone may use, change, sell and host the code, closed or open.
- Its §4(d) makes credit stick better. Anyone who **redistributes** the code, changed or not, must
  carry the NOTICE file's text, in a NOTICE file, the documentation, or wherever the product shows
  third-party notices. MIT only requires keeping the copyright line inside the copied source.
- It also grants a patent licence, which MIT doesn't spell out.

What no permissive licence can do: **require credit when the app is only hosted and never handed over.**
A company running cabcrawl for its own venues distributes nothing, so neither Apache nor MIT asks
anything of it. Two ways to cover that:
- **A visible credit line by default:** "Built with cabcrawl" in the footer and on the About page,
  the Tracker's app pages (not its printed customer documents) and the deck's SYSTEM page. The licence
  doesn't force anyone to keep it, but most people leave a default alone.
- A licence that requires credit on a hosted copy exists (CPAL, for one), but it's copyleft, so it
  isn't permissive. Noted here, not chosen.

What changes for cabcrawl, today AGPL-3.0:
- Anyone, a competitor included, may now run it as a closed hosted service without sharing changes.
  This is the cost of the decision, and it was accepted on 2026-12-20.
- Copies already published under AGPL stay AGPL for whoever has them. New versions are Apache-2.0.

Who can relicense: the integration plan (§14.3, the owner, 2026-10-28) records that the only authors are
the owner and AI agents. The history agrees: the owner's noreply address, AI agents, and one other
address in GATBOX and the Tracker and two in cabcrawl, all of them from before 2026-12-14. Those addresses
aren't repeated here because they may be personal. The owner checks they are hers, in each repository:

```bash
git log --format='%an %ae' | sort -u
```

Files that keep their own licence, listed by path in each NOTICE:
- the antislop skills (`.claude/skills/antislop*`, `docs/antislop/`): MIT;
- vendored scripts such as Chart.js in the Tracker: MIT;
- the fonts (Chakra Petch, Share Tech Mono): SIL Open Font License.

GATBOX runs minipro, sigrok-cli and MAME as separate programs and includes none of their code, so their
GPL licences don't reach it.

Docs, wikis and guides: **CC BY 4.0** (free to share and change, with credit), the matching choice
for prose.

The work, one PR per repository: `LICENSE` (Apache-2.0), `NOTICE`, the README's licence line, the
default credit line, and a test that fails if `NOTICE` misses a vendored path. cabcrawl and the Tracker
need adding to a cloud session's repositories before their PRs.

The employer: the integration plan's advice (§14.3) still stands, and matters more if the barcade's
company ever runs cabcrawl more widely. Put a short note in writing that the code is the owner's and that the
company uses it under its licence. This note isn't legal advice.

## 4. cabcrawl locations

Today a machine's `location` is one string, `Floor`, `Warehouse` or `Shipped` (`app/models/game.py`),
moves go into `history`, stock lives in a tree of places (`app/models/stock.py`), and opening hours are
one setting (`app/models/alerts.py`). About 34 lines in `app/` and 22 files read `location` directly.

**The change:**
- **A `location` table:** name, kind (`venue` or `warehouse`; `route stop` waits for §7), opening hours
  (moved from the alert settings), an optional address, and active.
- **Every machine belongs to one location** and sits on its floor or in its storage there. `Shipped`
  (gone from the business) stays a status. A compatibility property keeps `game.location` answering
  `Floor`, `Warehouse` or `Shipped` while the 22 files move over, one commit at a time.
- **A move between locations is a history row,** like a move between floor and warehouse today.
- **Stock:** each location is the top of its own place tree. Vans and carts already work as places.
- **Alerts:** opening hours and alert holding per location.
- **Reports and home pages** filter by location, with "all locations" for a chain's office.
- **Rotation planner:** per location first. Suggestions across locations ("B's storage has a game that
  earns better than A's floor") come later.
- **Roles:** install-wide in the first cut. Roles limited to some locations come later.

**Nothing changes for a one-location install.** The migration creates one location (named from the
venue's name in settings), puts every machine there with its current floor or warehouse place, and
keeps all history. The location picker appears only once a second location exists. The safety net:
`tests/characterization/` passes with **unchanged snapshots** on the one-location synthetic arcade, and
a second synthetic venue is added for the new tests.

**Frozen things stay frozen:** `/g/<barcode>` and every printed label route, stored codes, and contract
v1. Barcodes stay unique per install, so the deck's routing by roster doesn't change, and the first cut
adds nothing to the contract.

**Risks:** the migration runs on the live PostgreSQL database (the owner deploys); a missed reader of
`location` shows the wrong place (the compatibility property and the characterization suite cover
this).

## 5. cabcrawl player labels

Today: the label inside the coin door opens `/report/<token>`, a form with no login, for whoever holds
the key. It requires a name, takes no photo (the owner's decision of 2026-10-25), shows how many orders
are open, allows 5 reports an hour per machine, and files a work order (`app/routes/report.py`). Another
venue could stick that label on the outside of the cabinet, but the form was written for staff.

**The change:**
- **A second token per machine, for a player label.** It is minted only when player labels are
  switched on: per location once §4 lands, install-wide before that, with an off switch per machine.
- **Same address shape:** `/report/<token>` looks up which kind of token it is. Coin-door labels already
  printed keep working, and rotating one kind of token leaves the other alone. A player label in public
  view gets photographed, so it will need rotating sometimes; the coin-door label never has to change
  because of that.
- **The player form:**
  - a short list of problems, editable in settings (defaults: No picture, No sound, Took my money,
    A button or control doesn't work, Won't start, Something else);
  - an optional note, with a length cap;
  - an optional name;
  - "We already know about this one" when the machine has an open order or report, with no counts.
- **Reports go to an inbox, not straight to work orders.** Staff turn a report into a work order, add it
  to an open one, or dismiss it. Junk from a public label never reaches the order list, the reports, or
  the deck's open-orders sync, so contract v1 doesn't change.
- **Alerts:** a new player report is its own event on the existing ntfy and Discord channels, held
  outside opening hours like the others.
- **Abuse:** the player tokens get their own rate-limit bucket, separate from the coin-door one, and
  nothing a player sends is ever shown to another player.
- **The label:** "Game not working? Scan to tell us.", print-first, from the same page that prints
  coin-door labels, with a choice of which kind.
- **Not in this change:** "tell me when it's fixed". It needs outgoing email, and cabcrawl doesn't send
  any (`docs/FEATURES.md`, decision 13).

**Tests:**
- each kind of token opens only its own form;
- rotating a player token leaves the coin-door label working;
- the two rate limits are separate;
- the inbox's confirm, attach and dismiss actions work;
- nothing from the inbox appears in `/api/v1`;
- the characterization snapshots for each role are regenerated on purpose, and their diff is checked.

## 6. Order of work

1. This note: the owner's OK.
2. **Licences:** three small PRs, naming Greybard Diagnostic and Design.
3. **cabcrawl running at the owner's venue.** Whatever blocks that comes before new features.
4. **Stern Insider Connected, step 1** (§9): the weekly meter file and tech alerts. It is here because
   it may be what gets item 3 approved. Steps 2 and 3 follow when their conditions are met.
5. **cabcrawl locations** (§4).
6. **cabcrawl player labels** (§5). They can land before locations, with the install-wide switch.
7. **First run and money settings** (§2, all three).
8. **Route features** (splits, counted cash, receipts, decals), after §7.
9. **The Tracker:** mail-in board repair, then service contracts.
10. **GATBOX:** the build guide and image, then running without either app.

A follow-up for the shared rules: RULES §1 describes cabcrawl as "the floor app for the barcade where the
owner works". Once §4 lands, it's a floor app for any venue, and the rule changes in all four
repositories together (RULES §4).

## 7. Before building for routes

Ask a few real operators before building §2's route features:
- What is the split taken from: the gross, or what's left after fees and taxes?
- How do they count the cash, and how do they pay the location?
- What goes on the collection receipt?
- How do decals and taxes work where they are?
- How often do they collect?
- What do they use now, and what do they hate about it?

Places to ask: operators the owner knows, a local route operator, Pinside and KLOV.

## 8. For the owner to decide

1. **Decided 2026-12-20:** the copyright holder is Greybard Diagnostic and Design (§0).
2. **gdd-site:** CC BY 4.0 for the write-ups, to match? It's the fourth repository, not one of the three apps.
3. **Player photos:** off by default, which keeps the 2026-10-25 decision. Public uploads mean storage
   and moderation.
4. **Player reports wait for staff to confirm them:** yes by default (the inbox in §5).
5. **The player-label switch:** per location with a per-machine off switch by default, or one switch
   for the whole install.

## 9. cabcrawl and Stern Insider Connected

Stern's connected pinball machines report to Insider Connected (insider.sternpinball.com). Its free and
All-Access tiers are for players and home owners. Its commercial "Pro Operators" tier needs an
application and, per its pricing page, manages machine locations, sends remote tech alerts and runs
location leaderboards. Two of the four products in the comparison read it: Report Desk turns tech alerts
into issues and imports play counts and cash audits (daily; cash audits weekly), and Pinventory imports
code version, out-of-service state, last played, tech alerts and, for operator accounts, each machine's
plays, coins and earnings.

**What the research found about how they connect (2026-12-20):**
- Stern publishes **no API, partner programme or export feature** on any page that could be read.
- Pinventory's help page says the app **signs in with the operator's own Insider email and password,**
  stores them encrypted, and only ever reads.
- Report Desk says it "connects directly" without saying how.
- Neither claims Stern's approval.
- Pinventory says Stern publishes each location's meter readings as **one file per week, with a limit
  on how many times it can be downloaded,** and keeps alert history for seven days.
- Stern's terms for the Insider site weren't found, so whether an automatic sign-in is allowed is unknown.
- A Pinventory release note fixed a broken Stern sign-in: an undocumented connection can break when
  Stern changes its site.

**Three steps, from safest to riskiest:**
1. **Import what the venue downloads.** A staff member downloads the weekly meter file from the Pro
   portal and uploads it to cabcrawl. Each Stern machine gets a Stern serial number field. The file's
   plays and earnings land in that machine's play history, and the round checks flag odd readings,
   just as they do for collection rounds. This is the venue reading its own data through Stern's own
   portal, so nothing unofficial is involved. Tech alerts, if Stern sends them by email or the IC app,
   are typed or pasted into the player-report inbox (§5) until step 2 or 3 covers them.
2. **Ask Stern.** The venue's operator account asks Stern support whether operators can get their data
   through an API or export for their own software. An official answer either opens a clean route or
   says plainly that it isn't allowed.
3. **An automatic, read-only sync,** as Pinventory and Report Desk do it, only once the venue's owner
   agrees to put the account's login into cabcrawl and Stern's terms don't forbid it:
   - the login is stored encrypted, with a DISCONNECT button that deletes it;
   - it reads every few hours and never writes back;
   - tech alerts land in the §5 inbox as their own source, where staff confirm them into work orders;
   - alerts are kept past Stern's seven-day window;
   - each weekly meter file is downloaded once and kept, since downloads are limited.

**What building step 1 needs from the venue, read off the real thing (CLAUDE.md hard rule 12):**
- the operator account's tier, and which machines are online and registered to the location;
- one weekly meter file's column layout. The file itself stays out of git; the tests use an invented
  file with the same columns;
- how Stern delivers tech alerts (portal, email, app) and what one says.

**Tests:** the invented meter file imports onto the right machines by serial number; a file imported
twice changes nothing; an unknown serial is listed rather than guessed; odd readings are flagged.

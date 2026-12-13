# The experimental repositories, up to the family standard

**GDD · 2026-12-13 · a plan; nothing started. The work begins after the GDD site's S4.**

Written to be committed to GATBOX's `docs/plans/`, since GATBOX owns the family's rules. Private repositories are described here, not named.

## The ask

The owner, 2026-12-13: the repositories built while experimenting with AI agents come up to the standard of GATBOX, cabcrawl and the Tech Tracker, for safety and for one look. Planned now, done once the journal site is up.

## Which repositories

| Repository | Visibility | What it is | Proposed target |
|---|---|---|---|
| Arcade Cabinet Fault Simulator | public | a Centipede cabinet simulated in MAME, with fault injection; the "Design" in GDD | joins the family |
| gdd-site | public (new) | the GDD site and journal | joins the family (decided 2026-12-13), built to the standard from S1 |
| ShiftLedger | public | a self-hosted shift-pay tracker | safety standard |
| A media-server companion | private | a Rust and Leptos web app beside Jellyfin and ErsatzTV | safety standard |
| A multicade cabinet config | private | the Batocera config for a bar's multicade | safety standard only |

## What the standard is

Taken from `docs/agents/RULES.md` and from what cabcrawl and the Tech Tracker already carry.

**Safety, for every repository, public or private**

1. Commits as `digitalunconciousness` with the noreply address, made with `TZ=UTC`.
2. The shared privacy check: `scripts/privacy_check.sh` and `.githooks/pre-push`, byte-identical to GATBOX's, with the repository's own `.githooks/privacy.conf`. The owner's patterns stay outside git. Private repositories run it too: one can be made public later, and the check also catches keys.
3. No secrets in git. Example configs hold placeholders; real ones are ignored.
4. In a public repository, nothing personal or site-specific (RULES §2.1) and nothing copyrighted or secret (§2.2).
5. Generated output, build products and stray files stay out of git.
6. Tests run in CI on every pull request.
7. Anything reachable from the internet gets a security pass, written up as a design note: authentication, sessions, headers, rate limits, dependencies.

**How agents work, for every repository**

8. A `CLAUDE.md` with the repository's facts, commands and hard rules.
9. RULES §3's flow: a design note, the owner's OK, small commits with tests, one PR. An agent never pushes to `main`, merges or deploys.

**The family, for repositories that join**

10. `docs/agents/RULES.md` vendored with `CHECKSUMS`, and a test that compares it with sibling checkouts. RULES §1 gains a row for the repository.
11. The antislop skills vendored (`.claude/skills/antislop*`, `docs/antislop/`), and a `DESIGN.md` at the root.
12. The look: the one-look spec's roles and themes (`design/themes.css` once phase A2 lands), fonts served by the app, no CDN, no browser storage for state.
13. A license decision.

**Not part of the standard:** rewriting a stack that works. RULES §5's "plain HTML, CSS and JS, no framework, no build step" applies to new UI. The media-server companion keeps Leptos, and the themes reach it as CSS.

## Per repository

Facts from a read of each repository on 2026-12-13.

### Arcade Cabinet Fault Simulator: joins the family

Done on 2026-12-13 (its PR #1): MAME pinned and named in every release, home paths out of the docs, build output out of git.

- **Safety:** the privacy hook, and a workflow that runs `pytest` on pull requests. Today only the nightly and release workflows exist.
- **Agents:** a `CLAUDE.md`. The repository has a `GEMINI.md` today.
- **Family:** RULES, antislop and a `DESIGN.md`. Its UI moves onto the shared roles, in Synthwave, since it's a GDD tool.
- **PHILOSOPHY.md's definition of done**, since it's a tool for techs: a guided and a full layer, its reference tools named, and a recorded run on real hardware.
- **Carried over from PR #1:**
  - The plugin commands that exist only in the owner's local MAME tree, exported into `patches/`.
  - A recorded run from a fresh checkout.
  - A license.

### gdd-site: joins the family from S1

- Decided by the owner on 2026-12-13: it joins, and its content check reads the family's one patterns file. It vendors RULES, the privacy check and antislop from its first change (the site's S1).

### ShiftLedger: safety standard

- **Stray files:** three empty files at the root, left by mistyped commands, come out.
- **A LAN address:** one wiki page names one; it comes out.
- **CDN requests:** two (Google Fonts, and Chart.js from cdnjs). The app serves both itself, with their licenses.
- **The theme setting** lives in `localStorage`. It moves to the server, per user, as in the Tech Tracker.
- **Tests:** there are none. Add tests for sign-in, sessions and every write endpoint, with Node's built-in test runner, so no new dependency.
- **Security pass:** it's reachable through a tunnel and holds earnings data, so it gets one, starting from its own `Security-Upgrades.md`.
- **A license.**

### The media-server companion (private): safety standard

- **LAN addresses** are written into the code (the setup page, the routes, the config defaults), the README and the example configs. Defaults move into config, and examples use documentation addresses (RFC 5737) and `example.com`.
- **Example configs** hold placeholders only, and no real config was ever committed (checked 2026-12-13). The hook keeps it that way.
- **Tests:** there are none. Add tests for sign-in, the request flow and config loading (`cargo test`), run in CI.
- **It keeps Rust and Leptos.**

### The multicade cabinet config (private): safety standard only

- **Already in place:** it has its own `CLAUDE.md` and keeps `secrets.env` out of git. No secret is in its history (checked 2026-12-13).
- **The privacy hook,** with the bar's details as forbidden patterns.
- **What stays as it is:** the repository stays private, joins no family, and its look isn't touched: the cabinet's theme is the bar's.
- **The two worlds:** it belongs to the barcade's world (RULES §1), and nothing from it reaches the other world.

## History

The public histories still hold what the cleanup removed from the files: a personal address on older commits, local-time timestamps, and, in the simulator, old build output. Rewriting a history means a force-push to `main` and new commit hashes, and every existing clone and fork keeps the old copy anyway. This is decided per repository in F0. The default is to leave history alone and keep every new commit clean.

**Merges made on GitHub's site are not clean yet.** The merge commit GitHub writes when a pull request is merged on the site takes the account's commit email and a local time offset, not the noreply address and UTC. Most of GATBOX's merges on `main` are like that, the newest on 2026-12-11, and so is the simulator's PR #1 merge. The email is an account setting (Settings → Emails → Keep my email addresses private), which the owner changes before F1. No setting for the time offset was found; one merge after the email change shows what GitHub records.

## Order

All of it comes after the site's S4.

| Phase | What | Needs |
|---|---|---|
| F0 | The owner's decisions (below) | the site's S4 |
| F1 | Safety for all four repositories: the hook, the commit identity, ignore rules, stray files, LAN addresses, tests in CI where none run. One PR per repository | F0 |
| F2 | The simulator joins the family: `CLAUDE.md`, RULES, antislop, `DESIGN.md`, PHILOSOPHY.md's checklist | F1 |
| F3 | ShiftLedger: CDN out, the theme per user, tests, the security pass | F1 |
| F4 | The media-server companion: config defaults, tests | F1 |
| F5 | The look: the shared themes on the simulator, and on whichever other apps the owner picks | phase A2's `design/themes.css` |

Each phase starts with a design note and the owner's OK (RULES §3). The multicade config stops after F1.

**Owner-only steps:**
- Exporting the simulator's plugin work, which is on the owner's PC.
- Any history rewrite.
- Every merge and deploy.

## F0: the owner's decisions

1. **Membership:** which repositories join the family, with a row in RULES §1, and which take only the safety standard. Proposed: the simulator joins; ShiftLedger and the media-server companion take safety only. (gdd-site's membership was decided on 2026-12-13.)
2. **Licenses:** for the simulator and ShiftLedger, alongside GATBOX's, which is still open.
3. **History:** rewrite or leave, for each public repository.
4. **The look of ShiftLedger and the media-server companion:** the shared themes without the GDD name, or left as they are.
5. **The simulator's `GEMINI.md`:** keep it, point it at `CLAUDE.md`, or remove it.

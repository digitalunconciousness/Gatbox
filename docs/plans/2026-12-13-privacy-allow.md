# The privacy check: an allow= setting

**GDD · 2026-12-13 · a design note; the owner OK'd it on 2026-12-14, and it is built in the same PRs.**

## Why

The GDD site has a public hostname, named in its own repository and nowhere else. On 2026-12-13 a
commit holding only that hostname was checked by `scripts/privacy_check.sh` in a scratch repository,
and one of the owner's patterns matched it. The same pattern still has to catch the domain's other
hostnames, and look-alikes of the site's name with a letter added in front or a label added after it.
The site repository can't be pushed while the check refuses its own address, and the check can't be
loosened for the other hostnames.

## What changes

One new setting in a repository's `.githooks/privacy.conf`:

```
allow=<extended regex>   a hostname the owner's patterns ignore in this repository
```

- **Only section 4 (the owner's patterns) reads it.** Before a pattern is tried on an added line, a file
  name or a commit message, each match of an `allow=` regex is cut out of the text and replaced by one
  space. The pattern then runs on what's left. Sections 1 to 3 and 5 don't change.
- **A match is cut only when it stands as a whole hostname.** The character before it can't be a letter,
  digit, `.` or `-`. The character after it can't be a letter, digit or `-`, and can't be a `.` followed
  by a letter or digit, so a sentence's full stop still counts as a boundary. The script adds these edges
  itself, so the regex in the file is only the name. A match that contains whitespace is never cut.
- **Example, with invented values:** pattern `widgetcorp\.test` and `allow=wars\.widgetcorp\.test`. The
  cut removes `https://wars.widgetcorp.test/log/` and "…at wars.widgetcorp.test.", and leaves
  `files.widgetcorp.test`, `xwars.widgetcorp.test` and `wars.widgetcorp.test.example` for the pattern
  to catch.
- **Case is kept as written.** The owner's patterns are case-sensitive, and so are `allow=` regexes.
- **An `allow=` line in privacy.conf is checked like any other line.** Nothing is exempted by path. The
  escaped form of the site's name in that file doesn't trip today's patterns (checked 2026-12-13). If a
  later pattern catches it, the push is refused and the line is rewritten (`\.` becomes `[.]`).
- **The output counts the settings without printing them,** on a line of its own after the pattern
  count (`(1 allow= setting(s) from .githooks/privacy.conf)`), so the existing `(N pattern(s) loaded)`
  line and the siblings' tests that read it don't change.
- **Only gdd-site's privacy.conf gets an `allow=` line.** GATBOX, cabcrawl and the tracker carry the new
  script with none, so their checks behave exactly as before.
- **gdd-site's `tools/check_content.py` reads the same `allow=` lines** with the same edges, so the
  content check and the push check agree.

Implementation: an awk function in section 4 does the cut (`match()` in a loop, POSIX ERE, the same
dialect as `grep -E`). No new dependency.

## Repositories and files

- GATBOX: `scripts/privacy_check.sh`, `tests/test-hooks.sh` (the cases below), this note. One PR.
- cabcrawl and ArcadeTech-Tracker: the same `scripts/privacy_check.sh` bytes, one PR each, landing with
  GATBOX's. GATBOX's CI compares the copies on the hubs' default branches, so it stays red until all
  three are merged.
- gdd-site: the same script from its first commit, its `privacy.conf` with the one `allow=` line, and
  check_content.py's matching code (S1).
- `.githooks/pre-push` is unchanged. RULES §6 names the settings (`forbid=`, `allow_address=`); it gains
  `allow=` in these same PRs, with CHECKSUMS regenerated, in all four repositories.

## Tests (tests/test-hooks.sh, invented values only)

With the pattern `widgetcorp\.test` and `allow=wars\.widgetcorp\.test`:

1. `see wars.widgetcorp.test` passes.
2. `https://wars.widgetcorp.test/log/` and `at wars.widgetcorp.test.` pass.
3. `files.widgetcorp.test`, `xwars.widgetcorp.test` and `wars.widgetcorp.test.example` are refused.
4. `wars.widgetcorp.test and files.widgetcorp.test` on one line is refused.
5. With a too-wide `allow=.*`, `wars.widgetcorp.test files.widgetcorp.test` is still refused.
6. With no `allow=` line, `wars.widgetcorp.test` is refused, as today.
7. No refusal shows the pattern, the allowed text or the matched text.
8. The count line reports the allow= settings.

## Risks

- **An allow= regex written too wide hides a leak.** The script sets the hostname edges and never cuts
  across whitespace, so even `.*` clears one token at most. Reviewing privacy.conf in each PR is the
  backstop, as it is for `allow_address=`.
- **A sibling repository that is behind** fails GATBOX's CI until its PR is merged. That is the existing
  vendoring rule, not a new risk.

## Undo

Close the PRs. Once merged, removing gdd-site's `allow=` line restores today's behaviour there.

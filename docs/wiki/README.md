# docs/wiki

The source of the repository's GitHub wiki. `.github/workflows/wiki.yml` copies this folder to the
wiki on every push to `main` that touches it, and replaces whatever the wiki held. This README
stays here and isn't published.

- One page per file; the file name is the page name (`Getting-Started.md` → "Getting Started").
- `_Sidebar.md` and `_Footer.md` show on every page.
- Pages describe what's built and installed. A plan is linked, not described as done.
- The owner's voice and the antislop rules apply (`docs/agents/RULES.md` §5). The pages speak as her: "I" for
  GATBOX and the software, "we" for work on a real game, and Claude by name for its own work.

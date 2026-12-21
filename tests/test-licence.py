#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The licence (NOTICE): AGPL-3.0 with an attribution term under its section 7(b).

Checks that LICENSE is the FSF's text, that NOTICE carries the term and names files that exist,
that every source file of GATBOX's own names NOTICE in its header, and that the credit shows on
the dashboard's SYSTEM tab and the phone pages.
    python3 tests/test-licence.py
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))

HEADER = "Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE."
CREDIT = "GATBOX by Greybard Diagnostic and Design"
SOURCE = "https://github.com/digitalunconciousness/Gatbox"
# sha256 of the AGPL-3.0 text as the FSF publishes it (agpl-3.0.txt), the same in all three repositories.
AGPL_SHA256 = "8486a10c4393cee1c25392769ddd3b2d6c242d6ec7928e1414efff7dfb2f07ef"

# Not GATBOX's own source, or not a source file: documents (CC BY 4.0), vendored files, system
# config the bootstrap installs (rule 5), and the files shared byte-for-byte with the other repositories.
SKIP_DIRS = ("docs/", ".claude/", ".githooks/", ".github/", "bootstrap/files/", "data/")
SKIP_FILES = {"scripts/privacy_check.sh"}
SOURCE_EXT = {".py", ".sh", ".js", ".css", ".html"}

fails = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


def own_sources():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    for rel in out.decode().split("\0"):
        if not rel or rel.startswith(SKIP_DIRS) or rel in SKIP_FILES:
            continue
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        ext = os.path.splitext(rel)[1]
        if ext in SOURCE_EXT:
            yield rel
        elif not ext:
            with open(path, "rb") as f:
                if f.read(2) == b"#!":
                    yield rel


def main():
    with open(os.path.join(ROOT, "LICENSE"), "rb") as f:
        check(hashlib.sha256(f.read()).hexdigest() == AGPL_SHA256, "LICENSE is the FSF's AGPL-3.0 text")

    with open(os.path.join(ROOT, "NOTICE"), encoding="utf-8") as f:
        notice = f.read()
    flat = " ".join(notice.split())
    check("Copyright 2026 Greybard Diagnostic and Design" in notice, "NOTICE names the copyright holder")
    check("either version 3 of the License, or (at your option) any later version" in flat, "NOTICE names the licence and version")
    check("Additional term under section 7(b)" in notice and f'"{CREDIT}"' in flat and SOURCE in flat,
          "NOTICE carries the attribution term")
    for p in (".claude/skills", "docs/antislop/LICENSE", "bootstrap/files/minipro-0.7.4"):
        check(p in notice and os.path.exists(os.path.join(ROOT, p)), f"NOTICE lists {p}, and it exists")
    for d in (".claude/skills/antislop-human", ".claude/skills/antislop-ui"):
        check(os.path.isfile(os.path.join(ROOT, d, "LICENSE-web-quality-skills")),
              f"{d} keeps its LICENSE-web-quality-skills")

    files = list(own_sources())
    missing = []
    for rel in files:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            head = [f.readline() for _ in range(3)]
        if not any(HEADER in ln for ln in head):
            missing.append(rel)
    check(len(files) > 100 and not missing,
          f"all {len(files)} source files name NOTICE in their header"
          + (f" (missing: {', '.join(missing[:8])}{' …' if len(missing) > 8 else ''})" if missing else ""))

    with open(os.path.join(ROOT, "web/dash/index.html"), encoding="utf-8") as f:
        dash = f.read()
    about = dash[dash.find('id="sy-about"'):]
    about = about[:about.find("</div>")]
    check(CREDIT in about and SOURCE in about and "no warranty" in about.lower(),
          "the dashboard's SYSTEM tab shows the credit, the source and the warranty line")

    from gatboxweb import phone
    page = phone.page("t", "<p>x</p>")
    check(CREDIT in page and f'href="{SOURCE}"' in page and "no warranty" in page.lower(),
          "every phone page carries the credit, a link to the source and the warranty line")

    print(f"\n{len(fails)} failed" if fails else "\nall passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

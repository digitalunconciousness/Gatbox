# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""Burn profiles: the T48's write allowlist (2026-12-16, the owner, for the SegaSonic IC17).

A burn needs a profile that names its part, and the profile must be complete:
  part        minipro's exact name (its chip-ID check is what proves the chip in the socket is that part)
  package     the part name's own @suffix (DIP40 for AM27C1024@DIP40)
  adapter     what the chip sits in on the T48: "none" when it goes straight in the socket
  byte_order  "as-read" or "swapped": how the file's 16-bit words relate to MAME's. A dump of the original chip says
              which (gatbox-dump's byte_order_seen); a byte-wide part is always as-read
  expect      the image the chip must get: "sha256", "sha1", or MAME's "mame" set and "rom" (checked against MAME's own
              driver list when the burn runs). Every one given must match, or the burn is refused
The file is data/gatbox-burn-profiles.json, installed to /usr/local/share/gatbox. gatbox-dump checks a profile before a
blank check or a burn; gatbox-web shows it on the DUMP tab. Both use these rules, so they can't disagree.
"""
import json
import re

FILE = "gatbox-burn-profiles.json"
BYTE_ORDERS = ("as-read", "swapped")
HEX = {"sha256": re.compile(r"^[0-9a-f]{64}$"), "sha1": re.compile(r"^[0-9a-f]{40}$")}
MAME_SET = re.compile(r"^[a-z0-9_]{1,32}$")
EDIT = "data/gatbox-burn-profiles.json, then re-run the bootstrap"


class ProfileError(Exception):
    """A profile problem, for the person at the T48: what, and what to do."""
    def __init__(self, what, hint=""):
        super().__init__(what)
        self.what, self.hint = what, hint


def load(path):
    """{id: profile} from PATH. A missing or broken file is an error: a burn can't go ahead without its profile."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        raise ProfileError(f"no burn profiles ({path}): a burn needs a profile for its part", f"add {EDIT}")
    except (OSError, ValueError) as e:
        raise ProfileError(f"the burn profiles can't be read ({path}): {e}", f"fix {EDIT}")
    profs = d.get("profiles") if isinstance(d, dict) else None
    if not isinstance(profs, dict):
        raise ProfileError(f'the burn profiles file has no "profiles" ({path})', f"see {EDIT}")
    return {k: v for k, v in profs.items() if isinstance(k, str) and isinstance(v, dict)}


def pick(profs, part, wanted=None):
    """(id, profile) for a burn of PART: the one asked for, else the only one naming PART. None naming it: PART isn't on
    the allowlist."""
    if wanted:
        p = profs.get(wanted)
        if p is None:
            raise ProfileError(f"no burn profile {wanted!r}", f"pick one from {EDIT.split(',')[0]}")
        if p.get("part") != part:
            raise ProfileError(f"burn profile {wanted} is for {p.get('part')}, not {part}",
                               f"use {p.get('part')}, or another profile")
        return wanted, p
    mine = sorted(k for k, p in profs.items() if p.get("part") == part)
    if not mine:
        raise ProfileError(f"{part} isn't on the burn allowlist: no burn profile names it",
                           "add a profile for this chip (part, package, adapter, byte order, expected image) to " + EDIT)
    if len(mine) > 1:
        raise ProfileError(f"{len(mine)} burn profiles name {part} ({', '.join(mine)}): which one?",
                           "choose the profile (--profile ID; the dashboard: PROFILE)")
    return mine[0], profs[mine[0]]


def has_expect(p):
    e = p.get("expect") if isinstance(p.get("expect"), dict) else {}
    return any(isinstance(e.get(k), str) and HEX[k].match(e[k].lower()) for k in HEX) \
        or (isinstance(e.get("mame"), str) and MAME_SET.match(e["mame"]) and isinstance(e.get("rom"), str) and e["rom"] != "")


def gaps(part, p, words=None):
    """What profile P still lacks for PART, in words (empty: complete). A profile that contradicts the part is an error.
    WORDS: whether the part is 16-bit (minipro -d), None when not known (then a byte_order isn't checked against it)."""
    out = []
    pkg = part.partition("@")[2]
    if not isinstance(p.get("package"), str) or not p["package"].strip():
        out.append("package")
    elif pkg and p["package"].strip().upper() != pkg.upper():
        raise ProfileError(f"the profile's package ({p['package']}) isn't {part}'s ({pkg})", f"fix {EDIT}")
    if not isinstance(p.get("adapter"), str) or not p["adapter"].strip():
        out.append('adapter (what the chip sits in on the T48: "none" when it goes straight in the socket)')
    bo = p.get("byte_order")
    if bo not in BYTE_ORDERS:
        out.append('byte_order ("as-read" or "swapped": a dump of the original chip says which, under MAME)')
    elif bo == "swapped" and words is False:
        raise ProfileError(f"the profile says byte_order swapped, but {part} is byte-wide", "set byte_order to as-read")
    if not has_expect(p):
        out.append('expect (the image it must be: a sha256, a sha1, or MAME\'s "mame" set and "rom")')
    return out


def expect_text(p):
    """The expected image in words, for a screen."""
    e = p.get("expect") if isinstance(p.get("expect"), dict) else {}
    parts = []
    if isinstance(e.get("mame"), str) and isinstance(e.get("rom"), str):
        parts.append(f"MAME {e['mame']}/{e['rom']}")
    for k in ("sha256", "sha1"):
        if isinstance(e.get(k), str):
            parts.append(f"{k.upper().replace('SHA', 'SHA-')} {e[k][:12]}…")
    return " · ".join(parts) or None


def listing(profs):
    """Every profile with what it lacks, for gatbox-web's GET /api/burn/profiles."""
    out = []
    for pid in sorted(profs):
        p = profs[pid]
        part = p.get("part") if isinstance(p.get("part"), str) else ""
        try:
            missing, error = gaps(part, p), None
        except ProfileError as e:
            missing, error = [], e.what
        out.append({"id": pid, "label": p.get("label"), "part": part, "package": p.get("package"),
                    "adapter": p.get("adapter"), "byte_order": p.get("byte_order"), "expect": expect_text(p),
                    "gaps": missing, "error": error, "complete": not missing and error is None})
    return out

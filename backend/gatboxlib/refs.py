# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The test-fixture library, REFERENCES (docs/plans/2026-12-08-sweep-and-fixtures.md): stored images the owner marked as known good
("this card ran the game"), and MAME's own disks in the store's _chd/ folder. Pure: what a reference is, whether the sweep still
trusts it, which references a drive is checked against, and the answer in words. gatbox-disk reads the drive (its refcheck op) and
edits the sidecar's mark (its reference op); gatbox-web lists them. Nothing here reads a drive or writes a file.

A reference image is marked in its sidecar: "reference": {"at", "date", "note"}. Its bytes never change.
"""
from . import chd as CHD
from . import sweep as SW


def mark(side):
    """The sidecar's reference mark, or None."""
    m = (side or {}).get("reference")
    return m if isinstance(m, dict) else None


def image_ref(rel, side):
    """A marked image as a reference: what the list shows and what a drive is hashed against (its SHA-256 over its bytes)."""
    m = mark(side) or {}
    mame = side.get("mame")                 # a sidecar's {"state", ...}, or disks.images()' state alone
    return {"kind": "image", "key": rel, "label": side.get("label"), "machine": side.get("machine") or "unassigned",
            "media": side.get("media"), "bytes": side.get("bytes"), "sha256": side.get("sha256"), "sha1": side.get("sha1"),
            "mame": mame.get("state") if isinstance(mame, dict) else mame, "note": m.get("note") or "", "at": m.get("at")}


def chd_ref(row):
    """A CHD in _chd/ (a chd.list_chds() row) as a reference: MAME's disk, hashed by its data SHA-1 over its logical size."""
    m = row.get("mame") or {}
    return {"kind": "chd", "key": row["file"], "label": row["file"], "machine": m.get("machine"), "set": m.get("set"),
            "disk": m.get("disk"), "desc": m.get("desc"), "bytes": row.get("logical"), "data_sha1": row.get("data_sha1"),
            "sha1": row.get("sha1"), "error": row.get("error")}


def distrust(ref, sweep_state):
    """Why the sweep says not to trust this reference, or None. A reference whose last check didn't match is never matched against:
    a drive that "matches" a damaged copy proves nothing. Not checked yet is not distrust."""
    if ref["kind"] == "image":
        r = ((sweep_state or {}).get("images") or {}).get(ref["key"])
        if r and r.get("state") and r.get("state") != "match" and (not r.get("sha256") or r.get("sha256") == ref.get("sha256")):
            return f"its last integrity check didn't pass: {SW.words(r)}"
        return None
    r = ((sweep_state or {}).get("chds") or {}).get(ref["key"])
    if r and r.get("state") in ("bad", "unreadable"):
        return f"its last integrity check didn't pass: {SW.words(r)}"
    if ref.get("error"):
        return f"chdman can't read it: {ref['error']}"
    return None


def pick(refs, drive_bytes, sweep_state):
    """The references a drive of DRIVE_BYTES is hashed against -> (use, skipped [(ref, why)]). One bigger than the drive can't be
    on it; one with nothing to hash against, or one the sweep distrusts, is said and left out."""
    use, skipped = [], []
    for ref in refs:
        want = ref.get("sha256") if ref["kind"] == "image" else ref.get("data_sha1")
        if not isinstance(ref.get("bytes"), int) or ref["bytes"] <= 0 or not want:
            skipped.append((ref, "nothing to check against (no size or hash in its record)"))
        elif ref["bytes"] > drive_bytes:
            skipped.append((ref, f"bigger than this drive ({ref['bytes']:,} bytes against {drive_bytes:,})"))
        else:
            why = distrust(ref, sweep_state)
            if why:
                skipped.append((ref, why))
            else:
                use.append(ref)
    return use, skipped


def matched(ref, digests):
    """Did the drive's first ref["bytes"] hash to the reference? DIGESTS: {length: {"sha1", "sha256"}} from one pass of the drive."""
    d = digests.get(ref["bytes"]) or {}
    return d.get("sha256") == ref.get("sha256") if ref["kind"] == "image" else d.get("sha1") == ref.get("data_sha1")


def nearest(refs, drive_bytes):
    """The reference image a differing drive is compared with, place by place: the drive's own size, or the biggest that fits."""
    imgs = [r for r in refs if r["kind"] == "image" and r["bytes"] <= drive_bytes]
    same = [r for r in imgs if r["bytes"] == drive_bytes]
    return (same or sorted(imgs, key=lambda r: r["bytes"]))[-1] if imgs else None


def name(ref):
    """A reference as the 7" names it."""
    if ref["kind"] == "chd":
        return f"MAME's {ref['set']} ({ref['disk']})" if ref.get("set") else f"the CHD {ref['key']}"
    return f"{ref.get('label') or ref['key']} ({ref.get('machine') or 'unassigned'})"


def answer(machine, drive_bytes, use, skipped, digests, compared=None):
    """The refcheck's result: MATCH, DIFFERS or NONE, with every reference tried and why any was left out.
    COMPARED: chd.differences' (bytes, places, exact) against nearest(use), when no reference matched."""
    who = f"for {machine}" if machine and machine != "unassigned" else "at all"
    out = {"machine": machine or "unassigned", "drive_bytes": drive_bytes,
           "tried": [{"kind": r["kind"], "key": r["key"], "name": name(r), "bytes": r["bytes"], "match": matched(r, digests)} for r in use],
           "skipped": [{"kind": r["kind"], "key": r["key"], "name": name(r), "why": why} for r, why in skipped]}
    if not use:
        out.update(state="none", why=f"NO REFERENCE {who} that this drive could hold" + (
            f": {len(skipped)} left out (see why below)" if skipped else ". Mark a known-good image as a reference, or copy MAME's CHD "
                                                                        "into the store's _chd/ folder"))
        return out
    hits = [r for r in use if matched(r, digests)]
    if hits:
        best = sorted(hits, key=lambda r: (r["kind"] != "image", -r["bytes"]))[0]
        rest = drive_bytes - best["bytes"]
        out.update(state="match", ref={"kind": best["kind"], "key": best["key"], "name": name(best), "bytes": best["bytes"]},
                   unread=rest, why=f"MATCHES {name(best)}, byte for byte over its {best['bytes']:,} bytes" + (
                       f". The last {rest:,} bytes of the drive weren't read: they are past the reference" if rest else ""))
        return out
    near = nearest(use, drive_bytes)
    out.update(state="differs")
    if near is None or compared is None:
        out["why"] = (f"DIFFERS from every reference {who} ({len(use)} tried). None is an image to compare it with place by place: "
                      "READ the drive, then MAME CHECK says where it differs from MAME's disk")
        return out
    total, places, exact = compared
    few = len(places) <= CHD.FEW_PLACES and total <= CHD.FEW_SHARE * near["bytes"]
    out.update(ref={"kind": "image", "key": near["key"], "name": name(near), "bytes": near["bytes"]},
               bytes=total, places=len(places), where=places[:20], exact=exact, verdict="written" if few else "other",
               why=(f"DIFFERS from {name(near)}: {'' if exact else 'at least '}{total:,} bytes in {len(places)} "
                    f"place{'s' if len(places) != 1 else ''}. " + (
                        "Most likely this version, and the game has written to these areas (audits, settings)" if few
                        else "Another version of the game, or damage")))
    return out

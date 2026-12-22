# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""The HTTP server: one ThreadingHTTPServer on :80, a routes table, and the SSE stream.

API rules: everything under /api/ speaks JSON and fails as {"error": …}. Writes (PUT/POST/DELETE) need
Content-Type: application/json, so a page on some other site can't press buttons here with a plain form post
(a cross-site JSON request needs a CORS preflight, which this server never grants). Bodies are at most 4 KB.
Nothing from a request becomes a path unless it's first matched against a whitelist (session names, roster slugs,
font names).
"""
import html
import json
import math
import os
import re
import sys
import subprocess
import threading
import urllib.parse
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import (browse, captures, config, devices, disk, dump, games, hubgames, hubs, libconflicts, libsource, libsync_api, logic,
               mame, mame_request, manual_request, manuals, meter, orders, phone, privacy, report, rom_check, romsync,
               roster, sessions, system, titles, wifi, writelog)
from .live import LIVE
from .meter import Bad

BODY_MAX = 4096
SSE_MAX = 8            # live clients at once; each holds a thread
BACKLOG_MAX = 7200     # samples a client can ask for on connect (the live ring's size)


def clean(x):
    """JSON-safe: NaN/inf -> null (the report can produce them; JSON can't carry them)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def q1(q, k, default=None):
    return q.get(k, [default])[0]


# --- phone view (the URLs from before the API: every one keeps working) ---------------------
def get_index(h, m, q):
    h.send(200, phone.index(q, h.is_local()))


def get_detail(h, m, q):
    name = m["name"]
    if not config.log_path(name):
        return h.not_found()
    h.send(200, phone.detail(name, q))


def get_png(h, m, q):
    name = m["name"]
    if not config.log_path(name):
        return h.not_found()
    _, png = report.run(name, *phone.window(q), *phone.span(q))
    if not png:
        return h.not_found()
    with open(png, "rb") as f:
        h.send(200, f.read(), "image/png")


def get_pdf(h, m, q):
    name = m["name"]
    if not config.log_path(name):
        return h.not_found()
    t0, t1 = phone.span(q)
    fn = f"gatbox_{name[:-4]}" + (f"_{(t0 or 'start')}_{(t1 or 'end')}".replace(":", "") if (t0 or t1) else "") + ".pdf"
    h.send(200, report.make_pdf(name, *phone.window(q), t0, t1), "application/pdf",
           [("Content-Disposition", f'inline; filename="{fn}"')])


def get_csv(h, m, q):
    p = config.log_path(m["name"])
    if not p:
        return h.not_found()
    with open(p, "rb") as f:
        h.send(200, f.read(), "text/csv", [("Content-Disposition", f'attachment; filename="{m["name"]}"')])


_labels_lock = threading.Lock()


def get_labels(h, m, q):
    """The QR label sheet (gatbox-labels) as a PDF: the command card + every machine on the floor. Rebuilt when the
    roster, the machines added on the dashboard, or the tool change."""
    from gatboxlib import profiles

    def mt(p):
        try:
            return os.stat(p).st_mtime_ns
        except OSError:
            return 0
    rp, ap = os.path.join(profiles.data_dir(), profiles.ROSTER_FILE), os.path.join(config.CTRL, profiles.ADDED_FILE)
    if not (mt(rp) or mt(ap)) or not mt(config.LABELS):
        return h.send(503, phone.page("No labels", "<h1>No roster or no gatbox-labels on this Pi</h1>"))
    key = f"{mt(rp)}_{mt(ap)}_{mt(config.LABELS)}"                  # machines added on the dashboard count too
    out = os.path.join(config.CACHE, f"labels_{key}.pdf")
    with _labels_lock:
        if not os.path.exists(out):
            os.makedirs(config.CACHE, exist_ok=True)
            for old in os.listdir(config.CACHE):
                if old.startswith("labels_"):
                    os.remove(os.path.join(config.CACHE, old))
            r = subprocess.run([config.LABELS, "-o", out], capture_output=True, text=True, timeout=300)
            if r.returncode or not os.path.exists(out):
                return h.send(500, phone.page("Labels failed", f"<pre>{html.escape(r.stderr or r.stdout)}</pre>"))
    with open(out, "rb") as f:
        h.send(200, f.read(), "application/pdf", [("Content-Disposition", 'inline; filename="gatbox-labels.pdf"')])


def get_roster_json(h, m, q):
    """The roster for the maintenance app to import: the installed file plus the machines added on the dashboard."""
    body = roster.export()
    if body is None:
        return h.send(503, phone.page("No roster", "<h1>No roster on this Pi</h1>"))
    h.send(200, body, "application/json; charset=utf-8",
           [("Content-Disposition", 'attachment; filename="gatbox-barcade-roster.json"')])


def get_font(h, m, q):
    if m["file"] not in config.FONT_FILES:
        return h.not_found()
    try:
        with open(os.path.join(config.FONTS, m["file"]), "rb") as f:
            h.send(200, f.read(), "font/ttf", cache="public, max-age=31536000, immutable")
    except OSError:
        h.not_found()                                   # not installed: the page falls back to system fonts


def post_control(h, m, q):
    """The phone view's Start/Stop (a plain form post; POST-redirect-GET so a refresh doesn't press it again)."""
    n = int(h.headers.get("Content-Length") or 0)
    form = parse_qs(h.rfile.read(min(n, 1024)).decode(errors="replace"))
    action = q1(form, "action", "")
    if action not in ("start", "stop"):
        return h.send(400, phone.page("Bad request", "<h1>Bad request</h1><a href='/'>Back</a>"))
    meter.stop() if action == "stop" else meter.request_start()
    h.log_line(f"control: {action}")
    LIVE.emit("state", meter.state(full=False))
    h.send(303, b"", extra=[("Location", "/?" + h.url.query if h.url.query else "/")])


def api_library_mame(h, m, q):
    """GET /api/library/mame: the chip-list job for games added after the seed (spool installed? busy? who's waiting?)."""
    h.json(200, mame_request.status())


def api_library_conflicts(h, m, q):
    h.json(200, libconflicts.listing())


def api_library_conflict_choose(h, m, q):
    """POST /api/library/conflicts/resolve {key, keep, deck, archive}: the Pi's own screen only."""
    out = libconflicts.choose(h.body(), h.is_local())
    h.log_line(f"library: conflict {out['key']}: keep the {out['keep']}'s")
    h.json(200, out)


# --- the library sync's door (gatbox-sync, on loopback): see libsync_api -----------------------------------------------------------
def sync_changes(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.changes(q))


def sync_records(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.apply(libsync_api.read_json(h)))


def sync_digest(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.digest())


def sync_files(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.files())


def sync_file_read(h, m, q):
    libsync_api.local_only(h)
    data, start, end, total = libsync_api.read_range(m["sha"], h.headers.get("Range"))
    h.send(206, data, "application/octet-stream", extra=[("Content-Range", f"bytes {start}-{end}/{total}")])


def sync_stage_begin(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.stage_begin(libsync_api.read_json(h)))


def sync_stage_part(h, m, q):
    libsync_api.local_only(h)
    if (h.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/octet-stream":
        raise Bad(415, "Content-Type must be application/octet-stream")
    try:
        n = int(h.headers.get("Content-Length") or "")
    except ValueError:
        raise Bad(411, "Content-Length is required") from None
    if not 0 < n <= libsync_api.PART_SIZE:
        raise Bad(413, f"a part is at most {libsync_api.PART_SIZE} bytes")
    h.json(200, libsync_api.stage_part(m["sha"], int(m["n"]), h.rfile.read(n)))


def sync_stage_finish(h, m, q):
    libsync_api.local_only(h)
    out = libsync_api.stage_finish(m["sha"])
    if out.get("placed"):
        h.log_line(f"library sync: a manual from the archive placed ({', '.join(p['game'] for p in out['placed'])})")
        LIVE.emit("manuals", {"slug": out["placed"][0]["game"], "file": out["placed"][0]["file"], "title": "from the archive"})
    h.json(200, out)


def sync_resolutions(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.resolutions())


def sync_resolutions_done(h, m, q):
    libsync_api.local_only(h)
    h.json(200, libsync_api.resolutions_done(libsync_api.read_json(h)))


def get_kiosk_state(h, m, q):
    h.send(200, json.dumps({"exit_at": phone.kiosk_at("kiosk-exit"), "shutdown_at": phone.kiosk_at("kiosk-shutdown")}),
           "application/json")


def post_kiosk(h, m, q):
    """EXIT KIOSK / SHUT DOWN: the Pi's own screen only, never a phone. gatbox-kiosk-launch acts on the change."""
    what = m["what"]
    if not h.is_local():
        return h.send(403, phone.page("Forbidden", f"<h1>{what.upper()} works on the Pi's own screen only</h1>"))
    os.makedirs(config.CTRL, exist_ok=True)
    with open(os.path.join(config.CTRL, f"kiosk-{what}"), "w") as f:
        f.write(f"{int(time.time())}\n")
    h.log_line(f"kiosk: {what}")
    h.send(204, b"")


# --- the dashboard (M5): static files from config.DASH ---------------------------------------
def get_dash_redirect(h, m, q):
    h.send(301, b"", extra=[("Location", "/dash/")])


def get_dash(h, m, q):
    name = m.get("file") or "index.html"
    if name != "index.html" and not config.DASH_FILE.match(name):
        return h.not_found()
    try:
        with open(os.path.join(config.DASH, name), "rb") as f:
            body = f.read()
    except OSError:
        return h.not_found()
    ctype = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
             "css": "text/css; charset=utf-8", "svg": "image/svg+xml"}[name.rsplit(".", 1)[1]]
    if name == "index.html" and privacy.on():       # PRIVACY: the page starts covered, before any script has asked
        body = body.replace(b'<html lang="en">', b'<html lang="en" class="priv">', 1)
    h.send(200, body, ctype, cache="no-cache")        # small files on a LAN: always check, so installs show at once


# --- JSON API ---------------------------------------------------------------------------------
def dash_version():
    """A fingerprint of the installed dashboard files: an open page reloads itself when it changes (an install), so the
    7" kiosk never keeps running old code (2026-09-29: the DUMP tab still said "arrives in M7" after the M7 install)."""
    parts = []
    for n in sorted(os.listdir(config.DASH)) if os.path.isdir(config.DASH) else []:
        try:
            st = os.stat(os.path.join(config.DASH, n))
            parts.append(f"{n}:{st.st_size}:{st.st_mtime_ns}")
        except OSError:
            pass
    return format(zlib.crc32("|".join(parts).encode()), "08x")      # stable across restarts (hash() isn't)


def api_system(h, m, q):
    h.json(200, dict(system.snapshot(), client={"local": h.is_local()},      # local = the Pi's own screen
                     dash_version=dash_version(), privacy=privacy.state()))


def api_privacy_get(h, m, q):
    h.json(200, privacy.state())


def api_privacy_post(h, m, q):
    """PRIVACY on or off. Every open page follows the event; it changes what they show, nothing else."""
    s = privacy.set_request(h.body())
    h.log_line(f"privacy: {'on' if s['on'] else 'off'}")
    h.json(200, s)
    LIVE.emit("privacy", s)


def api_meter(h, m, q):
    h.json(200, meter.snapshot())


def api_profile_get(h, m, q):
    h.json(200, meter.state())


def api_profile_put(h, m, q):
    new_file = meter.set_profile(h.body())
    st = meter.state()
    LIVE.emit("state", meter.state(full=False))
    h.json(200, dict(st, new_file=new_file))


def api_alarm_put(h, m, q):
    meter.set_alarm(h.body())
    st = meter.state(full=False)
    LIVE.emit("state", st)
    h.json(200, st)


def api_machine_get(h, m, q):
    slug = meter.resolved()["machine"]
    h.json(200, {"slug": slug, "entry": roster.entry(slug) if slug else None, "roster": roster.slugs() is not None})


def api_machine_put(h, m, q):
    b = h.body()
    if not isinstance(b, dict) or not isinstance(b.get("slug"), str):
        raise Bad(400, 'expected {"slug": "<roster slug>"}')
    changed, new_file = meter.set_machine(b["slug"])
    if changed:
        LIVE.emit("state", meter.state(full=False))
    h.json(200, {"slug": b["slug"], "changed": changed, "new_file": new_file, "entry": roster.entry(b["slug"])})


def api_phase_put(h, m, q):
    """PUT /api/phase {"phase": "as_found" | "as_left" | null} (Phase 8): what the session is, for a machine whose hub
    takes jobs. A change starts a new file, like a machine change."""
    b = h.body()
    if not isinstance(b, dict) or "phase" not in b:
        raise Bad(400, 'expected {"phase": "as_found" | "as_left" | null}')
    changed, new_file = meter.set_phase(b["phase"])
    if changed:
        LIVE.emit("state", meter.state(full=False))
    h.json(200, {"phase": b["phase"], "changed": changed, "new_file": new_file})


# --- TOUCH TEST (the 7" box, 2026-10-26): where a finger aims vs where the touch lands. The panel reports 1:1
# (WS170120, ABS 0-1024 x 0-600, no calibration), so a steady offset left over is the fingertip's contact patch and
# the parallax through its glass: a libinput calibration matrix can shift every touch by it. The runs are kept so
# that matrix is made from measurements, not a guess (hard rule 12).
TOUCH_RUNS = 10


def _touch_runs():
    try:
        with open(os.path.join(config.CTRL, "touchtest.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return []
    return d.get("runs", []) if isinstance(d, dict) and isinstance(d.get("runs"), list) else []


def api_touchtest_get(h, m, q):
    """GET /api/touchtest: the TOUCH TEST's runs, newest last."""
    h.json(200, {"runs": _touch_runs()})


def api_touchtest_post(h, m, q):
    """POST /api/touchtest {"w", "h", "taps": [{"tx", "ty", "x", "y"}, ...]}: one run -- each cross's centre (tx, ty)
    and where the touch landed (x, y), in CSS px of a w x h screen. Kept (the last ten) with the mean offset and its
    spread."""
    b = h.body()
    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and -1000 <= v <= 10000
    taps = b.get("taps") if isinstance(b, dict) else None
    if (not isinstance(taps, list) or not 1 <= len(taps) <= 40 or not num(b.get("w")) or not num(b.get("h"))
            or not all(isinstance(x, dict) and all(num(x.get(k)) for k in ("tx", "ty", "x", "y")) for x in taps)):
        raise Bad(400, 'expected {"w", "h", "taps": [{"tx", "ty", "x", "y"}, ...]}: 1 to 40 taps, numbers')
    taps = [{k: x[k] for k in ("tx", "ty", "x", "y")} for x in taps]
    dx, dy = [x["x"] - x["tx"] for x in taps], [x["y"] - x["ty"] for x in taps]
    def mean(a):
        return sum(a) / len(a)
    def sd(a):
        return (sum((v - mean(a)) ** 2 for v in a) / len(a)) ** 0.5
    run = {"at": round(time.time(), 3), "w": b["w"], "h": b["h"], "n": len(taps), "dx": round(mean(dx), 1),
           "dy": round(mean(dy), 1), "sdx": round(sd(dx), 1), "sdy": round(sd(dy), 1), "taps": taps}
    meter._write("touchtest.json", json.dumps({"runs": (_touch_runs() + [run])[-TOUCH_RUNS:]}))
    h.json(200, run)


def api_machine_delete(h, m, q):
    changed, new_file = meter.set_machine(None)
    if changed:
        LIVE.emit("state", meter.state(full=False))
    h.json(200, {"slug": None, "changed": changed, "new_file": new_file})


def api_mark(h, m, q):
    mark = meter.add_mark(h.body())
    LIVE.emit("mark", mark)
    h.log_line(f"mark: {mark['source']} {mark['label']!r}")
    h.json(201, mark)


_scans, _scans_lock = [], threading.Lock()      # the last few scans, for the DEVICES panel


def _ask(fn, *args):
    """Leave a Wi-Fi request, or 409 if one is already waiting. The spool is a single slot,
    and overwriting it loses the first request with nothing said."""
    try:
        return fn(*args)
    except wifi.Busy as e:
        raise Bad(409, str(e))


def api_wifi_get(h, m, q):
    """GET /api/wifi: saved SSIDs, what is in range, and the last outcome.

    The Pi's own screen only, like POST /api/burn. **No key is ever returned, at any level:
    there is no endpoint here that reads one back.**
    """
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: changing the network needs someone at the box")
    # `pending` is also what sweeps an abandoned request off the spool -- see wifi.pending().
    h.json(200, {"saved": wifi.saved(), "in_range": wifi.in_range(),
                 "last": wifi.last_outcome(), "pending": wifi.pending()})


def api_wifi_post(h, m, q):
    """POST /api/wifi {"ssid", "psk"} to join, or {"action": "scan"} to refresh what is in
    range. 202: gatbox-wifi does the work, because this process cannot.

    Loopback is not only authorization here. A join asked for over the hotspot would cut the
    connection making the request, and the 7" screen has no such problem.
    """
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: changing the network needs someone at the box")
    b = h.body()
    if not isinstance(b, dict):
        raise Bad(400, 'expected {"ssid": "<ssid>", "psk": "<key>"} or {"action": "scan"}')
    if b.get("action") == "scan":
        h.json(202, {"ok": True, "action": "scan", "id": _ask(wifi.request, "scan")})
        return
    ssid = b.get("ssid")
    if not isinstance(ssid, str) or not ssid.strip():
        raise Bad(400, "ssid: required")
    ssid = ssid.strip()
    if len(ssid.encode("utf-8")) > wifi.SSID_MAX:
        raise Bad(400, f"ssid: at most {wifi.SSID_MAX} bytes")
    psk = b.get("psk")
    if psk is not None and not isinstance(psk, str):
        raise Bad(400, "psk: text, or leave it out for an open network")
    rid = _ask(wifi.request, "join", ssid, psk or "")
    # The ssid is echoed; the key never is. The id is, so the card can tell this join's
    # outcome from the one before it.
    h.json(202, {"ok": True, "action": "join", "ssid": ssid, "id": rid})


def api_wifi_delete(h, m, q):
    """DELETE /api/wifi/<ssid>: forget a saved network. The Pi's own screen only."""
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: changing the network needs someone at the box")
    ssid = urllib.parse.unquote(m["ssid"])
    if not ssid.strip():
        raise Bad(400, "ssid: required")
    rid = _ask(wifi.request, "forget", ssid.strip())
    h.json(202, {"ok": True, "action": "forget", "ssid": ssid.strip(), "id": rid})


def _order_call(fn, *args):
    """Run an outbox call, turning its refusal into the API's own error shape."""
    try:
        return fn(*args)
    except orders.Bad as e:
        raise Bad(e.code, e.msg)


def api_orders_get(h, m, q):
    """GET /api/orders: the outbox, each entry queued or sent."""
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: an order goes to the hub as this box")
    h.json(200, orders.listing())


def api_orders_post(h, m, q):
    """POST /api/orders {"issue", "priority", "attach"}: raise one for the machine set.

    Loopback only. An order reaches the hub under this box's device identity, so without the
    gate anyone on the network could file orders attributed to the bench.
    """
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: an order goes to the hub as this box")
    entry = _order_call(orders.add, h.body())
    h.log_line(f"order: {entry['machine']} {entry['priority']} {entry['uid'][:8]}")
    h.json(201, entry)


def api_orders_tag(h, m, q):
    """POST /api/orders/tag {"order", "session_file", "note"}: attach a trace to an order the
    hub already has, instead of filing a duplicate."""
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: an order goes to the hub as this box")
    entry = _order_call(orders.tag, h.body())
    h.log_line(f"order tag: #{entry['order']} {entry['session_file']}")
    h.json(201, entry)


def api_orders_delete(h, m, q):
    """DELETE /api/orders/<uid>: cancel one that has not gone yet. The only undo there is --
    once the hub has an order there is no API to withdraw it."""
    if not h.is_local():
        raise Bad(403, "the Pi's own screen only: an order goes to the hub as this box")
    h.json(200, _order_call(orders.cancel, urllib.parse.unquote(m["uid"])))


def api_scan(h, m, q):
    """POST /api/scan {"code"}: gatbox-scand's codes. Loopback only: a scan means someone is at the box."""
    if not h.is_local():
        raise Bad(403, "scans come from gatbox-scand on the Pi itself")
    b = h.body()
    r = meter.scan(b.get("code") if isinstance(b, dict) else None)
    if r["action"] == "mark":
        LIVE.emit("mark", r["mark"])
    elif r["action"] in ("machine", "new"):
        LIVE.emit("state", meter.state(full=False))
    ev = {k: v for k, v in r.items() if k != "mark"}
    ev["at"] = round(time.time(), 3)
    with _scans_lock:
        _scans.append(ev)
        del _scans[:-10]
    LIVE.emit("scan", ev)
    h.log_line(f"scan: {r['code'][:80]!r} -> {r['action']}")
    h.json(200, r)


def api_session_new(h, m, q):
    h.body()                                            # checks the content type; the body itself is ignored
    meter.request_start()
    h.log_line("control: start (api)")
    LIVE.emit("state", meter.state(full=False))
    h.json(202, {"ok": True, "logging": LIVE.logging()})


def api_session_stop(h, m, q):
    h.body()
    meter.stop()
    h.log_line("control: stop (api)")
    LIVE.emit("state", meter.state(full=False))
    h.json(202, {"ok": True})


def api_captures_get(h, m, q):
    slug = q1(q, "machine") or meter.resolved()["machine"] or captures.UNASSIGNED
    h.json(200, {"machine": slug, "captures": captures.read(slug)})


def api_captures_post(h, m, q):
    b = h.body()
    if isinstance(b, dict) and "phase" in b:
        # SAVE READING's AS-FOUND / AS-LEFT (Phase 8): the session takes the phase, then the reading is saved. The
        # captures file keeps its columns; the phase is the session's, and that is what reaches the hub.
        changed, _ = meter.set_phase(b["phase"])
        if changed:
            LIVE.emit("state", meter.state(full=False))
    c = captures.add(b)
    LIVE.emit("capture", c)
    h.json(201, c)


def api_dump_get(h, m, q):
    h.json(200, dump.status())


def api_dump_post(h, m, q):
    req = dump.request(h.body())
    h.log_line(f"dump: {req['part']} {req['label']} -> {req['machine']}")
    LIVE.emit("dump", dump.status())
    h.json(202, req)


def api_burn_images(h, m, q):
    h.json(200, {"images": dump.images()})


def api_burn_profiles(h, m, q):
    h.json(200, dump.burn_profiles())


def api_dump_run(h, m, q):
    h.json(200, dump.run(m["id"]))


def api_dump_note(h, m, q):
    """POST /api/dump/note: an event for a run (POWER-ON, WARM RESET, a note). The Pi's own screen (not in PHONE_WRITES)."""
    req = dump.note_request(h.body())
    h.log_line(f"dump: {req['event']} {req.get('result') or ''} -> run {req['run']}")
    LIVE.emit("dump", dump.status())
    h.json(202, req)


def api_burn_blank(h, m, q):
    req = dump.blank_request(h.body())
    h.log_line(f"burn: blank check {req['part']} for {os.path.basename(req['image'])}")
    LIVE.emit("dump", dump.status())
    h.json(202, req)


def api_burn(h, m, q):
    """POST /api/burn: the Pi's own screen only (h.is_local()): the hold there is the arm."""
    req = dump.burn_request(h.body(), h.is_local())
    h.log_line(f"burn: ARMED {req['part']} ← {os.path.basename(req['image'])} ({req['armed']['by']})")
    LIVE.emit("dump", dump.status())
    h.json(202, req)


# --- LOGIC (the logic analyzer, docs/plans/2026-12-07-logic.md): the job captures, gatbox-web reads ----------------
def api_logic_status(h, m, q):
    h.json(200, logic.status())


def api_logic_scan(h, m, q):
    req = logic.scan_request()
    LIVE.emit("logic", logic.status())
    h.json(202, req)


def api_logic_presets(h, m, q):
    h.json(200, logic.presets())


def api_logic_captures(h, m, q):
    h.json(200, logic.captures(q))


def api_logic_capture_post(h, m, q):
    req = logic.capture_request(h.body())
    h.log_line(f"logic: capture {req['rate'] / 1e6:g} MHz x {req['ms']} ms {req['preset'] or '-'} -> {req['machine'] or 'unassigned'}")
    LIVE.emit("logic", logic.status())
    h.json(202, req)


def api_logic_clipcheck(h, m, q):
    req = logic.clipcheck_request(h.body())
    h.log_line(f"logic: clip check {req['preset'] or '-'}")
    LIVE.emit("logic", logic.status())
    h.json(202, req)


def api_logic_settings(h, m, q):
    h.json(200, logic.settings_request(h.body()))
    LIVE.emit("logic", logic.status())


def api_logic_capture(h, m, q):
    h.json(200, logic.summary(m["id"]))


def api_logic_view(h, m, q):
    h.json(200, logic.view(m["id"], q))


def api_logic_meta(h, m, q):
    req = logic.meta_request(m["id"], h.body())
    h.log_line(f"logic: edit {m['id']}" + (f" -> {req['machine'] or 'unassigned'}" if "machine" in req else ""))
    LIVE.emit("logic", logic.status())
    h.json(202, req)


def api_logic_compare(h, m, q):
    h.json(200, logic.compare(m["id"], q))


def api_logic_decode(h, m, q):
    h.json(200, logic.decode(m["id"], h.body()))


def api_logic_hunt(h, m, q):
    req = logic.hunt_request(h.body())
    h.log_line(f"logic: HUNT {req['rate'] / 1e6:g} MHz x {req['ms']} ms {req['preset'] or '-'} until {'/'.join(req['stop_on'])}")
    LIVE.emit("logic", logic.status())
    h.json(202, req)


def api_logic_stop(h, m, q):
    res = logic.stop_request()
    h.log_line("logic: STOP")
    LIVE.emit("logic", logic.status())
    h.json(200, res)


def api_logic_glitches(h, m, q):
    h.json(200, logic.glitches(m["id"], q))


def api_logic_overlay(h, m, q):
    h.json(200, logic.overlay(m["id"], q))


def get_logic_sr(h, m, q):
    """The .sr itself, for PulseView (streamed: a 24 MHz x 2 s capture of a busy bus is large)."""
    p = logic.sr_path(m["id"])
    size = os.path.getsize(p)
    h.send_response(200)
    h.send_header("Content-Type", "application/octet-stream")
    h.send_header("Content-Length", str(size))
    h.send_header("Content-Disposition", f'attachment; filename="{m["id"]}.sr"')
    h.send_header("X-Content-Type-Options", "nosniff")
    h.send_header("Cache-Control", "no-cache")
    h.end_headers()
    with open(p, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.wfile.write(chunk)


def get_logic_vcd(h, m, q):
    """The capture as VCD (GTKWave, PulseView), with its signal names (?names=0 keeps D0 to D7): LOGIC v4a B1."""
    logic.send_export(h, m["id"], "vcd", q)


def get_logic_csv(h, m, q):
    """The capture as CSV, one row per change (a spreadsheet, a script): LOGIC v4a B1."""
    logic.send_export(h, m["id"], "csv", q)


def api_disk_get(h, m, q):
    h.json(200, disk.status())


def api_disk_images(h, m, q):
    h.json(200, {"images": disk.images(), "mounted": disk.dl.store_mounted(), "send": disk.send_summary(), "sweep": disk.sweep_summary()})


def _disk_queued(h, req, what):
    h.log_line(f"disk: {what}")
    LIVE.emit("disk", disk.status())
    h.json(202, req)


def api_disk_read(h, m, q):
    req = disk.read_request(h.body())
    _disk_queued(h, req, f"read {req['device']} as {req['label']} -> {req['machine']} ({req['media']})")


def api_disk_retry(h, m, q):
    req = disk.retry_request(h.body())
    _disk_queued(h, req, f"retry {req['machine']}/{req['label']}")


def api_disk_chd(h, m, q):
    h.json(200, disk.chds())


def api_disk_references(h, m, q):
    h.json(200, disk.references())


def api_disk_reference(h, m, q):
    req = disk.reference_request(h.body())
    _disk_queued(h, req, f"{'mark' if req['mark'] else 'unmark'} {os.path.basename(req['image'])} as a reference")


def api_disk_refcheck(h, m, q):
    req = disk.refcheck_request(h.body())
    _disk_queued(h, req, f"check {req['device']} against the references for {req['machine']}")


def api_disk_sweep_get(h, m, q):
    h.json(200, disk.sweep_summary())


def api_disk_sweep_post(h, m, q):
    """SWEEP NOW: the Pi's own screen only (not in PHONE_WRITES). It reads the store; nothing is written but the request."""
    s = disk.sweep_now()
    h.log_line("disk: SWEEP NOW")
    h.json(202, s)


def api_disk_mame(h, m, q):
    req = disk.mame_request(h.body())
    _disk_queued(h, req, f"MAME check of {os.path.basename(req['image'])}")


def api_disk_incoming(h, m, q):
    h.json(200, disk.incoming())


def api_disk_import(h, m, q):
    req = disk.import_request(h.body())
    _disk_queued(h, req, f"import {req['file']} -> {req['machine']}/{req['label']} ({req['media']})")


def api_disk_file(h, m, q):
    req = disk.file_request(h.body())
    _disk_queued(h, req, f"file {os.path.basename(req['image'])} under {req['machine']}")


def api_disk_check(h, m, q):
    req = disk.check_request(h.body())
    _disk_queued(h, req, f"check {req['device']} for {os.path.basename(req['image'])}")


def api_disk_write(h, m, q):
    """POST /api/disk/write: the Pi's own screen only (h.is_local()): the hold there is the arm."""
    req = disk.write_request(h.body(), h.is_local())
    _disk_queued(h, req, f"WRITE ARMED {os.path.basename(req['image'])} -> {req['device']} ({req['armed']['by']})")


def api_disk_format_check(h, m, q):
    req = disk.format_check_request(h.body())
    _disk_queued(h, req, f"format check {req['device']} ({req['fs']})")


def api_disk_format(h, m, q):
    """POST /api/disk/format: the Pi's own screen only (h.is_local()): the hold there is the arm."""
    req = disk.format_request(h.body(), h.is_local())
    _disk_queued(h, req, f"FORMAT ARMED {req['device']} as {(req['check'].get('layout') or {}).get('made')} ({req['armed']['by']})")


def api_disk_formats(h, m, q):
    h.json(200, disk.formats())


def api_disk_record(h, m, q):
    """GET /api/disk/record?image=REL: the job record of one stored image (the bench procedure's Appendix B)."""
    h.json(200, disk.record(q1(q, "image")))


def api_writes(h, m, q):
    """GET /api/writes?kind=&limit=: the hardware writes the deck logged (burns, disk writes, restores, formats, HOLES), newest first."""
    h.json(200, writelog.writes(q1(q, "kind") or None, q1(q, "limit")))


def api_record(h, m, q):
    """GET /api/record?kind=&id=: the printable record of one procedure (a session, a dump, a burn, a disk job or a LOGIC capture)."""
    h.json(200, writelog.record(q1(q, "kind"), q1(q, "id")))


def _browse(route):
    """A route of the drive browser (FILES): for the Pi's own screen only, answered by gatbox-browse."""
    def handler(h, m, q):
        if not h.is_local():
            raise Bad(403, "FILES is on the Pi's own screen: what is inside a drive is not shown anywhere else")
        status, ctype, body = browse.call(route, {k: v[0] for k, v in q.items()})
        h.send(status, body, ctype, cache="private, max-age=86400" if route == "/thumb" and status == 200 else
               "private, max-age=3600" if route == "/preview" and status == 200 else "no-store")
    return handler


def _browse_post(route):
    """The drive browser's writes: start, stop or remove an image's name index (derived data in the browser's own folder), and COPY TO
    THE STORE (a copy into the store's _exports folder). The Pi's own screen only, like every other FILES route."""
    def handler(h, m, q):
        if not h.is_local():
            raise Bad(403, "FILES is on the Pi's own screen: what is inside a drive is not shown anywhere else")
        status, ctype, body = browse.post(route, h.body())
        h.send(status, body, ctype, cache="no-store")
    return handler


def api_disk_checklist_get(h, m, q):
    h.json(200, disk.checklist(q1(q, "write")))


def api_disk_checklist_post(h, m, q):
    h.json(200, disk.tick(h.body()))


def api_disk_checklist_new(h, m, q):
    h.json(200, disk.new_checklist())


def api_disk_checklists(h, m, q):
    h.json(200, disk.checklists())


def api_dump_parts(h, m, q):
    h.json(200, dump.search(q1(q, "q"), q1(q, "family")))


def api_dumps(h, m, q):
    slug = q1(q, "machine") or meter.resolved()["machine"] or "unassigned"
    h.json(200, {"machine": slug, "dumps": dump.dumps(slug), "burns": dump.burns(slug)})


def _loopback(h):
    """The sync reads below hand out ROM images: gatbox-sync on 127.0.0.1 and nobody on the deck's Wi-Fi."""
    if not h.is_local():
        raise Bad(403, "this is read by gatbox-sync on the Pi itself")


def api_sync_dumps(h, m, q):
    _loopback(h)
    h.json(200, {"dumps": romsync.dumps()})


def api_sync_burns(h, m, q):
    _loopback(h)
    h.json(200, {"burns": romsync.burns()})


def api_sync_image(h, m, q):
    _loopback(h)
    h.send(200, romsync.image_part(q1(q, "name"), q1(q, "part", "0")), "application/octet-stream")


def api_orders_open(h, m, q):
    """GET /api/orders/open?machine=: what the machine's hub had open for it at the last sync (FOR ORDER on DUMP and BURN)."""
    slug = q1(q, "machine") or ""
    if not hubs.good_slug(slug):
        raise Bad(400, "machine: a roster slug")
    h.json(200, {"machine": slug, "open": orders.hub_open(slug)})


def api_devices(h, m, q):
    d = devices.snapshot()
    with _scans_lock:
        d["scanner"]["recent"] = list(reversed(_scans))
    h.json(200, d)


def api_roster(h, m, q):
    L = roster.listing()
    if L is None:
        raise Bad(503, "no roster installed (data/gatbox-barcade-roster.json)")
    h.json(200, {"machines": L, "platforms": roster.platforms(), "added": sum(1 for x in L if x["added"]),
                 "groups": roster.groups(L)})


def api_roster_add(h, m, q):
    """POST /api/roster: add a machine (dry_run: just the ID it would get). See roster.add."""
    entry, kind, saved = roster.add(h.body())
    if saved:
        h.log_line(f"roster: added {entry['slug']} ({entry['name']})")
        LIVE.emit("roster", {"action": "added", "slug": entry["slug"], "name": entry["name"]})
    h.json(201 if saved else 200, {"entry": entry, "kind": kind, "saved": saved})


def api_roster_edit(h, m, q):
    entry, kind = roster.edit(m["slug"], h.body())
    h.log_line(f"roster: edited {entry['slug']}")
    LIVE.emit("roster", {"action": "edited", "slug": entry["slug"], "name": entry["name"]})
    if meter.resolved()["machine"] == entry["slug"]:
        LIVE.emit("state", meter.state(full=False))          # its name shows in every client's header
    h.json(200, {"entry": entry, "kind": kind})


def api_mame(h, m, q):
    h.json(200, mame.checklist(m["slug"]))


# --- manuals and the spec sheet (2026-09-29) ------------------------------------------------------------------
def api_library(h, m, q):
    h.json(200, games.status())


def api_library_key(h, m, q):
    h.json(200, games.propose_key(q1(q, "title", ""), q1(q, "kind", "video"), q1(q, "mfr", ""), q1(q, "year", "")))


def api_library_game(h, m, q):
    h.json(200, games.detail(unquote(m["key"])))


def api_library_add(h, m, q):
    g = games.add(h.body(), h.is_local())
    h.log_line(f"library: + {g['key']} ({g['title']})")
    h.json(201, g)


def api_library_edit(h, m, q):
    g = games.edit(unquote(m["key"]), h.body(), h.is_local())
    h.log_line(f"library: edited {g['key']}")
    h.json(200, g)


def api_library_titles(h, m, q):
    h.json(200, titles.search(q1(q, "q", "")))


def api_library_link(h, m, q):
    g = games.link(unquote(m["key"]), h.body(), h.is_local())
    h.log_line(f"library: {g['key']} linked to a machine")
    h.json(200, g)


def api_library_set_mame(h, m, q):
    g = games.set_mame(unquote(m["key"]), h.body(), h.is_local())
    h.log_line(f"library: {g['key']} given a MAME set")
    h.json(200, g)


def api_library_unlink(h, m, q):
    h.json(200, games.unlink(unquote(m["key"]), unquote(m["slug"]), h.is_local()))


def api_manual_status(h, m, q):
    h.json(200, manual_request.status())


def _manual_queued(h, req, what):
    h.log_line(f"manuals: {what}")
    LIVE.emit("manual", manual_request.status())
    h.json(202, req)


def api_manual_search(h, m, q):
    req = manual_request.search(unquote(m["key"]), h.body(), h.is_local())
    _manual_queued(h, req, f"search {req['query']!r} for {req['key']}")


def api_manual_files(h, m, q):
    req = manual_request.files(unquote(m["key"]), h.body(), h.is_local())
    _manual_queued(h, req, f"files of {req['identifier']}")


def api_hubgames(h, m, q):
    h.json(200, hubgames.waiting())


def api_hubgames_decide(h, m, q):
    out = hubgames.decide(unquote(m["key"]), h.body(), h.is_local())
    h.log_line(f"library: hub key {out['key']} -> {out['as']}")
    h.json(200, out)


def api_limits_read(h, m, q):
    req = manual_request.read_limits(unquote(m["key"]), h.body(), h.is_local())
    _manual_queued(h, req, f"read limits off {req['folder']}/{req['doc_id']}.pdf")


def api_manual_fetch(h, m, q):
    req = manual_request.fetch(unquote(m["key"]), h.body(), h.is_local())
    _manual_queued(h, req, f"fetch {req['identifier']}/{req['file']} -> {req['folder']}/{req['id']}.pdf")


def api_library_check(h, m, q):
    h.json(200, rom_check.check(q1(q, "image", "")))


def api_library_mark(h, m, q):
    r = rom_check.mark(m["sha"], h.body(), h.is_local())
    h.log_line(f"library: image {m['sha'][:8]} marked {r['verdict']}")
    h.json(200, r)


def api_library_images(h, m, q):
    h.json(200, rom_check.images(unquote(m["key"])))


def api_manuals_all(h, m, q):
    h.json(200, {"machines": manuals.overview()})


def api_manuals(h, m, q):
    h.json(200, manuals.docs(m["slug"]))


def api_manuals_search(h, m, q):
    h.json(200, manuals.search(m["slug"], q1(q, "file") or "", q1(q, "q")))


def api_manuals_upload(h, m, q):
    """POST /api/manuals/<slug>?title=&kind=: the body is the PDF itself (Content-Type application/pdf: like the JSON
    rule, a plain form on some other site can't send that)."""
    ctype = (h.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if ctype != "application/pdf":
        raise Bad(415, "Content-Type must be application/pdf")
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        raise Bad(400, "bad Content-Length")
    doc = manuals.upload(m["slug"], h.rfile, n, q1(q, "title"), q1(q, "kind"))
    h.log_line(f"manuals: {m['slug']} += {doc['file']} ({doc['pages']} pages, upload)")
    LIVE.emit("manuals", {"slug": m["slug"], "file": doc["file"], "title": doc["title"]})
    h.json(201, doc)


def get_manual_pdf(h, m, q):
    """The PDF itself, streamed (a phone opens it in its own viewer)."""
    p = manuals.path(m["slug"], unquote(m["file"]))
    size = os.path.getsize(p)
    h.send_response(200)
    h.send_header("Content-Type", "application/pdf")
    h.send_header("Content-Length", str(size))
    h.send_header("Content-Disposition", "inline; filename*=UTF-8''" + quote(os.path.basename(p)))
    h.send_header("Cache-Control", "no-cache")
    h.end_headers()
    with open(p, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.wfile.write(chunk)


def get_manual_page(h, m, q):
    png = manuals.page_png(m["slug"], unquote(m["file"]), m["page"], q1(q, "w", "1200"))
    h.send(200, png, "image/png", cache="private, max-age=86400")


def _spec_changed(h, slug, out, new_file):
    LIVE.emit("specs", {"slug": slug})
    if meter.resolved()["machine"] == slug:
        LIVE.emit("state", meter.state(full=False))          # the window on every screen
    h.json(200, {"slug": slug, "result": out, "new_file": new_file, "sheet": manuals.sheet(slug)})


def api_specs(h, m, q):
    h.json(200, manuals.sheet(m["slug"]))


def api_specs_found(h, m, q):
    """READ LIMITS → CONFIRM: the Pi's own screen only, like the rest of the spec sheet's confirming."""
    if not h.is_local():
        raise meter.Bad(403, "a limit read off a manual is confirmed on the Pi's own screen")
    b = h.body()
    out, new_file = meter.spec_change(lambda: manuals.confirm_found(m["slug"], b))
    h.log_line(f"specs: {m['slug']} limit read off a manual confirmed: {out['source']}")
    _spec_changed(h, m["slug"], out, new_file)


def api_specs_found_dismiss(h, m, q):
    if not h.is_local():
        raise meter.Bad(403, "the Pi's own screen only")
    manuals.dismiss_found(m["slug"], h.body())
    h.json(200, {"ok": True})


def api_specs_confirm(h, m, q):
    b = h.body()
    out, new_file = meter.spec_change(lambda: manuals.confirm(m["slug"], b))
    h.log_line(f"specs: {m['slug']} {b.get('rail')} confirmed from {out['source']}")
    _spec_changed(h, m["slug"], out, new_file)


def api_specs_unconfirm(h, m, q):
    b = h.body()
    out, new_file = meter.spec_change(lambda: manuals.unconfirm(m["slug"], b))
    h.log_line(f"specs: {m['slug']} {b.get('rail')} unconfirmed")
    _spec_changed(h, m["slug"], out, new_file)


def api_actuals_put(h, m, q):
    b = h.body()
    out, new_file = meter.spec_change(lambda: manuals.set_actual(m["slug"], b))
    h.log_line(f"actuals: {m['slug']} {out.get('rail') or out.get('fact')} = {out['value']}")
    _spec_changed(h, m["slug"], out, new_file)


def api_actuals_delete(h, m, q):
    b = h.body()
    out, new_file = meter.spec_change(lambda: manuals.clear_actual(m["slug"], b))
    _spec_changed(h, m["slug"], out, new_file)


def api_roster_entry(h, m, q):
    e = roster.entry(m["slug"])
    if e is None:
        raise Bad(404 if roster.slugs() is not None else 503, f"not in the roster: {m['slug']!r}")
    h.json(200, e)


def api_sessions(h, m, q):
    try:
        limit = max(1, min(int(q1(q, "limit", "100")), 1000))
    except ValueError:
        raise Bad(400, "limit: a whole number")
    h.json(200, {"sessions": sessions.api_list(limit)})


def api_report(h, m, q):
    name = m["name"]
    if not config.log_path(name):
        raise Bad(404, f"no such session: {name!r}")
    lo, hi = phone.window(q)
    t0, t1 = phone.span(q)
    J, png = report.run(name, lo, hi, t0, t1)
    qs = phone.win_qs(lo, hi)
    full = (qs or "?") + phone.span_qs(t0, t1)
    out = dict(J, text=report.text(J, name, t0, t1), png=f"/png/{name}{full}" if png else None,
               pdf=f"/pdf/{name}{full}", csv=f"/csv/{name}", range={"from": t0, "to": t1})
    h.json(200, out)


def api_samples(h, m, q):
    name = m["name"]
    if not config.log_path(name):
        raise Bad(404, f"no such session: {name!r}")
    try:
        mx = max(100, min(int(q1(q, "max", "2000")), 20000))
    except ValueError:
        raise Bad(400, "max: a whole number")
    h.json(200, sessions.samples(name, *phone.span(q), max_points=mx))


def api_live(h, m, q):
    """GET /api/rail/live: Server-Sent Events.
        hello      the meter snapshot (GET /api/meter), first thing on every connect
        backlog    ?backlog=N: the current file's last N samples, compact rows (the chart's history)
        sample     one per reading, as it lands in the file
        session    a new file (dial turn, NEW, profile/machine change) or {"file": null} when logging stops
        alarm      an over-voltage event opened (spike), escalated (alarm) or closed
        mark / capture / state   something done through the API (by any client)
        roster     a machine added or edited on the dashboard
        dump / disk   the T48 job's and the disk job's progress and results (GET /api/dump, GET /api/disk)
        manuals    a document uploaded; specs: a limit confirmed or an actual value changed (the machine's slug)
        heartbeat  every 15 s, even while samples flow: {"t", "logging", "age_s"}
    Event ids are sequence numbers: a client reconnecting with Last-Event-ID gets what it missed, if still kept."""
    with LIVE.cv:
        if LIVE.clients >= SSE_MAX:
            raise Bad(503, "too many live clients")
        LIVE.clients += 1
    try:
        try:
            n = max(0, min(int(q1(q, "backlog", "0")), BACKLOG_MAX))
        except ValueError:
            n = 0
        try:
            resume = int(h.headers.get("Last-Event-ID") or q1(q, "since", "0"))
        except ValueError:
            resume = 0
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream; charset=utf-8")
        h.send_header("Cache-Control", "no-store")
        h.send_header("X-Accel-Buffering", "no")
        h.end_headers()
        h.quiet = True

        def out(seq, typ, data):                        # data: one line of JSON
            h.wfile.write(((f"id: {seq}\n" if seq else "") + f"event: {typ}\ndata: {data}\n\n").encode())

        h.wfile.write(b"retry: 3000\n\n")
        missed = LIVE.since(resume) if resume else None
        cursor = LIVE.seq
        out(cursor, "hello", json.dumps(clean(meter.snapshot()), ensure_ascii=False))
        if missed:
            for seq, typ, data in missed:
                out(seq, typ, data)
            cursor = max(cursor, missed[-1][0])
        if n:
            out(0, "backlog", json.dumps(clean(LIVE.backlog(n)), ensure_ascii=False))
        h.wfile.flush()
        next_hb = time.monotonic() + config.HEARTBEAT_S
        while True:
            LIVE.wait(cursor, max(0.1, next_hb - time.monotonic()))
            evs = LIVE.since(cursor)
            if evs is None:                              # fell behind the log: start this client over
                out(0, "resync", "{}")
                h.wfile.flush()
                return
            for seq, typ, data in evs:
                out(seq, typ, data)
                cursor = seq
            if time.monotonic() >= next_hb:
                hb = {"t": round(time.time(), 3), "logging": LIVE.logging(), "age_s": LIVE.age(), "file": LIVE.name}
                out(0, "heartbeat", json.dumps(clean(hb)))
                next_hb = time.monotonic() + config.HEARTBEAT_S
            h.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
        pass                                             # the client went away
    finally:
        with LIVE.cv:
            LIVE.clients -= 1


# The changes a phone on the network may make (the owner, 2026-11-17: every other change is the Pi's own screen's). These are the
# METER tab's at the cabinet (start and stop, a mark, a new file, the profile, the alarm, which machine, a capture), ADD PDF
# (the dashboard tells her to add a manual from her phone), a tick on the swap checklist (her 2026-11-03 answer: the
# phone ticks the bench steps) and LOGIC's (her 2026-12-07 answer: a capture from the phone at the board; a capture reads,
# and an edit or a decode writes no hardware; CLIP CHECK is a capture that isn't kept, and the 1-8 / 0-7 channel labels are
# a display setting she changes from either, 2026-12-09). Each is still refused when another site's page sends it.
PHONE_WRITES = {post_control, api_mark, api_session_new, api_session_stop, api_profile_put, api_alarm_put, api_machine_put,
                api_captures_post, api_manuals_upload, api_disk_checklist_post,
                api_logic_scan, api_logic_capture_post, api_logic_meta, api_logic_decode, api_logic_clipcheck,
                api_logic_settings, api_logic_hunt, api_logic_stop, api_privacy_post}

ROUTES = [(method, re.compile(pattern), fn) for method, pattern, fn in [
    # phone view
    ("GET", r"/?", get_index),
    ("GET", r"/s/(?P<name>[^/]+)", get_detail),
    ("GET", r"/png/(?P<name>[^/]+)", get_png),
    ("GET", r"/pdf/(?P<name>[^/]+)", get_pdf),
    ("GET", r"/csv/(?P<name>[^/]+)", get_csv),
    ("GET", r"/font/(?P<file>[^/]+)", get_font),
    ("GET", r"/labels\.pdf", get_labels),
    ("GET", r"/roster\.json", get_roster_json),
    ("POST", r"/control", post_control),
    ("GET", r"/kiosk/state", get_kiosk_state),
    ("POST", r"/kiosk/(?P<what>exit|shutdown)", post_kiosk),
    # dashboard (M5)
    ("GET", r"/dash", get_dash_redirect),
    ("GET", r"/dash/(?P<file>[^/]*)", get_dash),
    # JSON API (M4d)
    ("GET", r"/api/system", api_system),
    ("GET", r"/api/meter", api_meter),
    ("GET", r"/api/meter/profile", api_profile_get),
    ("PUT", r"/api/meter/profile", api_profile_put),
    ("PUT", r"/api/meter/alarm", api_alarm_put),
    ("GET", r"/api/rail/live", api_live),
    ("GET", r"/api/rail/sessions", api_sessions),
    ("GET", r"/api/rail/report/(?P<name>[^/]+)", api_report),
    ("GET", r"/api/rail/samples/(?P<name>[^/]+)", api_samples),
    ("GET", r"/api/machine", api_machine_get),
    ("PUT", r"/api/machine", api_machine_put),
    ("DELETE", r"/api/machine", api_machine_delete),
    ("PUT", r"/api/phase", api_phase_put),
    ("GET", r"/api/touchtest", api_touchtest_get),
    ("POST", r"/api/touchtest", api_touchtest_post),
    ("POST", r"/api/mark", api_mark),
    ("POST", r"/api/session/new", api_session_new),
    ("POST", r"/api/session/stop", api_session_stop),
    ("POST", r"/api/scan", api_scan),
    ("GET", r"/api/captures", api_captures_get),
    ("POST", r"/api/captures", api_captures_post),
    ("GET", r"/api/devices", api_devices),
    ("GET", r"/api/orders", api_orders_get),
    ("GET", r"/api/orders/open", api_orders_open),
    ("POST", r"/api/orders", api_orders_post),
    ("POST", r"/api/orders/tag", api_orders_tag),
    ("DELETE", r"/api/orders/(?P<uid>[^/]+)", api_orders_delete),
    ("GET", r"/api/wifi", api_wifi_get),
    ("POST", r"/api/wifi", api_wifi_post),
    ("DELETE", r"/api/wifi/(?P<ssid>[^/]+)", api_wifi_delete),
    ("GET", r"/api/dump", api_dump_get),
    ("POST", r"/api/dump", api_dump_post),
    ("GET", r"/api/dump/parts", api_dump_parts),
    ("GET", r"/api/dumps", api_dumps),
    ("GET", r"/api/sync/dumps", api_sync_dumps),
    ("GET", r"/api/sync/burns", api_sync_burns),
    ("GET", r"/api/sync/image", api_sync_image),
    ("GET", r"/api/burn/images", api_burn_images),
    ("GET", r"/api/burn/profiles", api_burn_profiles),
    ("GET", r"/api/dump/run/(?P<id>[^/]+)", api_dump_run),
    ("POST", r"/api/dump/note", api_dump_note),
    ("GET", r"/api/logic/status", api_logic_status),
    ("POST", r"/api/logic/scan", api_logic_scan),
    ("GET", r"/api/logic/presets", api_logic_presets),
    ("GET", r"/api/logic/captures", api_logic_captures),
    ("POST", r"/api/logic/capture", api_logic_capture_post),
    ("POST", r"/api/logic/clipcheck", api_logic_clipcheck),
    ("POST", r"/api/logic/settings", api_logic_settings),
    ("GET", r"/api/privacy", api_privacy_get),
    ("POST", r"/api/privacy", api_privacy_post),
    ("GET", r"/api/logic/capture/(?P<id>[^/]+)", api_logic_capture),
    ("GET", r"/api/logic/view/(?P<id>[^/]+)", api_logic_view),
    ("POST", r"/api/logic/meta/(?P<id>[^/]+)", api_logic_meta),
    ("POST", r"/api/logic/decode/(?P<id>[^/]+)", api_logic_decode),
    ("GET", r"/api/logic/compare/(?P<id>[^/]+)", api_logic_compare),
    ("POST", r"/api/logic/hunt", api_logic_hunt),
    ("POST", r"/api/logic/stop", api_logic_stop),
    ("GET", r"/api/logic/glitches/(?P<id>[^/]+)", api_logic_glitches),
    ("GET", r"/api/logic/overlay/(?P<id>[^/]+)", api_logic_overlay),
    ("GET", r"/logic/(?P<id>[^/]+)\.sr", get_logic_sr),
    ("GET", r"/logic/(?P<id>[^/]+)\.vcd", get_logic_vcd),
    ("GET", r"/logic/(?P<id>[^/]+)\.csv", get_logic_csv),
    ("GET", r"/api/disk", api_disk_get),
    ("GET", r"/api/disk/images", api_disk_images),
    ("GET", r"/api/disk/record", api_disk_record),
    ("GET", r"/api/writes", api_writes),
    ("GET", r"/api/record", api_record),
    ("GET", r"/api/browse/volumes", _browse("/volumes")),
    ("GET", r"/api/browse/ls", _browse("/ls")),
    ("GET", r"/api/browse/stats", _browse("/stats")),
    ("GET", r"/api/browse/info", _browse("/info")),
    ("GET", r"/api/browse/text", _browse("/text")),
    ("GET", r"/api/browse/preview", _browse("/preview")),
    ("GET", r"/api/browse/thumb", _browse("/thumb")),
    ("GET", r"/api/browse/search", _browse("/search")),
    ("GET", r"/api/browse/duplicates", _browse("/duplicates")),
    ("GET", r"/api/browse/locate", _browse("/locate")),
    ("GET", r"/api/browse/index", _browse("/index")),
    ("POST", r"/api/browse/index", _browse_post("/index")),
    ("GET", r"/api/browse/export", _browse("/export")),
    ("POST", r"/api/browse/export", _browse_post("/export")),
    ("GET", r"/api/browse/hash", _browse("/hash")),
    ("POST", r"/api/browse/hash", _browse_post("/hash")),
    ("POST", r"/api/disk/read", api_disk_read),
    ("POST", r"/api/disk/retry", api_disk_retry),
    ("POST", r"/api/disk/check", api_disk_check),
    ("POST", r"/api/disk/mame", api_disk_mame),
    ("POST", r"/api/disk/file", api_disk_file),
    ("GET", r"/api/disk/incoming", api_disk_incoming),
    ("POST", r"/api/disk/import", api_disk_import),
    ("GET", r"/api/disk/chd", api_disk_chd),
    ("GET", r"/api/disk/sweep", api_disk_sweep_get),
    ("GET", r"/api/disk/references", api_disk_references),
    ("POST", r"/api/disk/reference", api_disk_reference),
    ("POST", r"/api/disk/refcheck", api_disk_refcheck),
    ("POST", r"/api/disk/sweep", api_disk_sweep_post),
    ("POST", r"/api/disk/write", api_disk_write),
    ("POST", r"/api/disk/format-check", api_disk_format_check),
    ("POST", r"/api/disk/format", api_disk_format),
    ("GET", r"/api/disk/formats", api_disk_formats),
    ("GET", r"/api/disk/checklist", api_disk_checklist_get),
    ("POST", r"/api/disk/checklist", api_disk_checklist_post),
    ("POST", r"/api/disk/checklist/new", api_disk_checklist_new),
    ("GET", r"/api/disk/checklists", api_disk_checklists),
    ("POST", r"/api/burn/blank", api_burn_blank),
    ("POST", r"/api/burn", api_burn),
    ("GET", r"/api/roster", api_roster),
    ("POST", r"/api/roster", api_roster_add),
    ("GET", r"/api/roster/(?P<slug>[^/]+)", api_roster_entry),
    ("PUT", r"/api/roster/(?P<slug>[^/]+)", api_roster_edit),
    ("GET", r"/api/mame/(?P<slug>[^/]+)", api_mame),
    ("GET", r"/api/library", api_library),
    ("GET", r"/api/library/key", api_library_key),
    ("POST", r"/api/library/games", api_library_add),
    ("GET", r"/api/library/games/(?P<key>[^/]+)", api_library_game),
    ("PUT", r"/api/library/games/(?P<key>[^/]+)", api_library_edit),
    ("PUT", r"/api/library/games/(?P<key>[^/]+)/mame", api_library_set_mame),
    ("GET", r"/api/library/games/(?P<key>[^/]+)/images", api_library_images),
    ("GET", r"/api/library/titles", api_library_titles),
    ("POST", r"/api/library/games/(?P<key>[^/]+)/machines", api_library_link),
    ("DELETE", r"/api/library/games/(?P<key>[^/]+)/machines/(?P<slug>[^/]+)", api_library_unlink),
    ("GET", r"/api/library/manual", api_manual_status),
    ("POST", r"/api/library/games/(?P<key>[^/]+)/manual/search", api_manual_search),
    ("POST", r"/api/library/games/(?P<key>[^/]+)/manual/files", api_manual_files),
    ("POST", r"/api/library/games/(?P<key>[^/]+)/manual/fetch", api_manual_fetch),
    ("POST", r"/api/library/games/(?P<key>[^/]+)/limits/read", api_limits_read),
    ("GET", r"/api/library/hubgames", api_hubgames),
    ("POST", r"/api/library/hubgames/(?P<key>[^/]+)", api_hubgames_decide),
    ("GET", r"/api/library/mame", api_library_mame),
    ("GET", r"/api/library/conflicts", api_library_conflicts),
    ("POST", r"/api/library/conflicts/resolve", api_library_conflict_choose),
    ("GET", r"/api/library/sync/changes", sync_changes),
    ("PUT", r"/api/library/sync/records", sync_records),
    ("GET", r"/api/library/sync/digest", sync_digest),
    ("GET", r"/api/library/sync/files", sync_files),
    ("GET", r"/api/library/sync/files/(?P<sha>[0-9a-f]{64})", sync_file_read),
    ("POST", r"/api/library/sync/files", sync_stage_begin),
    ("PUT", r"/api/library/sync/files/(?P<sha>[0-9a-f]{64})/parts/(?P<n>\d{1,6})", sync_stage_part),
    ("POST", r"/api/library/sync/files/(?P<sha>[0-9a-f]{64})/finish", sync_stage_finish),
    ("GET", r"/api/library/sync/resolutions", sync_resolutions),
    ("POST", r"/api/library/sync/resolutions/done", sync_resolutions_done),
    ("GET", r"/api/library/check", api_library_check),
    ("POST", r"/api/library/images/(?P<sha>[^/]+)/mark", api_library_mark),
    ("GET", r"/api/manuals", api_manuals_all),
    ("GET", r"/api/manuals/(?P<slug>[^/]+)", api_manuals),
    ("POST", r"/api/manuals/(?P<slug>[^/]+)", api_manuals_upload),
    ("GET", r"/api/manuals/(?P<slug>[^/]+)/search", api_manuals_search),
    ("GET", r"/manual/(?P<slug>[^/]+)/(?P<file>[^/]+)", get_manual_pdf),
    ("GET", r"/manual/(?P<slug>[^/]+)/(?P<file>[^/]+)/(?P<page>\d{1,5})\.png", get_manual_page),
    ("GET", r"/api/specs/(?P<slug>[^/]+)", api_specs),
    ("POST", r"/api/specs/(?P<slug>[^/]+)/confirm", api_specs_confirm),
    ("POST", r"/api/specs/(?P<slug>[^/]+)/found", api_specs_found),
    ("DELETE", r"/api/specs/(?P<slug>[^/]+)/found", api_specs_found_dismiss),
    ("DELETE", r"/api/specs/(?P<slug>[^/]+)/confirm", api_specs_unconfirm),
    ("PUT", r"/api/actuals/(?P<slug>[^/]+)", api_actuals_put),
    ("DELETE", r"/api/actuals/(?P<slug>[^/]+)", api_actuals_delete),
]]


class H(BaseHTTPRequestHandler):
    server_version = "gatbox-web"
    timeout = 30                  # per socket operation: a phone that went to sleep mid-stream is dropped

    def send(self, code, body, ctype="text/html; charset=utf-8", extra=(), cache="no-store"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")     # a file is only ever what its Content-Type says
        self.send_header("X-Frame-Options", "DENY")               # no page of this server inside another site's frame
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", cache)
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def json(self, code, obj, extra=()):
        self.send(code, json.dumps(clean(obj), ensure_ascii=False, allow_nan=False), "application/json; charset=utf-8",
                  extra)

    def not_found(self):
        if self.url.path.startswith("/api/"):
            return self.json(404, {"error": "not found"})
        self.send(404, phone.page("Not found", "<h1>Not found</h1><a href='/'>Back</a>"))

    def is_local(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def cross_site(self):
        """A browser's request sent from another site's page (a form or script on some web page the phone has open). The browser
        says so in Sec-Fetch-Site, or in an Origin that names another host; a client with neither (curl, the deck's own
        services) is not a browser being tricked, and the loopback and allowlist rules still apply to it."""
        site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if site in ("cross-site", "same-site"):
            return True
        origin = self.headers.get("Origin")
        if origin and origin != "null":
            return urlsplit(origin).netloc.lower() != (self.headers.get("Host") or "").lower()
        return origin == "null"

    def body(self):
        """The request's JSON body ({} if empty). JSON content type required (see the module docstring)."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise Bad(415, "Content-Type must be application/json")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise Bad(400, "bad Content-Length")
        if n > BODY_MAX:
            raise Bad(413, f"body over {BODY_MAX} bytes")
        raw = self.rfile.read(n) if n > 0 else b""
        if not raw.strip():
            return {}
        try:
            return json.loads(raw)
        except ValueError:
            raise Bad(400, "body is not valid JSON")

    def log_line(self, msg):
        sys.stderr.write(f"{self.address_string()} {msg}\n")

    def log_message(self, fmt, *a):
        # a dashboard polls the API every second or two: log only what changes something, and failures.
        # No request line at all (Chromium opens spare connections and lets them time out): nothing to log.
        command, url = getattr(self, "command", None), getattr(self, "url", None)
        if command is None:
            return
        if command == "GET" and not getattr(self, "failed", False) and url and \
                url.path.startswith(("/api/", "/font/", "/kiosk/state", "/dash/", "/manual/")):
            return
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % a))

    def send_response(self, code, message=None):
        self.failed = code >= 400
        super().send_response(code, message)

    def refuse(self, why):
        if self.url.path.startswith("/api/"):
            return self.json(403, {"error": why})
        return self.send(403, phone.page("Not here", f"<h1>Not here</h1><p>{html.escape(why)}</p><a href='/'>Back</a>"))

    def route(self, method):
        self.url = urlsplit(self.path)
        q = parse_qs(self.url.query)
        allowed = []
        for m, rx, fn in ROUTES:
            mt = rx.fullmatch(self.url.path)
            if not mt:
                continue
            if m != method:
                allowed.append(m)
                continue
            # Every change is made on the Pi's own screen (the owner, 2026-11-17), except the few a tech makes from a phone at
            # the cabinet (PHONE_WRITES). From the network, a change sent by another site's page is refused whatever it is.
            if method != "GET" and not self.is_local():
                if fn not in PHONE_WRITES:
                    return self.refuse("changes are made on the Pi's own screen")
                if self.cross_site():
                    return self.refuse("refused: sent from another site's page")
            try:
                return fn(self, mt.groupdict(), q)
            except Bad as e:
                return self.json(e.code, {"error": e.msg})
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception as e:      # keep serving; show the error instead of a dropped connection
                self.log_line(f"error on {method} {self.url.path}: {e!r}")
                if self.url.path.startswith("/api/"):
                    return self.json(500, {"error": repr(e)})
                return self.send(500, phone.page("Error", f"<h1>Error</h1><pre>{html.escape(repr(e))}</pre>"))
        if self.url.path.startswith("/api/"):
            if allowed:
                return self.json(405, {"error": f"{method} not allowed here"}, [("Allow", ", ".join(allowed))])
            return self.not_found()
        if method != "GET":             # as before the API: any other POST to the phone view is a bad request
            return self.send(400, phone.page("Bad request", "<h1>Bad request</h1><a href='/'>Back</a>"))
        self.not_found()

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")


def _warm():
    """Fill the session-list cache in the background, so the first SESSIONS view doesn't wait on every report."""
    try:
        sessions.api_list(100)
    except Exception as e:
        print(f"warm-up: {e!r}", flush=True)


def main():
    try:                                                 # the text-report cache from before the API
        for f in os.listdir(config.CACHE):
            if f.endswith(".txt"):
                os.remove(os.path.join(config.CACHE, f))
    except OSError:
        pass
    LIVE.start()
    dump.watch()
    disk.watch()
    logic.watch()
    libsource.watch()                                      # the logger's flat export follows the game library
    hubgames.watch()                                       # a hub machine's new game becomes a library game (and reaches the archive)
    manual_request.watch()                                 # a manual fetched on request becomes a library document
    mame_request.watch()                                   # a game with a MAME set and no chip list gets one from the job
    threading.Thread(target=_warm, name="warm", daemon=True).start()
    ThreadingHTTPServer.allow_reuse_address = True
    ThreadingHTTPServer.daemon_threads = True
    srv = ThreadingHTTPServer(("", config.PORT), H)
    print(f"gatbox-web on :{config.PORT}, logs {config.LOGDIR}", flush=True)
    srv.serve_forever()

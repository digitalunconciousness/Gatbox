# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""PRIVACY (the owner, 2026-12-11): a switch that hides the dashboard's private values while it is being filmed.

On, every open page (the 7" and a phone alike) covers the addresses, Wi-Fi network names, MAC addresses, the hub and
archive addresses, drive serials, the names and pictures inside a disk image, and the people's names on records. The
roster, the machines, the hub names and every reading stay as they are. It only changes what a page shows: nothing
stored or sent changes. A phone or the Pi may turn it on or off (her answer: "It doesn't matter").

Kept by gatbox-web, not the browser (rule 10), so a page opened later starts covered: get_dash serves index.html with
html.priv already set while it is on.
"""
import json
import os
import time

from . import config
from .meter import Bad


def _path():
    return os.path.join(config.CTRL, "privacy.json")


def state():
    """{on, at}: at is when it last changed (epoch), or None if it never has."""
    try:
        with open(_path(), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    if not isinstance(s, dict):
        s = {}
    return {"on": s.get("on") is True, "at": s.get("at") if isinstance(s.get("at"), (int, float)) else None}


def on():
    return state()["on"]


def set_request(body):
    """POST /api/privacy {on: true|false}."""
    if not isinstance(body, dict) or not isinstance(body.get("on"), bool):
        raise Bad(400, "on: true or false")
    s = {"on": body["on"], "at": int(time.time())}
    path = _path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f)
    os.replace(tmp, path)
    return s

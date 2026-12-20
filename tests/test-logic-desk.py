#!/usr/bin/env python3
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
"""tools/gatbox-logic-desk, the LOGIC tab on a laptop, against drift from the Pi's:

    - every /api/logic route gatbox-web's routes table has, the desk has too (same path, same method);
    - the page gives logic.js every host.<name> logic.js uses, and serves web/dash/logic.js and dash.css byte for byte
      (from the checkout: there is no second copy to drift);
    - end to end in headless Chromium, with the analyzer faked (tests/fake-sigrok-cli) and a real sigrok-cli reading:
      READY, a capture filed under a picked machine as source "laptop" with the laptop's clock, CHECKS 60 / 60 PASS,
      the dead-ADC example 60 / 60 FAIL, and the 12-06 bus scan decoded (112 NACKs).

Temp dirs and a spare port only. The page part skips without sigrok-cli, as test-logic-web.py does.
--drift-only runs the first list alone, with no browser: test-logic.sh runs that, test-dash.sh the whole thing.
    python3 tests/test-logic-desk.py [--drift-only] [SCREENSHOT_DIR]
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))
from cdp import Chrome  # noqa: E402

FIX = os.path.join(REPO, "tests/fixtures/logic")
REAL = shutil.which("sigrok-cli")
PORT = 8093
B = f"http://127.0.0.1:{PORT}"
T = tempfile.mkdtemp(prefix="gatbox-logic-desk-")
ARGS = [a for a in sys.argv[1:] if a != "--drift-only"]
DRIFT_ONLY = "--drift-only" in sys.argv[1:]
OUT = ARGS[0] if ARGS else None
passed = failed = 0


def check(name, ok):
    global passed, failed
    if ok:
        passed += 1
        print(f"  ok    {name}")
    else:
        failed += 1
        print(f"  FAIL  {name}")


def get(path):
    with urllib.request.urlopen(B + path, timeout=10) as r:
        return r.read()


def settles(c, js, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if c.eval(f"!!({js})"):
            return True
        time.sleep(0.25)
    return False


def static_checks():
    print("drift:")
    server = open(os.path.join(REPO, "backend/gatboxweb/server.py"), encoding="utf-8").read()
    pi = set(re.findall(r'\(\s*"(GET|POST)",\s*r?"(/api/logic/[^"]*|/logic/[^"]*)"', server))
    desk_src = open(os.path.join(REPO, "tools/gatbox-logic-desk"), encoding="utf-8").read()
    desk = set(re.findall(r'\(\s*"(GET|POST)",\s*r"(/api/logic/[^"]*|/logic/[^"]*)"', desk_src))
    norm = lambda rs: {(m, re.sub(r"\(\?P<\w+>[^)]*\)", "*", p)) for m, p in rs}       # noqa: E731
    check(f"gatbox-web's LOGIC routes ({len(pi)}) are all on the desk, same paths and methods",
          len(pi) >= 10 and norm(pi) <= norm(desk))
    if not norm(pi) <= norm(desk):
        print("     missing:", sorted(norm(pi) - norm(desk)))
    used = set(re.findall(r"\bhost\.(\w+)", open(os.path.join(REPO, "web/dash/logic.js"), encoding="utf-8").read()))
    page = desk_src[desk_src.index("GLogic.mount("):]
    page = page[:page.index("});")]
    given = set(re.findall(r"\b(\w+)\s*(?::|,|\n)", page))
    check(f"the desk's host gives logic.js all {len(used)} things it asks for ({', '.join(sorted(used))})", used <= given)
    if not used <= given:
        print("     missing:", sorted(used - given))
    dash = open(os.path.join(REPO, "web/dash/dash.js"), encoding="utf-8").read()
    dpage = dash[dash.index("window.GLogic.mount("):]
    dpage = dpage[:dpage.index("});")]
    check("... and so does the dashboard's", used <= set(re.findall(r"\b(\w+)\s*(?::|,|\n)", dpage)))


def main():
    static_checks()
    if DRIFT_ONLY:
        return
    if not REAL:
        print("skip  the page (no sigrok-cli on this host: apt install sigrok-cli)")
        return
    with socket.socket() as so:
        if so.connect_ex(("127.0.0.1", PORT)) == 0:
            raise SystemExit(f"port {PORT} is in use")
    caps, data, usb = f"{T}/caps", f"{T}/data", f"{T}/usb/9-9"
    for d in (f"{caps}/widget-wars", f"{caps}/_unassigned", data, usb):
        os.makedirs(d)
    shutil.copy(os.path.join(REPO, "data/gatbox-logic-presets.json"), data)
    shutil.copy(os.path.join(REPO, "data/profiles.json"), data)
    json.dump({"meta": {}, "video_games": [{"slug": "widget-wars", "name": "Widget Wars", "platform": "x"},
                                           {"slug": "gizmo-galaxy", "name": "Gizmo Galaxy", "platform": "x"}],
               "pinball": []}, open(f"{data}/gatbox-barcade-roster.json", "w"))
    for f in sorted(os.listdir(FIX)):
        shutil.copy(os.path.join(FIX, f), f"{caps}/" + ("widget-wars" if "EXAMPLE-t2" in f else "_unassigned"))
    for k, v in (("idVendor", "0925"), ("idProduct", "3881"), ("manufacturer", "sigrok"), ("product", "fx2lafw")):
        open(f"{usb}/{k}", "w").write(v + "\n")
    env = dict(os.environ, GATBOX_SIGROK=os.path.join(REPO, "tests/fake-sigrok-cli"), FAKE_SIGROK_REAL=REAL,
               FAKE_SIGROK_SR=os.path.join(FIX, "20261206_000000_EXAMPLE-t2-healthy.sr"), GATBOX_SYS_USB=f"{T}/usb")
    desk = subprocess.Popen([sys.executable, os.path.join(REPO, "tools/gatbox-logic-desk"), "--dir", caps, "--data", data,
                             "--port", str(PORT)], env=env, stdout=open(f"{T}/desk.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(80):
            try:
                get("/api/logic/status")
                break
            except OSError:
                time.sleep(0.1)
        print("the files:")
        check("logic.js and dash.css are the checkout's own, byte for byte",
              get("/dash/logic.js") == open(os.path.join(REPO, "web/dash/logic.js"), "rb").read()
              and get("/dash/dash.css") == open(os.path.join(REPO, "web/dash/dash.css"), "rb").read())
        print("the page (headless Chromium):")
        with Chrome(f"{T}/browser") as c:
            q = c.eval
            pane = "document.querySelector('#v-logic .lg-pane').textContent"
            btn = lambda where, t: (f"[...document.querySelectorAll('#v-logic {where} button')]"           # noqa: E731
                                    f".find(b => b.textContent === {json.dumps(t)})")
            row = lambda t: f"[...document.querySelectorAll('#v-logic .lg-caps .row')].find(r => r.textContent.includes({json.dumps(t)}))"  # noqa: E731
            c.open(B + "/", 1280, 800)
            check("READY, with the analyzer's limits on screen",
                  settles(c, "(document.querySelector('#v-logic .lg-pill') || {}).textContent === 'READY'", 15)
                  and all(w in q("document.querySelector('#v-logic').textContent") for w in ("GND first", "5.25 V", "reads HIGH")))
            q("document.querySelector('#v-logic .lg-for button').click()")
            c.wait("document.querySelectorAll('#pane .desk-list .row').length === 3", 10)
            q("[...document.querySelectorAll('#pane .desk-list .row')].find(r => r.textContent.includes('Widget Wars')).click()")
            c.wait("document.querySelector('#v-logic .lg-for button').textContent === 'FOR: Widget Wars'", 10)
            q(btn(".lg-side", "LABEL (optional)") + ".click()")
            c.wait("document.querySelector('#pane .desk-in')", 5)
            q("(() => { const i = document.querySelector('#pane .desk-in'); i.value = 'U12 ADC'; "
              "i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'})); })()")
            c.wait(btn(".lg-side", "LABEL: U12 ADC") + " !== undefined", 5)
            q(btn(".lg-side", "CAPTURE") + ".click()")
            ok = settles(c, "document.querySelector('#v-logic .lg-side').textContent.includes('CAPTURED')", 30) \
                and settles(c, f"{pane}.includes('60 / 60 PASS')", 20)
            files = [f for f in os.listdir(f"{caps}/widget-wars") if f.endswith(".json") and "EXAMPLE" not in f]
            meta = json.load(open(f"{caps}/widget-wars/{files[0]}")) if len(files) == 1 else {}
            check("CAPTURE: the result card, CHECKS 60 / 60 PASS, filed under Widget Wars as the laptop's (clock: host)",
                  ok and meta.get("source") == "laptop" and meta.get("clock") == "host" and meta.get("label") == "U12 ADC"
                  and meta.get("machine") == "widget-wars" and meta.get("checks"))
            if OUT:
                c.shot(os.path.join(OUT, "desk-captured.png"))
            q(btn(".lg-side", "ALL") + ".click()")
            c.wait(f"!!{row('t2 dead ADC')}", 10)
            q(f"{row('t2 dead ADC')}.click()")
            check("the dead-ADC example: 60 / 60 FAIL", settles(c, f"{pane}.includes('60 / 60 FAIL')", 20))
            q(f"{row('20261206_222425')}.click()")
            c.wait("document.querySelector('#v-logic .lg-caps .row.on').textContent.includes('20261206_222425')", 20)
            q(btn(".lg-tabs", "DECODE") + ".click()")
            q(btn(".lg-pane", "DECODE") + ".click()")
            check("the 12-06 bus scan decoded: 112 NACKs",
                  settles(c, "[...document.querySelectorAll('#v-logic .lg-line')].filter(l => l.textContent.endsWith('NACK')).length === 112", 30))
            if OUT:
                c.shot(os.path.join(OUT, "desk-decode.png"))
            check("no horizontal scroll at 1280 wide", q("document.documentElement.scrollWidth <= 1281"))
    finally:
        desk.terminate()
        desk.wait(10)
    log = open(f"{T}/desk.log").read()
    check("the desk's log: no tracebacks", "Traceback" not in log)
    if "Traceback" in log:
        print(log[-2000:])


try:
    main()
finally:
    shutil.rmtree(T, ignore_errors=True)
print(f"logic desk: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)

/* Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE. */
/* GATBOX LOGIC tab: the logic analyzer (fx2lafw, USB 0925:3881), read through gatbox-web's /api/logic/*.
 * Ported from the laptop tool's page (handoff/gatbox-logic/logic.html), keeping its parts: the CAPTURE card, the
 * CLIP MAP, the captures, the waveform (drag pans, the wheel and + / − zoom, a tap drops cursor A then B), and the
 * CHECKS / READINGS / MEASURE / DECODE / INFO panes with FAIL ◀ ▶, readings and decode lines that jump to the waveform.
 * LOGIC v2 added CLIP CHECK (a short look at the lines, not kept) and its row lights, READINGS, SWEEP, and the channel
 * labels: 1 to 8 as on the analyzer's sticker, or 0 to 7 as sigrok counts (a gatbox-web setting).
 *
 * gatbox-web never opens the analyzer. A capture, a scan and an edit are requests to gatbox-logic.service; this page
 * follows each one by its job id through the "logic" events (and a 1 s status poll while one is out, so it also works
 * without the event stream). The dashboard (dash.js) mounts the tab with a host object: api, toast, its pickers and
 * keyboard, the current machine. State lives in this page's memory only (hard rule 10). */
(function () {
  "use strict";
  const COLORS = ["#7dfaff", "#ff2e9f", "#5ef2b0", "#ffb74d", "#c49bff", "#ff8fc8", "#9ff7ff", "#ff4d6d"];
  const CH = ["D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7"];
  const P = "/api/logic";
  const NONE = " none";                       // the machine picker's "no machine" (a roster slug has no spaces)

  // ------------------------------------------------------------------------------------------------ formatting
  function trim(v) {
    return (Math.abs(v) >= 100 ? v.toFixed(1) : Math.abs(v) >= 10 ? v.toFixed(2) : v.toFixed(3)).replace(/\.?0+$/, "");
  }
  function fmtT(s) {
    if (s === null || s === undefined || !isFinite(s)) return "—";
    const a = Math.abs(s);
    const u = a >= 1 ? [1, "s"] : a >= 1e-3 ? [1e-3, "ms"] : a >= 1e-6 ? [1e-6, "µs"] : [1e-9, "ns"];
    return trim(s / u[0]) + " " + u[1];
  }
  function fmtHz(f) {
    if (!f || !isFinite(f)) return "—";
    const u = f >= 1e6 ? [1e6, "MHz"] : f >= 1e3 ? [1e3, "kHz"] : [1, "Hz"];
    return trim(f / u[0]) + " " + u[1];
  }
  const fmtRate = r => trim((r || 0) / 1e6) + " MHz";
  const fmtMs = v => v >= 1000 ? trim(v / 1000) + " s" : v + " ms";
  const fmtM = n => (n / 1e6).toFixed(n < 1e6 ? 3 : 1).replace(/\.?0+$/, "") + " M";
  const msg = e => String((e && e.message) || e);
  const when = c => (c || "").replace("T", " ").slice(5, 16);

  function mount(root, host) {
    const BOX = !!host.BOX;
    const el = (tag, cls, text) => {
      const e = document.createElement(tag);
      if (cls) e.className = cls;
      if (text != null) e.textContent = text;
      return e;
    };
    const add = (p, ...kids) => { kids.forEach(k => k && p.appendChild(k)); return p; };
    const clear = e => { while (e.firstChild) e.removeChild(e.firstChild); return e; };
    const btn = (text, cls, onclick) => {
      const b = el("button", cls || null, text);
      b.type = "button";
      if (onclick) b.addEventListener("click", onclick);
      return b;
    };
    const api = (method, path, body) => host.api(method, P + path, body);
    // What to check next (v4a B4): the first step and its reason, the rest behind MORE. The server sends the steps
    // (gatboxlib/logic.py NEXT_STEPS), so the 7", a phone and the desk say the same thing.
    const nextBox = (steps, cls) => {
      if (!steps || !steps.length) return null;
      const box = el("div", "lg-next");
      add(box, el("div", cls || "mut", "→ " + steps[0].do), steps[0].why ? el("div", "mut lg-why", steps[0].why) : null);
      if (steps.length > 1) {
        const more = el("div", "lg-more");
        more.hidden = true;
        steps.slice(1).forEach(x => add(more, el("div", "mut", "→ " + x.do), x.why ? el("div", "mut lg-why", x.why) : null));
        const b = btn("MORE", "lg-morebtn", () => { more.hidden = !more.hidden; b.textContent = more.hidden ? "MORE" : "LESS"; });
        add(box, b, more);
      }
      return box;
    };

    const L = {
      st: null, presets: null, caps: [], all: false, cur: null,
      preset: null, rate: null, ms: null, label: "", for: null,       // for: null = the dashboard's current machine
      names: {}, spec: "",
      view: {a: 0, b: 1}, data: null, fetching: false, pending: false,
      cursors: [], next: 0, namedOnly: true, bits: false, failNav: {}, pane: "checks",
      job: null, last: null, stepAt: 0, tick: null, poll: null, dec: null, decAt: -1, ended: [],
      sweep: false, lights: "check", stAt: 0, mapKey: "", rdAt: {}, sparks: [],
    };
    // A channel's label: the sticker's 1 to 8 (D0 = 1, an assumption until the owner's GPIO17 test reads it off the
    // hardware) or sigrok's 0 to 7. Only what's shown: ids stay D0-D7 in requests, sidecars and decoder specs.
    const zeroBased = () => !!(L.st && L.st.labels === "0-7");
    const lab = ch => { const i = CH.indexOf(ch); return i < 0 ? ch : "CH" + (zeroBased() ? i : i + 1); };

    // ------------------------------------------------------------------------------------------- the frame
    root.classList.add("lg");
    const side = el("div", "lg-side scroll"), main = el("div", "lg-main");
    add(root, side, main);
    // One card on top, the analyzer's state and then the capture, so CAPTURE is on the 7" without scrolling.
    const cTop = el("div", "card"), cStatus = el("div"), cCap = el("div"), cMap = el("div", "card"), cCaps = el("div", "card");
    add(cTop, cStatus, cCap);
    add(side, cTop, cMap, cCaps);

    const tools = el("div", "lg-tools");
    const tb = {};
    for (const [k, t, f] of [["fit", "FIT", () => fit()], ["zin", "+", () => zoom(0.5)], ["zout", "−", () => zoom(2)],
                             ["left", "◀", () => pan(-0.5)], ["right", "▶", () => pan(0.5)],
                             ["named", "NAMED", () => { L.namedOnly = !L.namedOnly; paintTools(); draw(); }],
                             ["clr", "A/B ✕", () => { L.cursors = []; L.next = 0; draw(); readout(); }]]) {
      tb[k] = btn(t, null, () => { if (L.cur) { f(); readout(); } });
      tools.appendChild(tb[k]);
    }
    tb.zin.setAttribute("aria-label", "zoom in"); tb.zout.setAttribute("aria-label", "zoom out");
    tb.left.setAttribute("aria-label", "back"); tb.right.setAttribute("aria-label", "forward");
    tb.clr.setAttribute("aria-label", "clear the A and B cursors");
    const wave = el("div", "lg-wave"), cv = el("canvas"), ro = el("div", "lg-readout hide");
    const empty = el("div", "lg-empty", "Capture a signal, or open one from CAPTURES.");
    add(wave, cv, empty, ro);
    const ctx = cv.getContext("2d");
    const tabs = el("div", "seg lg-tabs"), pane = el("div", "lg-pane scroll");
    const tabBtn = {};
    for (const [k, t] of [["checks", "CHECKS"], ["readings", "READINGS"], ["measure", "MEASURE"], ["decode", "DECODE"],
                          ["info", "INFO"]]) {
      tabBtn[k] = btn(t, null, () => { L.pane = k; renderPane(); });
      tabs.appendChild(tabBtn[k]);
    }
    add(main, tools, wave, tabs, pane);

    // ------------------------------------------------------------------------------------------- status
    const usb = () => (L.st && L.st.usb) || {};
    const busy = () => !!(L.st && L.st.busy) || !!L.job;
    // The analyzer's state in one word: sysfs says whether it is there now, and whether sigrok's firmware is running
    // in it; the job's last scan says what sigrok made of it.
    function devState() {
      const st = L.st, u = usb(), sc = (st && st.scan) || {};
      if (!st) return ["…", "mut", ""];
      if (!st.spool) return ["NOT INSTALLED", "mut", "The LOGIC job isn't installed yet (no spool): the bootstrap puts it in."];
      if (L.job || st.busy) {
        const op = (L.job && L.job.op) || (st.request && st.request.op) || (st.status && st.status.op);
        return [{scan: "SCANNING", meta: "SAVING", clipcheck: "CHECKING", hunt: "HUNTING"}[op] || "CAPTURING", "cy glow", ""];
      }
      if (!u.present) return ["UNPLUGGED", "mut", "Plug the analyzer into the Pi."];
      if (u.firmware) return ["READY", "ok glow", st.device || ""];
      if (sc.state === "error") return ["ERROR", "bad", sc.text || ""];
      return ["PLUGGED IN", "cy", "Its firmware loads at the first scan or capture (a couple of seconds)."];
    }
    function renderStatus() {
      clear(cStatus);
      const [word, cls, text] = devState();
      const top = el("div", "lg-row");
      const rescan = btn("RESCAN", null, doScan);
      rescan.disabled = busy() || !(L.st && L.st.spool) || !usb().present;
      add(top, el("span", "badge lg-pill " + cls, word), el("span", "hsp"), rescan);
      add(cStatus, top, text ? el("div", "mut lg-dev", text) : null);
      const s = L.st && L.st.status;
      if (s && s.op === "scan" && s.state === "stopped" && !busy())
        add(cStatus, el("div", "bad", s.error || "the scan stopped"), s.hint ? el("div", "mut", "→ " + s.hint) : null);
      if (host.nav) host.nav(L.st);
    }
    // FOR: the machine the next capture is filed under. The dashboard's current machine unless picked here; picking
    // one here doesn't change the logger's machine (as on DUMP).
    function forRow() {
      const cur = host.machine && host.machine();
      const name = L.for ? (L.for.slug ? L.for.name : "unassigned") : (cur ? cur.name : "unassigned");
      const fr = el("div", "btnrow lg-for");
      // the name may take two lines: beside CURRENT on the 7" one line holds only "FOR: Gauntl…"
      const fb = btn("", "lg-wide", pickFor);
      fb.appendChild(el("span", "lg-clamp", "FOR: " + name));
      fr.appendChild(fb);
      if (L.for) fr.appendChild(btn("CURRENT", null, () => { L.for = null; renderCapture(); loadCaps(); }));
      return fr;
    }
    async function pickFor() {
      const m = await host.pickMachine("File the next capture under which machine?", true);
      if (!m) return;
      L.for = m.slug ? m : {slug: "", name: "unassigned"};
      renderCapture(); loadCaps();
    }
    const forSlug = () => {
      if (L.for) return L.for.slug || "unassigned";
      const cur = host.machine && host.machine();
      return cur ? cur.slug : "unassigned";
    };

    // ------------------------------------------------------------------------------------------- capture
    const presetOf = k => (L.presets || {})[k] || null;
    function applyPreset(k) {
      const p = presetOf(k);
      L.preset = k;
      L.sweep = false;
      if (!p) return;
      if (L.st && L.st.rates.includes(p.rate)) L.rate = p.rate;
      if (L.st && L.st.durations_ms.includes(p.ms)) L.ms = p.ms;
      L.names = {};
      CH.forEach(c => (L.names[c] = (p.channels || {})[c] || ""));
      if (p.decoder) L.spec = p.decoder;
    }
    async function pickPreset() {
      const ks = Object.keys(L.presets || {});
      const k = await host.pickFrom("Which signal? (sets the rate, the length and the clip map)",
                                    ks.map(k => ({key: k, title: L.presets[k].name, sub: L.presets[k].for || "",
                                                  find: [k, L.presets[k].name.toLowerCase()]})), L.preset);
      if (k == null) return;
      applyPreset(k); renderCapture(); renderMap();
    }
    // the longest capture a rate may ask for (measured on the Pi: logicio.MAX_MS); an older server sends one cap
    const maxMs = r => {
      const m = L.st && L.st.max_ms && L.st.max_ms[String(r)];
      return m != null ? m : L.st ? Math.floor(L.st.max_samples * 1000 / (r || 1)) : 0;
    };
    async function pickRate() {
      const k = await host.choose("Sample rate", "Faster shows shorter pulses but holds a shorter capture.",
                                  L.st.rates.map(r => [String(r), `${fmtRate(r)} · up to ${fmtMs(maxMs(r))}`, r === L.rate]));
      if (k == null) return;
      L.rate = +k; renderCapture();
    }
    async function pickMs() {
      const top = maxMs(L.rate);
      const k = await host.choose("How long", L.rate ? `${fmtRate(L.rate)} holds ${fmtMs(top)} at most. Longer means a bigger file.`
                                                     : "Longer means a bigger file.",
                                  L.st.durations_ms.filter(v => !L.rate || v <= top).map(v => [String(v), fmtMs(v), v === L.ms]));
      if (k == null) return;
      L.ms = +k; renderCapture();
    }
    // TRIGGER (LOGIC v3, C3): the capture waits for one line's edge. An older gatbox-web lists no choices: no button.
    const trigOK = () => !!(L.st && L.st.trigger_pre && L.st.trigger_wait_s);
    const trigName = t => L.names[t.ch] || lab(t.ch);
    async function pickTrigger() {
      const t = L.trig;
      const ch = await host.choose("Trigger", "The capture waits for an edge on this line, then keeps some of what came before " +
                                   "it. NO TRIGGER starts at once.",
                                   [["", "NO TRIGGER", !t]].concat(CH.map(c => [c, L.names[c] ? `${L.names[c]} · ${lab(c)}` : lab(c),
                                                                                 !!t && t.ch === c])));
      if (ch == null) return;
      if (ch === "") { L.trig = null; renderCapture(); return; }
      const nm = L.names[ch] || lab(ch);
      const edge = await host.choose(`Trigger on ${nm}`, "Which edge starts it?",
                                     [["rise", "RISE (low to high)", !!t && t.edge === "rise"], ["fall", "FALL (high to low)", !!t && t.edge === "fall"]]);
      if (edge == null) return;
      const pre = await host.choose("Before the edge", "How much of the capture comes from before the edge.",
                                    L.st.trigger_pre.map(p => [String(p), p ? `${p} %` : "NONE", !!t && t.pre === p]));
      if (pre == null) return;
      const wait = await host.choose("How long to wait", `If ${nm} doesn't ${edge} in this time, the capture stops and says so.`,
                                     L.st.trigger_wait_s.map(s => [String(s), `${s} s`, (t ? t.wait_s : 10) === s]));
      if (wait == null) return;
      L.trig = {ch, edge, pre: +pre, wait_s: +wait};
      renderCapture();
    }
    async function pickLabel() {
      const v = await host.keypad({title: "Name this capture (what it shows, e.g. U12 ADC)", max: 80, value: L.label});
      if (v == null) return;
      L.label = v.trim(); renderCapture();
    }
    function sweepBtn(on, f) {
      const b = btn(on ? "SWEEP: YES" : "SWEEP: NO", on ? "on" : null, f);
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.title = "The inputs moved while it captured (a gun swept across the screen, a knob turned)";
      return b;
    }
    function goodBtn(on, f) {
      const b = btn(on ? "KNOWN GOOD: YES" : "KNOWN GOOD: NO", on ? "on" : null, f);
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.title = "A good board's capture: COMPARE measures other captures of this kind against it";
      return b;
    }
    function renderCapture() {
      clear(cCap);
      if (!L.st || !L.presets) { cCap.appendChild(el("div", "mut", "…")); return; }
      const p = presetOf(L.preset);
      const pb = btn(p ? p.name : "PICK A SIGNAL", "lg-wide", pickPreset);
      const what = p && p.for ? el("div", "mut lg-sub lg-what", p.for) : null;
      if (what) what.title = p.for;
      add(cCap, pb, what);
      const rr = el("div", "btnrow lg-two");
      add(rr, btn(L.rate ? fmtRate(L.rate) : "RATE", null, pickRate), btn(L.ms ? fmtMs(L.ms) : "LENGTH", null, pickMs));
      if (trigOK()) {
        const tb = btn("", L.trig ? "on" : null, pickTrigger);
        tb.appendChild(el("span", "lg-clamp", L.trig ? `${trigName(L.trig)} ${L.trig.edge === "rise" ? "↑" : "↓"}` : "TRIGGER"));
        tb.setAttribute("aria-label", L.trig ? `Trigger: ${trigName(L.trig)} ${L.trig.edge}s` : "Trigger: none");
        rr.appendChild(tb);
      }
      cCap.appendChild(rr);
      const n = (L.rate || 0) * (L.ms || 0) / 1000, over = !!n && L.ms > maxMs(L.rate);
      cCap.appendChild(el("div", over ? "bad" : "mut", !n ? "" : over ? `${fmtRate(L.rate)} holds ${fmtMs(maxMs(L.rate))} at most: shorten it or lower the rate`
                                                                    : `${fmtM(n)} samples, one per ${fmtT(1 / L.rate)}`));
      if (L.trig && trigOK())
        cCap.appendChild(el("div", "cy", `Waits up to ${L.trig.wait_s} s for ${trigName(L.trig)} to ${L.trig.edge}` +
                                         (L.trig.pre ? `; ${L.trig.pre} % from before it` : "")));
      cCap.appendChild(forRow());
      // SWEEP only where a preset reads values: it says the inputs moved during the capture, so a reading that never
      // changes is flagged (READINGS)
      const lr = el("div", "btnrow lg-for lg-lab");
      const lb = btn("", "lg-wide", pickLabel);
      lb.appendChild(el("span", "lg-clamp", L.label ? "LABEL: " + L.label : "LABEL (optional)"));
      lr.appendChild(lb);
      if (p && (p.readings || []).length) lr.appendChild(sweepBtn(L.sweep, () => { L.sweep = !L.sweep; renderCapture(); }));
      cCap.appendChild(lr);
      const op = busy() && L.job && L.job.op;
      const gr = el("div", "btnrow lg-gorow");
      const cc = btn(op === "clipcheck" ? "CHECKING…" : "CLIP CHECK", "lg-cc", doClipCheck);
      cc.disabled = busy() || !L.st.spool || !usb().present;
      cc.title = "100 ms at 4 MHz, not kept: which lines move";
      const go = btn(op === "capture" ? "CAPTURING…" : "CAPTURE", "primary lg-go", doCapture);
      go.disabled = busy() || over || !n || !L.st.spool || !usb().present;
      add(gr, cc, go);
      cCap.appendChild(gr);
      if (huntOK()) cCap.appendChild(huntCard(busy() || over || !n || !L.st.spool || !usb().present));
      if (!usb().present && L.st.spool && !busy()) cCap.appendChild(el("div", "mut", "Plug the analyzer in to capture."));
      jobCard();
    }
    // A capture's progress: sigrok-cli takes about its length plus a second and a half (the Pi, Task 0b), so the bar runs
    // on this page's clock from when the job said "capturing".
    function progress() {
      const s = L.st && L.st.status, j = L.job;
      if (!j || !s || s.job !== j.id || s.state !== "running") return 0.03;
      if (s.step !== "capturing") return s.progress || 0.1;
      return 0.1 + 0.8 * Math.min(1, (Date.now() - L.stepAt) / 1000 / (s.expect_s || 2));
    }
    // The job's progress, else the last result.
    function jobCard() {
      L.fill = null;
      const s = L.st && L.st.status, j = L.job;
      if (j && j.op === "hunt") { huntProgress(s && s.job === j.id && s.state === "running" ? s : null); return; }
      if (L.last && L.last.op === "hunt") { huntResult(L.last); return; }
      if (j && (j.op === "capture" || j.op === "clipcheck")) {
        const mine = s && s.job === j.id && s.state === "running";
        const prog = progress();
        const bar = el("div", "lg-bar"), fill = el("div");
        fill.style.width = Math.round(prog * 100) + "%";
        bar.appendChild(fill);
        add(cCap, bar, el("div", "mut", !mine ? "queued: starting…" : s.text || s.step || ""));
        L.fill = fill;
        return;
      }
      const r = L.last;
      if (r && r.op === "clipcheck") {
        if (r.state === "stopped")
          add(cCap, el("div", "bad", "CLIP CHECK STOPPED: " + (r.error || "")), r.hint ? el("div", "mut", "→ " + r.hint) : null);
        else if (r.state === "done" && r.result) {
          const x = r.result;
          add(cCap, el("div", x.quiet || (x.issues || []).length ? "warn" : "ok", "CLIP CHECK: " + lineCounts(x.lines) +
                       ((x.issues || []).length ? ` · ${x.issues.length} not as the signal expects` : "") +
                       (x.quiet ? " · nothing moves" : "") + ". The clip map shows each line."));
        }
        return;
      }
      if (!r || r.op !== "capture") return;
      if (r.state === "done" && r.result) {
        const x = r.result;
        add(cCap, el("div", "ok", `CAPTURED ${x.id} · ${fmtM(x.samples || 0)} samples`),
            x.short ? el("div", "warn", "SHORT: " + x.short) : null);
      } else if (r.state === "stopped") {
        add(cCap, el("div", "bad", "STOPPED: " + (r.error || "")), r.hint ? el("div", "mut", "→ " + r.hint) : null);
      }
    }
    // HUNT (LOGIC v4b, P1): the same capture again and again until one is wrong, a cap, or STOP. It files the capture that
    // stopped it and the one before it. While it runs it holds the analyzer, as a capture does.
    const huntOK = () => !!(L.st && L.st.hunt);
    const STOP_WORDS = {check: ["CHECK", "a timing check FAILs or finds nothing to check"],
                        expect: ["EXPECT", "a line isn't as the signal expects, or nothing moves"],
                        flags: ["FLAGS", "a reading is flagged (ALL ZERO, STUCK BIT…)"],
                        compare: ["COMPARE", "it differs from the known-good capture"]};
    function huntCard(off) {
      const box = el("div", "lg-hunt");
      if (!L.huntOpen) {
        const b = btn("HUNT…", "lg-wide", () => { L.huntOpen = true; renderCapture(); });
        b.title = "Capture again and again until something goes wrong: for a fault that comes and goes";
        box.appendChild(b);
        return box;
      }
      if (!L.huntStops) L.huntStops = ["check", "expect", "flags"];
      add(box, el("h3", null, "HUNT: CAPTURE UNTIL SOMETHING IS WRONG"),
          el("div", "mut", "Stops on any of these (tap to turn one off):"));
      const row = el("div", "btnrow lg-stops");
      for (const k of L.st.hunt.stops) {
        const on = L.huntStops.includes(k), b = btn(STOP_WORDS[k][0], on ? "on" : null, () => {
          L.huntStops = on ? L.huntStops.filter(x => x !== k) : L.huntStops.concat(k); renderCapture();
        });
        b.setAttribute("aria-pressed", on ? "true" : "false");
        b.title = STOP_WORDS[k][1];
        row.appendChild(b);
      }
      box.appendChild(row);
      for (const k of L.huntStops) box.appendChild(el("div", "mut lg-sub", `${STOP_WORDS[k][0]}: ${STOP_WORDS[k][1]}`));
      const mm = L.huntMin || L.st.hunt.max_min, nn = L.huntN || L.st.hunt.max_n;
      const caps = el("div", "btnrow lg-two");
      add(caps, btn(`UP TO ${mm} MIN`, null, async () => {
        const k = await host.choose("How long, at most", "It stops sooner when a capture is wrong.",
                                    [1, 5, 10, 15, 30].filter(v => v <= L.st.hunt.max_min).map(v => [String(v), `${v} min`, v === mm]));
        if (k != null) { L.huntMin = +k; renderCapture(); }
      }), btn(`UP TO ${nn} CAPTURES`, null, async () => {
        const k = await host.choose("How many captures, at most", "It stops sooner when a capture is wrong.",
                                    [10, 50, 100, 250, 500].filter(v => v <= L.st.hunt.max_n).map(v => [String(v), String(v), v === nn]));
        if (k != null) { L.huntN = +k; renderCapture(); }
      }));
      box.appendChild(caps);
      box.appendChild(el("div", "mut", "Between captures the analyzer doesn't look (the blind time: it is measured and shown). " +
                                       "A fault shorter than that gap can slip through."));
      const gr = el("div", "btnrow lg-gorow");
      const go = btn("START HUNT", "primary lg-go", doHunt);
      go.disabled = off || !L.huntStops.length;
      add(gr, btn("CLOSE", null, () => { L.huntOpen = false; renderCapture(); }), go);
      box.appendChild(gr);
      return box;
    }
    async function doHunt() {
      const body = {preset: L.preset || "", rate: L.rate, ms: L.ms, label: L.label, machine: forSlug(),
                    channels: Object.assign({}, L.names), sweep: L.sweep, stop_on: L.huntStops.slice(),
                    max_min: L.huntMin || L.st.hunt.max_min, max_n: L.huntN || L.st.hunt.max_n};
      if (L.trig && trigOK()) body.trigger = Object.assign({}, L.trig);
      L.last = null;
      try {
        const r = await api("POST", "/hunt", body);
        follow(r.id, "hunt");
      } catch (e) {
        L.last = {op: "hunt", state: "stopped", error: msg(e)};
      }
      renderCapture(); renderStatus();
    }
    async function doStop() {
      try { await api("POST", "/stop"); host.toast("STOPPING after this capture"); } catch (e) { host.toast(msg(e), "bad", 6000); }
      pollStatus();
    }
    function huntProgress(s) {
      const h = (s && s.hunt) || {}, stopping = !!(L.st && L.st.hunt && L.st.hunt.stopping);
      const bar = el("div", "lg-bar"), fill = el("div");
      fill.style.width = Math.round(((s && s.progress) || 0.02) * 100) + "%";
      bar.appendChild(fill);
      const kv = el("div", "lg-kv");
      add(kv, el("div", "mut", "Captures"), el("div", null, s ? `${h.n || 0} · ${h.passes || 0} as expected` : "starting…"),
          el("div", "mut", "Time"), el("div", null, s ? `${fmtT(h.elapsed_s || 0)} of ${h.max_s ? h.max_s / 60 + " min" : "…"}` : "…"),
          el("div", "mut", "Blind time"), el("div", null, h.blind_ms ? `${h.blind_ms.avg} ms between captures (${h.blind_ms.max} ms at most)` : "…"),
          el("div", "mut", "Last"), el("div", h.last && !h.last.ok ? "bad" : null, h.last ? `capture ${h.last.n}: ${h.last.text}` : "…"));
      const st = btn(stopping ? "STOPPING…" : "STOP", "lg-stop", doStop);
      st.disabled = stopping || !s;
      add(cCap, el("h3", null, "HUNTING"), bar, kv, st,
          el("div", "mut", "HUNT holds the analyzer: CAPTURE and CLIP CHECK wait until it ends."));
    }
    function huntResult(r) {
      if (r.state === "stopped") {
        add(cCap, el("div", "bad", "HUNT STOPPED: " + (r.error || "")), r.hint ? el("div", "mut", "→ " + r.hint) : null);
        return;
      }
      if (r.state !== "done" || !r.result) return;
      const h = r.result.hunt || {}, caught = h.stopped_by === "fault";
      add(cCap, el("div", caught ? "warn" : "ok", caught ? `HUNT CAUGHT IT on capture ${h.n} of ${h.n}: ${h.reason}`
                                                        : `HUNT: ${h.n} captures, none wrong (${h.reason})`),
          el("div", "mut", `${(r.result.filed || []).length} filed: ` + (caught ? "the one that stopped it and the one before it." : "the last one.") +
                           (h.blind_ms ? ` Blind time ${h.blind_ms.avg} ms between captures.` : "")));
    }
    async function doCapture() {
      const body = {preset: L.preset || "", rate: L.rate, ms: L.ms, label: L.label, machine: forSlug(),
                    channels: Object.assign({}, L.names), sweep: L.sweep};
      if (L.trig && trigOK()) body.trigger = Object.assign({}, L.trig);
      L.last = null;
      try {
        const r = await api("POST", "/capture", body);
        follow(r.id, "capture");
      } catch (e) {
        L.last = {op: "capture", state: "stopped", error: msg(e)};
      }
      renderCapture(); renderStatus();
    }
    async function doClipCheck() {
      L.last = null;
      try {
        const r = await api("POST", "/clipcheck", {preset: L.preset || "", channels: Object.assign({}, L.names)});
        follow(r.id, "clipcheck");
      } catch (e) {
        L.last = {op: "clipcheck", state: "stopped", error: msg(e)};
      }
      renderCapture(); renderStatus();
    }
    async function doScan() {
      try {
        const r = await api("POST", "/scan");
        follow(r.id, "scan");
      } catch (e) { host.toast(msg(e), "bad", 6000); }
      renderStatus(); renderCapture();
    }

    // ------------------------------------------------------------------------------------------- the job
    function follow(id, op, capture) {
      L.job = {id, op, capture};
      L.stepAt = 0;
      clearTimeout(L.poll);
      L.poll = setTimeout(pollStatus, 1000);
    }
    async function pollStatus() {
      L.poll = null;
      try { onStatus(await api("GET", "/status")); } catch (e) { /* the next poll or event */ }
      if (!L.poll && (L.job || (L.st && L.st.busy))) L.poll = setTimeout(pollStatus, 1000);
    }
    function onStatus(st) {
      const s = st.status, j = L.job;
      // A poll's answer can land after the event that said this job ended, and still show it running. It is older than
      // what the page holds: taken, it would follow the finished job again and hold CLIP CHECK and CAPTURE off.
      if (s && s.job && s.state === "running" && L.ended.includes(s.job)) return;
      L.st = st; L.stAt = Date.now();
      if (!j && st.busy && s && s.state === "running" && s.job) {
        follow(s.job, s.op, s.id);                        // a job this page didn't start (the phone, or before a reload)
      }
      if (L.job && s && s.job === L.job.id) {
        if (s.state === "running" && s.step === "capturing" && !L.stepAt) L.stepAt = Date.now();
        if (s.state === "done" || s.state === "stopped") finished(s);
      }
      clearInterval(L.tick);
      if (L.job && L.job.op === "capture")
        L.tick = setInterval(() => { if (L.fill) L.fill.style.width = Math.round(progress() * 100) + "%"; }, 250);
      // Busy with no job followed (a request not claimed yet, or a finished job's claim not yet let go): ask again in
      // 1 s rather than wait for the next event or the 5 s refresh.
      if (!L.job && st.busy && !L.poll) L.poll = setTimeout(pollStatus, 1000);
      renderStatus(); renderCapture();
      const lt = lights(), key = [st.labels, lt ? lt.src + (lt.age != null ? Math.floor(lt.age / 30) : "") : "", (st.clipcheck || {}).epoch].join("|");
      if (key !== L.mapKey) renderMap();
    }
    function finished(s) {
      const j = L.job;
      L.job = null; L.stepAt = 0;
      L.ended = [j.id].concat(L.ended).slice(0, 8);
      clearTimeout(L.poll); clearInterval(L.tick);
      if (j.op === "capture") {
        L.last = s;
        if (s.state === "stopped") host.toast("CAPTURE STOPPED: " + (s.error || ""), "bad", 8000);
        if (s.state === "done" && s.result) {
          host.toast(`CAPTURED ${s.result.id}${s.result.short ? " (short)" : ""}`, s.result.short ? "warn" : null);
          loadCaps();
          openCap(s.result.id);
        }
      } else if (j.op === "hunt") {
        L.last = s;
        if (s.state === "stopped") host.toast("HUNT STOPPED: " + (s.error || ""), "bad", 8000);
        if (s.state === "done" && s.result) {
          const h = s.result.hunt || {};
          host.toast(h.stopped_by === "fault" ? `HUNT CAUGHT IT: capture ${h.n}` : `HUNT ENDED: ${h.n} captures, none wrong`,
                     h.stopped_by === "fault" ? "warn" : null, 8000);
          loadCaps();
          openCap(s.result.id);
        }
      } else if (j.op === "clipcheck") {
        L.last = s;
        if (s.state === "stopped") host.toast("CLIP CHECK STOPPED: " + (s.error || ""), "bad", 8000);
        if (s.state === "done") { L.lights = "check"; renderMap(); }
      } else if (j.op === "scan") {
        if (s.state === "done") host.toast("ANALYZER READY");
      } else if (j.op === "meta") {
        if (s.state === "done") {
          host.toast("SAVED");
          loadCaps();
          if (L.cur && s.result && s.result.id === L.cur.meta.id) openCap(L.cur.meta.id, true);
        } else host.toast(s.error || "not saved", "bad", 6000);
      }
    }
    async function edit(body) {
      if (!L.cur) return;
      try {
        const r = await api("POST", "/meta/" + encodeURIComponent(L.cur.meta.id), body);
        follow(r.id, "meta", L.cur.meta.id);
      } catch (e) { host.toast(msg(e), "bad", 6000); }
      renderStatus(); renderCapture();
    }

    // ------------------------------------------------------------------------------------------- clip map
    // A signal's pin on the chip (C3): the open capture's (its sidecar's, or its preset's) else the chosen preset's.
    // Keyed by signal, so a relabelled channel keeps the right pin.
    function pinOf(sig) {
      if (!sig) return null;
      const pins = Object.assign({}, (presetOf(L.preset) || {}).pins || {}, (L.cur && L.cur.pins) || {});
      const v = pins[sig];
      return v != null && v !== "" ? v : null;
    }
    const STATE = {moving: ["MOVING", "ok"], high: ["HIGH", "warn"], low: ["LOW", "cy"]};
    function lineCounts(lines) {
      const n = {moving: 0, high: 0, low: 0};
      Object.values(lines || {}).forEach(v => { if (v && n[v.state] != null) n[v.state]++; });
      return `${n.moving} moving · ${n.high} HIGH · ${n.low} LOW`;
    }
    // What lights the clip map's rows: the last CLIP CHECK while it's fresh (by the Pi's clock), unless a capture was
    // opened since; else the open capture's own lines.
    function lights() {
      const st = L.st || {}, cc = st.clipcheck;
      const age = cc && cc.age_s != null ? cc.age_s + (Date.now() - L.stAt) / 1000 : null;
      const fresh = age != null && age <= (st.clipcheck_fresh_s || 600);
      const fromCheck = () => ({src: "check", age, lines: cc.lines || {}, issues: cc.issues || [], quiet: !!cc.quiet,
                                next: cc.next || {}, names: cc.channels || {}});
      if (fresh && (L.lights === "check" || !L.cur)) return fromCheck();
      if (L.cur && L.cur.lines)
        return {src: "cap", lines: L.cur.lines, issues: L.cur.issues || [], quiet: !!L.cur.quiet, next: L.cur.next || {},
                names: L.cur.meta.channels || {}};
      return null;
    }
    const ago = s => s < 60 ? Math.round(s) + " s" : Math.round(s / 60) + " min";
    async function toggleLabels() {
      const want = zeroBased() ? "1-8" : "0-7";
      try {
        const r = await api("POST", "/settings", {labels: want});
        if (L.st) L.st.labels = r.labels;
      } catch (e) { host.toast(msg(e), "bad", 6000); return; }
      renderMap(); renderPane(); draw();
    }
    function renderMap() {
      clear(cMap);
      const p = presetOf(L.preset), lt = lights();
      L.mapKey = [L.st && L.st.labels, lt ? lt.src + (lt.age != null ? Math.floor(lt.age / 30) : "") : "",
                  ((L.st && L.st.clipcheck) || {}).epoch].join("|");
      cMap.appendChild(el("h2", null, "CLIP MAP"));
      // the analyzer's limits, always on screen (the laptop page's warning, word for word in substance)
      cMap.appendChild(el("div", "warn lg-truth", "Clip GND first. TTL or 3.3 V logic only: 5.25 V is the most any input takes. " +
                                                 "A channel left unclipped reads HIGH."));
      if (p && p.clip) cMap.appendChild(el("div", "mut lg-sub", p.clip));
      const g = el("div", "lg-map");
      // an issue marks its row only while the row still carries that signal's name: renamed since, it may not apply
      const key = v => String(v || "").replace(/\s+/g, "").toLowerCase();
      const miss = {};
      if (lt) lt.issues.forEach(x => { if (x.ch && key(L.names[x.ch]) === key(x.signal)) miss[x.ch] = true; });
      const renamed = lt && CH.some(c => key(L.names[c]) !== key(lt.names[c]));
      CH.forEach((c, i) => {
        const b = btn(null, "lg-ch", async () => {
          const v = await host.keypad({title: `Name ${lab(c)} (sigrok ${c}), e.g. /WR`, max: 24, value: L.names[c] || ""});
          if (v == null) return;
          L.names[c] = v.trim();
          renderMap(); draw();
        });
        const sw = el("span", "lg-sw"), pin = pinOf(L.names[c]);
        sw.style.background = COLORS[i];
        const st = lt && lt.lines[c] && STATE[lt.lines[c].state];
        if (miss[c]) b.classList.add("lg-miss");
        const t1 = el("span", "lg-l1"), t2 = el("span", "lg-l2");
        add(t1, el("span", "mut", lab(c)), el("b", null, L.names[c] || c));
        add(t2, pin != null ? el("span", "mut", "pin " + pin) : null,
            st ? el("span", "lg-state " + (miss[c] ? "bad" : st[1]), st[0]) : null);
        const tx = el("span", "lg-chtx");
        add(tx, t1, t2.childNodes.length ? t2 : null);
        add(b, sw, tx);
        g.appendChild(b);
      });
      cMap.appendChild(g);
      if (lt) {
        cMap.appendChild(el("div", "mut lg-sub", lt.src === "check" ? `Lit by the CLIP CHECK ${ago(lt.age)} ago.`
                                                                   : "Lit by what each line did in this capture."));
        if (renamed) cMap.appendChild(el("div", "warn lg-sub", lt.src === "check" ? "The names changed since: CLIP CHECK again to judge them."
                                                                                  : "The names here aren't the capture's saved ones."));
        if (lt.quiet) add(cMap, el("div", "bad", "No edges on any channel: board off, or every hook off?"), nextBox(lt.next && lt.next.quiet));
        lt.issues.forEach(x => add(cMap, el("div", "bad lg-issue", x.text), nextBox(x.next)));
      }
      const lb = btn(zeroBased() ? "LABELS 0–7 (sigrok)" : "LABELS 1–8 (sticker)", "lg-wide", toggleLabels);
      lb.title = "How the channels are numbered on this page: as on the analyzer's sticker, or as sigrok counts them";
      cMap.appendChild(lb);
      if (L.cur) {
        const was = L.cur.meta.channels || {};
        const dirty = CH.some(c => (L.names[c] || "") !== (was[c] || ""));
        if (dirty) {
          const sv = btn("SAVE THESE NAMES TO THE CAPTURE", "lg-wide", () => {
            const ch = {};
            CH.forEach(c => { if (L.names[c]) ch[c] = L.names[c]; });
            edit({channels: ch});
          });
          sv.disabled = busy();
          cMap.appendChild(sv);
        }
      }
    }

    // ------------------------------------------------------------------------------------------- captures
    async function loadCaps() {
      const slug = forSlug(), all = L.all;
      let r;
      try { r = await api("GET", "/captures" + (all ? "" : "?machine=" + encodeURIComponent(slug))); } catch (e) { r = []; }
      if (all !== L.all || (!all && slug !== forSlug())) return;   // changed while this was on its way
      L.caps = r;
      renderCaps();
    }
    function renderCaps() {
      clear(cCaps);
      cCaps.appendChild(el("h2", null, "CAPTURES"));
      const seg = el("div", "seg");
      for (const [k, t] of [[false, "THIS MACHINE"], [true, "ALL"]]) {
        const b = btn(t, L.all === k ? "on" : null, () => { L.all = k; renderCaps(); loadCaps(); });
        seg.appendChild(b);
      }
      cCaps.appendChild(seg);
      const list = el("div", "lg-caps");
      if (!L.caps.length) list.appendChild(el("div", "mut", L.all ? "None yet." : "None for this machine yet."));
      for (const c of L.caps) {
        const b = btn(null, "row" + (L.cur && L.cur.meta.id === c.id ? " on" : ""), () => openCap(c.id));
        const top = el("div");
        add(top, el("b", null, c.label || c.id),
            c.short ? el("span", "tag bad", "SHORT") : null,
            c.source === "laptop" ? el("span", "tag cy", "LAPTOP") : null,
            c.reference ? el("span", "tag ok", "GOOD") : null,
            c.trigger ? el("span", "tag cy", "TRIG") : null,
            c.archived ? el("span", "tag mut", "ARCHIVED") : null,
            c.example ? el("span", "tag mut", "EXAMPLE") : null);
        add(b, top, el("div", "mut", `${when(c.created)} · ${fmtRate(c.samplerate)} · ${fmtMs(c.duration_ms || 0)}` +
                                      (L.all ? " · " + (c.machine || "unassigned") : "")));
        list.appendChild(b);
      }
      cCaps.appendChild(list);
    }
    async function openCap(id, keepView) {
      let d;
      try { d = await api("GET", "/capture/" + encodeURIComponent(id)); } catch (e) { host.toast(msg(e), "bad", 6000); return; }
      const same = L.cur && L.cur.meta.id === id;
      L.cur = d;
      const m = d.meta;
      L.names = {};
      CH.forEach(c => (L.names[c] = (m.channels || {})[c] || ""));
      if (m.preset && presetOf(m.preset)) L.preset = m.preset;
      L.spec = m.decoder || (presetOf(m.preset) || {}).decoder || L.spec;
      if (!(same && keepView)) {
        L.cursors = []; L.next = 0; L.failNav = {}; L.dec = null; L.decAt = -1; L.data = null; L.rdAt = {};
        if (L.pane === "compare") L.pane = "checks";
        L.lights = "cap";
        // a capture with readings and no timing checks opens on READINGS, and one without readings leaves it
        if (!(d.checks || []).length && (d.readings || []).length && L.pane === "checks") L.pane = "readings";
        else if (L.pane === "readings" && !(d.readings || []).length) L.pane = "checks";
      }
      empty.classList.add("hide");
      if (!same) { L.cmp = null; L.ov = null; L.ovData = null; }
      renderMap(); renderCaps(); renderCapture(); renderPane(); paintTools();
      if (same && keepView) { draw(); fetchView(); } else fit();
      readout();
      loadCompare(!!(same && L.cmp && L.cmp.full));          // which known-good captures there are (a full compare when one is shown)
    }

    // ------------------------------------------------------------------------------------------- KNOWN GOOD (LOGIC v3, C1)
    // A good board's capture, marked in INFO, and this one compared with it line by line, by signal name. The list of
    // references comes when a capture opens (nothing parsed); the comparison when COMPARE asks for it (both parsed).
    async function loadCompare(full) {
      if (!L.cur) return;
      const id = L.cur.meta.id, pick = L.cmpPick && L.cmpPick.for === id ? L.cmpPick.ref : null;
      const q = full ? (pick ? "?ref=" + encodeURIComponent(pick) : "") : "?list=1";
      L.cmpBusy = full;
      let r;
      try { r = await api("GET", "/compare/" + encodeURIComponent(id) + q); } catch (e) { r = {error: msg(e)}; }
      L.cmpBusy = false;
      if (!L.cur || L.cur.meta.id !== id) return;
      r.id = id; r.full = full;
      if (full || !L.cmp || L.cmp.id !== id || !L.cmp.full) L.cmp = r;   // a list never replaces a comparison
      if (L.pane === "checks" || L.pane === "compare") renderPane();
    }
    function openCompare() { L.pane = "compare"; renderPane(); }
    // CHECKS opens with this line when a known-good capture of this kind is on file.
    function goodLine() {
      const c = L.cmp;
      if (!c || c.id !== L.cur.meta.id || !c.ref) return null;
      if ((c.ref.preset || "") !== (L.cur.meta.preset || "")) return null;   // another kind of signal: COMPARE in INFO only
      const r = c.full && c.result;
      const v = !r ? ["KNOWN GOOD ON FILE", "cy"] : r.verdict === "MATCHES" ? ["MATCHES KNOWN GOOD", "ok"]
        : r.bad ? [`DIFFERS FROM KNOWN GOOD: ${r.bad}`, "bad"] : [`KNOWN GOOD: ${r.warn} TO LOOK AT`, "warn"];
      const row = el("div", "lg-row lg-good");
      add(row, el("span", "lg-verdict " + v[1], v[0]), el("span", "mut", c.ref.label || c.ref.id), btn("COMPARE", null, openCompare));
      return row;
    }
    function paneCompare() {
      const back = el("div", "btnrow lg-row");
      add(back, btn("BACK TO CHECKS", null, () => { L.pane = "checks"; renderPane(); }));
      pane.appendChild(back);
      const c = L.cmp;
      if (c && c.id === L.cur.meta.id && c.error) { pane.appendChild(el("div", "bad", c.error)); return; }
      if (c && c.id === L.cur.meta.id && !c.ref) {
        pane.appendChild(el("div", "mut", "No known-good capture to compare with. Open a capture of a good board of this kind " +
                                          "and mark it: INFO → KNOWN GOOD."));
        return;
      }
      if (!c || c.id !== L.cur.meta.id || !c.full) {
        pane.appendChild(el("div", "mut", "Comparing with the known-good capture…"));
        if (!L.cmpBusy) loadCompare(true);
        return;
      }
      const r = c.result, ref = c.ref;
      const head = el("div", "lg-row");
      add(head, el("span", "mut", "vs KNOWN GOOD"), el("b", null, ref.label || ref.id),
          el("span", "mut", `${when(ref.created)} · ${ref.machine || "unassigned"}`));
      if ((c.refs || []).length > 1)
        head.appendChild(btn("OTHER…", null, async () => {
          const k = await host.pickFrom("Compare with which known-good capture?",
            c.refs.map(x => ({key: x.id, title: x.label || x.id, sub: `${when(x.created)} · ${x.machine || "unassigned"} · ${x.preset || "no preset"}`,
                              find: [x.id, (x.label || "").toLowerCase(), x.machine || ""]})), ref.id);
          if (k == null || k === ref.id) return;
          L.cmpPick = {for: L.cur.meta.id, ref: k};
          L.cmp = null; renderPane();
        }));
      pane.appendChild(head);
      const v = r.verdict === "MATCHES" ? ["MATCHES: no difference in what both captures show", "ok"]
        : ["DIFFERS: " + [r.bad ? `${r.bad} difference${r.bad === 1 ? "" : "s"}` : "", r.warn ? `${r.warn} to look at` : ""]
            .filter(Boolean).join(", "), r.bad ? "bad" : "warn"];
      pane.appendChild(el("div", "lg-verdict " + v[1], v[0]));
      const list = el("div", "lg-issues");
      for (const f of r.findings) add(list, el("div", f.level === "info" ? "mut" : f.level, f.text), nextBox(f.next));
      if (r.findings.length) pane.appendChild(list);
      if (r.limit_text) pane.appendChild(el("div", "mut lg-src", "The 25 %: " + r.limit_text));
      pane.appendChild(overlayRow());
      pane.appendChild(el("div", "mut", `${r.same} line${r.same === 1 ? "" : "s"}, check${r.same === 1 ? "" : "s"} and bits the same.`));
      if ((r.ranges || []).length) {
        pane.appendChild(el("h3", null, "READINGS: THE RANGES (a gun's aim moves these: no verdict)"));
        const g = el("div", "lg-kv");
        for (const x of r.ranges)
          add(g, el("div", "mut", `${x.set} · ${x.slot}`), el("div", null, `${x.here[0]} to ${x.here[1]} here · ${x.ref[0]} to ${x.ref[1]} known good`));
        pane.appendChild(g);
      }
    }

    // OVERLAY (LOGIC v4b, P4): the known-good capture drawn faint under this one, its lines matched by signal name and
    // lined up on the trigger, else the first check's edge, else the start. ALIGN B ON A moves it by hand: put A on an
    // edge of this capture and B on the same edge of the faint one.
    function overlayRow() {
      const on = !!(L.ov && L.ov.for === L.cur.meta.id), row = el("div", "btnrow lg-row");
      const b = btn(on ? "OVERLAY: ON" : "OVERLAY", on ? "on" : null, () => (on ? overlayOff() : overlayOn()));
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.title = "Draw the known-good capture faint under this one";
      row.appendChild(b);
      if (on) {
        const al = btn("ALIGN B ON A", null, () => {
          const c = L.cursors;
          L.ov.offset_s += (c[1] - c[0]) / L.cur.samplerate;
          L.ov.how = "by hand"; L.ovData = null; fetchView(); renderPane();
        });
        al.disabled = L.cursors.length < 2;
        al.title = "A on an edge of this capture, B on the same edge of the faint one";
        row.appendChild(al);
      }
      const box = el("div");
      box.appendChild(row);
      if (on) box.appendChild(el("div", "mut lg-sub", `Lined up ${{trigger: "on the triggers", edge: `on ${L.ov.on}'s first edge`,
                                                     start: "at the start (no trigger or check to line up on)", "by hand": "by hand"}[L.ov.how]}; ` +
                                                     `${Object.keys(L.ov.map).length} line${Object.keys(L.ov.map).length === 1 ? "" : "s"} matched by name.`));
      return box;
    }
    async function overlayOn() {
      const id = L.cur.meta.id, pick = L.cmpPick && L.cmpPick.for === id ? L.cmpPick.ref : null;
      try {
        const o = await api("GET", "/overlay/" + encodeURIComponent(id) + (pick ? "?ref=" + encodeURIComponent(pick) : ""));
        L.ov = Object.assign(o, {for: id}); L.ovData = null;
      } catch (e) { host.toast(msg(e), "bad", 6000); return; }
      renderPane(); fetchView();
    }
    function overlayOff() { L.ov = null; L.ovData = null; renderPane(); draw(); }
    const ovOn = () => !!(L.ov && L.cur && L.ov.for === L.cur.meta.id);
    // this capture's sample -> the known-good one's, and back
    const toRef = s => (s / L.cur.samplerate + L.ov.offset_s) * L.ov.ref_rate;
    const fromRef = r => (r / L.ov.ref_rate - L.ov.offset_s) * L.cur.samplerate;
    async function fetchOverlay(a, b, px) {
      const ra = Math.max(0, Math.floor(toRef(a))), rb = Math.min(L.ov.ref_nsamples, Math.ceil(toRef(b)));
      if (rb - ra < 2) { L.ovData = null; return; }
      try {
        const d = await api("GET", `/view/${encodeURIComponent(L.ov.ref.id)}?a=${ra}&b=${rb}&px=${px}`);
        if (ovOn()) L.ovData = d;
      } catch (e) { L.ovData = null; }
    }

    // ------------------------------------------------------------------------------------------- the waveform
    const AXIS = BOX ? 28 : 26;
    const gut = () => (cv.getBoundingClientRect().width < 520 ? 76 : 96);
    function rowsShown() {
      if (!L.cur) return [];
      const order = L.cur.order;
      if (!L.namedOnly) return order;
      const named = order.filter(c => (L.names[c] || "").trim());
      return named.length ? named : order;
    }
    function size() {
      const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      if (cv.width !== Math.round(r.width * dpr) || cv.height !== Math.round(r.height * dpr)) {
        cv.width = Math.round(r.width * dpr); cv.height = Math.round(r.height * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      return {w: r.width, h: r.height};
    }
    const plotW = () => Math.max(10, cv.getBoundingClientRect().width - gut());
    const xOf = s => gut() + (s - L.view.a) / (L.view.b - L.view.a) * plotW();
    const sOf = x => L.view.a + (x - gut()) / plotW() * (L.view.b - L.view.a);
    function setView(a, b) {
      const n = L.cur.nsamples, span = Math.max(8, Math.min(n, b - a));
      a = Math.max(0, Math.min(a, n - span));
      L.view = {a, b: a + span};
      draw(); fetchView();
    }
    function fit() { if (L.cur) setView(0, L.cur.nsamples); }
    function zoom(f, at) {
      if (!L.cur) return;
      const c = at ?? (L.view.a + L.view.b) / 2;
      setView(c - (c - L.view.a) * f, c + (L.view.b - c) * f);
    }
    function pan(frac) { if (L.cur) { const s = (L.view.b - L.view.a) * frac; setView(L.view.a + s, L.view.b + s); } }
    function jumpTo(sample, before, after) {
      if (!L.cur) return;
      const sr = L.cur.samplerate;
      setView(sample - before * sr, sample + after * sr);
      L.cursors = [sample]; L.next = 1; readout();
    }
    // The visible window plus one window either side, so a short pan draws at once. One request out at a time; the
    // latest view wins.
    async function fetchView() {
      if (!L.cur || !root.offsetParent) return;
      if (L.fetching) { L.pending = true; return; }
      L.fetching = true;
      const id = L.cur.meta.id, span = L.view.b - L.view.a;
      const a = Math.max(0, Math.floor(L.view.a - span)), b = Math.min(L.cur.nsamples, Math.ceil(L.view.b + span));
      const px = Math.max(10, Math.min(4000, Math.round(plotW() * (b - a) / span)));
      try {
        const d = await api("GET", `/view/${encodeURIComponent(id)}?a=${a}&b=${b}&px=${px}`);
        if (ovOn()) await fetchOverlay(a, b, px);
        if (L.cur && L.cur.meta.id === id) { L.data = d; draw(); }
      } catch (e) { /* keep the last picture */ }
      L.fetching = false;
      if (L.pending) { L.pending = false; fetchView(); }
    }
    function niceStep(span) {
      const raw = span / 8, p = Math.pow(10, Math.floor(Math.log10(raw)));
      for (const m of [1, 2, 5, 10]) if (m * p >= raw) return m * p;
      return 10 * p;
    }
    function draw() {
      if (!root.offsetParent) return;
      const {w, h} = size(), G = gut();
      ctx.clearRect(0, 0, w, h);
      if (!L.cur) return;
      const sr = L.cur.samplerate, rows = rowsShown(), small = BOX ? 14 : 12;
      const rowH = Math.max(16, Math.min(70, (h - AXIS - 6) / Math.max(rows.length, 1)));
      ctx.font = `${small}px 'Share Tech Mono', monospace`;
      const tA = L.view.a / sr, tB = L.view.b / sr, step = niceStep(tB - tA);
      ctx.strokeStyle = "rgba(61,30,107,.7)"; ctx.fillStyle = "#9080b0"; ctx.lineWidth = 1;
      for (let t = Math.ceil(tA / step) * step; t <= tB; t += step) {
        const x = Math.round(xOf(t * sr)) + .5;
        ctx.beginPath(); ctx.moveTo(x, AXIS - 6); ctx.lineTo(x, h); ctx.stroke();
        ctx.fillText(fmtT(t), x + 3, small + 3);
      }
      // a check's failures (red) and slow ones (amber) as markers on its start channel's row
      const marks = [];
      (L.cur.checks || []).forEach((c, ci) => {
        const chk = (L.cur.meta.checks || [])[ci];
        if (!chk) return;
        const on = c.a_ch || chk.a;
        (c.fails || []).forEach(s => marks.push([on, s, "#ff4d6d"]));
        (c.warns || []).forEach(s => marks.push([on, s, "#ffb74d"]));
      });
      rows.forEach((ch, i) => {
        const y0 = AXIS + i * rowH, hi = y0 + 6, lo = y0 + rowH - 6;
        const ci = CH.indexOf(ch), col = COLORS[ci >= 0 ? ci : i % 8];
        const nm = (L.names[ch] || "").trim();
        ctx.fillStyle = col;
        if (rowH < 36) {
          ctx.font = `600 ${small}px 'Chakra Petch', sans-serif`;
          ctx.fillText(nm ? nm + " " + lab(ch) : lab(ch), 8, y0 + rowH / 2 + 5, G - 12);
        } else {
          ctx.font = `600 ${small + 2}px 'Chakra Petch', sans-serif`;
          ctx.fillText(nm || lab(ch), 8, y0 + rowH / 2 + 1, G - 12);
          ctx.fillStyle = "#9080b0"; ctx.font = `${small - 1}px 'Share Tech Mono', monospace`;
          ctx.fillText(lab(ch), 8, y0 + rowH / 2 + small + 2);
        }
        ctx.strokeStyle = "rgba(61,30,107,.5)";
        ctx.beginPath(); ctx.moveTo(G, y0 + rowH - .5); ctx.lineTo(w, y0 + rowH - .5); ctx.stroke();
        const d = L.data && L.data.ch[ch];
        if (!d) return;
        ctx.save(); ctx.beginPath(); ctx.rect(G, y0, w - G, rowH); ctx.clip();
        const yl = v => (v ? hi : lo);
        const od = ovOn() && L.ovData && L.ov.map[ch] && L.ovData.ch[L.ov.map[ch]];
        if (od) {                                              // the known-good capture, faint, under this one
          ctx.strokeStyle = "#9080b0"; ctx.fillStyle = "#9080b0"; ctx.lineWidth = BOX ? 3 : 2.5; ctx.globalAlpha = .55;
          ctx.beginPath();
          if (od.edges) {
            let lvl = od.start;
            ctx.moveTo(Math.max(G, xOf(fromRef(L.ovData.a))), yl(lvl));
            for (const e of od.edges) {
              const xe = xOf(fromRef(e));
              if (xe < G) { lvl ^= 1; ctx.moveTo(G, yl(lvl)); continue; }
              if (xe > w) break;
              ctx.lineTo(xe, yl(lvl)); lvl ^= 1; ctx.lineTo(xe, yl(lvl));
            }
            ctx.lineTo(Math.min(w, xOf(fromRef(L.ovData.b))), yl(lvl));
          } else {
            const span = (L.ovData.b - L.ovData.a) / L.ovData.px;
            for (let k = 0; k < od.counts.length; k++) {
              const x1 = xOf(fromRef(L.ovData.a + k * span)), x2 = xOf(fromRef(L.ovData.a + (k + 1) * span));
              if (x2 < G || x1 > w) continue;
              if (od.counts[k] > 0) ctx.fillRect(x1, hi, Math.max(1, x2 - x1), lo - hi);
              else { ctx.moveTo(x1, yl(od.levels[k])); ctx.lineTo(x2, yl(od.levels[k])); }
            }
          }
          ctx.stroke(); ctx.globalAlpha = 1;
        }
        ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1.6;
        if (d.edges) {
          let lvl = d.start;
          ctx.beginPath();
          ctx.moveTo(Math.max(G, xOf(L.data.a)), yl(lvl));      // the fetched window may start left of the screen
          for (const e of d.edges) {
            const xe = xOf(e);
            if (xe < G) { lvl ^= 1; ctx.moveTo(G, yl(lvl)); continue; }
            if (xe > w) break;
            ctx.lineTo(xe, yl(lvl)); lvl ^= 1; ctx.lineTo(xe, yl(lvl));
          }
          ctx.lineTo(Math.min(w, xOf(L.data.b)), yl(lvl));
          ctx.stroke();
        } else {
          const span = (L.data.b - L.data.a) / L.data.px;
          ctx.beginPath();
          for (let k = 0; k < d.counts.length; k++) {
            const x1 = xOf(L.data.a + k * span), x2 = xOf(L.data.a + (k + 1) * span);
            if (x2 < G || x1 > w) continue;
            if (d.counts[k] > 0) {      // edges closer together than a pixel: a filled block
              ctx.globalAlpha = .55; ctx.fillRect(x1, hi, Math.max(1, x2 - x1), lo - hi); ctx.globalAlpha = 1;
            } else {
              ctx.moveTo(x1, yl(d.levels[k])); ctx.lineTo(x2, yl(d.levels[k]));
            }
          }
          ctx.stroke();
        }
        for (const [mch, s, mc] of marks) {
          if (mch !== ch) continue;
          const x = xOf(s);
          if (x < G || x > w) continue;
          ctx.fillStyle = mc;
          ctx.beginPath(); ctx.moveTo(x - 5, y0 + 1); ctx.lineTo(x + 5, y0 + 1); ctx.lineTo(x, y0 + 9); ctx.fill();
        }
        ctx.restore();
      });
      ctx.font = `${small}px 'Share Tech Mono', monospace`;
      if (L.cur.trigger_at != null) {                          // TRIGGER (v3): where the edge it waited for is
        const x = Math.round(xOf(L.cur.trigger_at)) + .5;
        if (x >= G && x <= w) {
          ctx.strokeStyle = "#ffb74d"; ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.moveTo(x, AXIS - 6); ctx.lineTo(x, h); ctx.stroke();
          ctx.fillStyle = "#ffb74d"; ctx.fillText("T", x + 3, AXIS + 2 * small);
        }
      }
      L.cursors.forEach((s, i) => {
        const x = Math.round(xOf(s)) + .5;
        if (x < G || x > w) return;
        ctx.strokeStyle = i ? "#ff2e9f" : "#7dfaff"; ctx.lineWidth = 1; ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(x, AXIS - 6); ctx.lineTo(x, h); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = ctx.strokeStyle; ctx.fillText(i ? "B" : "A", x + 3, AXIS + small - 2);
      });
    }
    function readout() {
      ro.classList.toggle("hide", !L.cur);
      if (!L.cur) return;
      const sr = L.cur.samplerate, c = L.cursors;
      clear(ro);
      ro.appendChild(document.createTextNode("view " + fmtT((L.view.b - L.view.a) / sr)));
      if (L.cur.trigger_s != null) {
        const tb = el("b", "warn", "T " + fmtT(L.cur.trigger_s));
        tb.title = "The trigger's edge, worked out from the file: sigrok doesn't record where it fired";
        add(ro, document.createTextNode(" · "), tb);
      }
      if (c.length) add(ro, document.createTextNode(" · "), el("b", "cy", "A " + fmtT(c[0] / sr)));
      if (c.length > 1) {
        const dt = Math.abs(c[1] - c[0]) / sr;
        add(ro, document.createTextNode(" · "), el("b", "lg-b", "B " + fmtT(c[1] / sr)),
            document.createTextNode(` · Δ ${fmtT(dt)}` + (dt > 0 ? ` · 1/Δ ${fmtHz(1 / dt)}` : "")));
      }
    }
    function paintTools() {
      tb.named.classList.toggle("on", L.namedOnly);
      for (const b of Object.values(tb)) b.disabled = !L.cur;
    }

    // a drag pans; a tap drops cursor A, then B, then A again
    let drag = null;
    const SLOP = BOX ? 10 : 5;
    cv.addEventListener("pointerdown", e => {
      if (!L.cur) return;
      cv.setPointerCapture(e.pointerId);
      drag = {x: e.clientX, a: L.view.a, b: L.view.b, moved: false};
    });
    cv.addEventListener("pointermove", e => {
      if (!drag) return;
      const dx = e.clientX - drag.x;
      if (Math.abs(dx) > SLOP) drag.moved = true;
      if (drag.moved) { const s = dx / plotW() * (drag.b - drag.a); setView(drag.a - s, drag.b - s); }
    });
    cv.addEventListener("pointerup", e => {
      if (drag && !drag.moved) {
        const x = e.clientX - cv.getBoundingClientRect().left;
        if (x > gut()) {
          L.cursors[L.next] = Math.round(sOf(x));
          L.next = L.cursors.length === 1 ? 1 : L.next ? 0 : 1;
          draw();
        }
      }
      drag = null; readout();
    });
    cv.addEventListener("pointercancel", () => { drag = null; });
    cv.addEventListener("wheel", e => {
      if (!L.cur) return;
      e.preventDefault();
      zoom(e.deltaY > 0 ? 1.25 : 0.8, sOf(e.clientX - cv.getBoundingClientRect().left));
      readout();
    }, {passive: false});
    window.addEventListener("resize", () => { draw(); fetchView(); L.sparks.forEach(f => f()); });
    document.addEventListener("keydown", e => {
      if (!root.offsetParent || !L.cur || (host.sheetOpen && host.sheetOpen())) return;
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
      if (e.key === "+" || e.key === "=") zoom(0.5); else if (e.key === "-") zoom(2);
      else if (e.key === "ArrowLeft") pan(-0.25); else if (e.key === "ArrowRight") pan(0.25);
      else if (e.key === "f") fit();
      else return;
      readout();
    });

    // ------------------------------------------------------------------------------------------- panes
    function renderPane() {
      for (const k in tabBtn) tabBtn[k].classList.toggle("on", k === L.pane);
      main.classList.toggle("lg-tall", L.pane === "readings" && !!L.cur);
      clear(pane);
      if (!L.cur) { pane.appendChild(el("div", "mut", "Open a capture to see its checks, measurements and decodes.")); return; }
      if (L.cur.truncated)
        add(pane, el("div", "warn", `A busy capture: the first ${L.cur.max_edges.toLocaleString("en-US")} edges are shown, ` +
                                    "measured and checked. The .sr file holds all of it (PulseView)."),
            nextBox((L.cur.next || {}).truncated));
      L.sparks = [];
      // no edges anywhere: nothing on the board moved, so CHECKS and READINGS give no verdicts (C6)
      if (L.cur.quiet) {
        pane.appendChild(el("div", "bad lg-quiet", "No edges on any channel: board off, or every hook off?"));
        if (L.pane === "checks" || L.pane === "readings") {
          add(pane, el("div", "mut", "No verdicts on a capture where nothing moved."), nextBox((L.cur.next || {}).quiet));
          return;
        }
      }
      ({checks: paneChecks, readings: paneReadings, measure: paneMeasure, decode: paneDecode, info: paneInfo,
        compare: paneCompare})[L.pane]();
    }
    // The capture's lines against what its signal expects (C6): "/WR should move but is stuck HIGH: hook off its leg?"
    function issuesBox() {
      const xs = L.cur.issues || [];
      if (!xs.length) return null;
      const box = el("div", "lg-issues");
      xs.forEach(x => add(box, el("div", "bad", x.text + (x.ch ? ` (${lab(x.ch)})` : "")), nextBox(x.next)));
      if (L.cur.expect_source_text) box.appendChild(el("div", "mut lg-src", "What each line should do: " + L.cur.expect_source_text));
      return box;
    }
    // The channels a check was judged on, from the server's binding of its signal names (C1): "/WR = CH1 (pin 19)".
    function mapLine(r) {
      const m = Object.entries(r.map || {});
      if (!m.length) return null;
      return el("div", "mut lg-map-used", "Judged on " + m.map(([sig, ch]) => {
        const pin = pinOf(sig);
        return `${sig} = ${lab(ch)}${pin != null ? " (pin " + pin + ")" : ""}`;
      }).join(" · "));
    }
    function paneChecks() {
      const c = L.cur, checks = c.checks || [];
      const gl = goodLine();
      if (gl) pane.appendChild(gl);
      const ib = issuesBox();
      if (ib) pane.appendChild(ib);
      if (!checks.length) {
        pane.appendChild(el("div", "mut", (c.readings || []).length ? "No timing checks for this signal: its values are under READINGS."
                                                                       : "No timing checks for this signal. Use the cursors, MEASURE and DECODE."));
        return;
      }
      checks.forEach((r, i) => {
        const def = (c.meta.checks || [])[i] || {}, box = el("div", "lg-chk");
        if (r.error) { add(box, el("div", "lg-name", r.name), el("div", "bad", r.error), nextBox(r.next)); pane.appendChild(box); return; }
        if (r.not_clipped) {
          const top = el("div", "lg-row");
          add(top, el("span", "lg-verdict warn", "NOT CLIPPED: " + r.not_clipped.join(", ")), el("span", "lg-name", r.name));
          add(box, top, el("div", "mut", def.why || ""),
              el("div", "warn", `No channel is named ${r.not_clipped.join(" or ")}.`), nextBox(r.next, "warn"), mapLine(r));
          pane.appendChild(box);
          return;
        }
        const judged = r.pass + r.warn + r.fail;
        let v, cls;
        if (!r.a_count) { v = "NOTHING TO CHECK"; cls = "warn"; }
        else if (r.fail) { v = `${r.fail} / ${judged} FAIL`; cls = "bad"; }
        else if (r.warn) { v = `${r.warn} / ${judged} SLOW`; cls = "warn"; }
        else { v = `${r.pass} / ${judged} PASS`; cls = "ok"; }
        const top = el("div", "lg-row");
        add(top, el("span", "lg-verdict " + cls, v), el("span", "lg-name", r.name));
        const lim = r.max_us != null ? `limit ${r.warn_us != null ? r.warn_us + " µs (slow) / " : ""}${r.max_us} µs` : "before the next one";
        const nums = el("div", "mut lg-nums",
                        [`${r.a_count} start edges`, lim, r.lat ? `took ${fmtT(r.lat.min)} · ${fmtT(r.lat.avg)} · ${fmtT(r.lat.max)} (min · avg · max)` : "",
                         r.incomplete ? `${r.incomplete} cut off by the end of the capture` : ""].filter(Boolean).join(" · "));
        add(box, top, el("div", "mut", def.why || ""), r.source_text ? el("div", "mut lg-src", "Limit: " + r.source_text) : null,
            r.note ? el("div", "warn", r.note) : null, nums,
            r.ungated ? el("div", "mut", `${r.ungated} isn't clipped, so every edge counts: its gate is optional.`) : null,
            mapLine(r), nextBox(r.next, cls === "ok" ? null : cls));
        const after = def.max_us != null ? def.max_us * 1.6e-6 : 100e-6;
        const nav = el("div", "btnrow");
        if (r.fails.length) {
          const go = dir => {
            const n = r.fails.length, cur = L.failNav[i] ?? -1, next = ((cur + dir) % n + n) % n;
            L.failNav[i] = next;
            jumpTo(r.fails[next], after * .3, after);
            pos.textContent = `FAIL ${next + 1} of ${n}`;
          };
          const pos = el("span", "mut", L.failNav[i] != null ? `FAIL ${L.failNav[i] + 1} of ${r.fails.length}` : `${r.fails.length} failed`);
          add(nav, btn("◀ FAIL", null, () => go(-1)), btn("FAIL ▶", null, () => go(1)), pos);
        }
        if (r.warns.length) nav.appendChild(btn("FIRST SLOW", null, () => jumpTo(r.warns[0], after * .3, after)));
        if (judged) nav.appendChild(btn("FIRST ONE", null, () => jumpTo(r.first_a, after * .3, after)));
        if (nav.childNodes.length) box.appendChild(nav);
        pane.appendChild(box);
      });
    }
    // READINGS (C2): each sample set's values, read at its reference edge. Per slot a sparkline on the set's full
    // scale (0 at the bottom), with ◀ ▶ through its readings; a tap on the line or a step jumps the waveform there with
    // cursor A on the sample read. Per bit, how often it was 0 and 1.
    function paneReadings() {
      const c = L.cur, sets = c.readings || [];
      const ib = issuesBox();
      if (ib) pane.appendChild(ib);
      if (!sets.length) {
        pane.appendChild(el("div", "mut", "This signal reads no values. A preset with a readings section (the ADC0844 ones) does."));
        return;
      }
      sets.forEach((r, si) => {
        const box = el("div", "lg-chk lg-rd");
        const top = el("div", "lg-row");
        add(top, el("span", "lg-name", r.name || "readings"), ...(r.flags || []).map(f => el("span", "badge bad lg-flag", f)));
        add(box, top, r.error ? null : nextBox(r.next, (r.flags || []).length ? "bad" : "warn"));
        const why = r.why ? el("div", "mut lg-why", r.why + (r.source_text ? " Source: " + r.source_text + "." : "")) : null;
        const edge = {rise: "rise", fall: "fall", any: "edge"}[r.edge] || r.edge;
        const refTxt = r.ref_ch ? `${r.ref} (${lab(r.ref_ch)})` : r.ref;
        if (r.error) {
          add(box, el("div", "mut lg-nums", `read at each ${refTxt} ${edge}, ${r.at} it`), el("div", "bad", r.error));
          if ((r.not_clipped || []).length)
            box.appendChild(el("div", "warn", `Clip ${r.not_clipped.join(", ")} and name its channel in the CLIP MAP. ` +
                                              "Nothing is read without a reference edge."));
          if ((r.ambiguous || []).length)
            box.appendChild(el("div", "warn", `Two channels carry the name ${r.ambiguous.join(", ")}: rename one.`));
          add(box, why);
          pane.appendChild(box);
          return;
        }
        const nums = [`${r.n.toLocaleString("en-US")} readings at each ${refTxt} ${edge}, ${r.at} it`];
        if (r.slotted) nums.push(`${r.bursts} bursts of ${r.slots.length}`);
        if (r.slotted && r.dropped) nums.push(`${r.dropped} at the capture's ends left out`);   // one series keeps them all
        box.appendChild(el("div", "mut lg-nums", nums.join(" · ")));
        if (r.partial) {
          const ms = r.missing.map(b => b.signal);
          box.appendChild(el("div", "warn", `${ms.join(", ")} ${ms.length > 1 ? "aren't" : "isn't"} clipped: each value may be ` +
                                            `up to ${r.missing_weight} higher.`));
        }
        if (r.capped) box.appendChild(el("div", "warn", `The first ${r.n.toLocaleString("en-US")} readings only.`));
        if (r.slot_note) box.appendChild(el("div", "mut", r.slot_note));
        r.slots.forEach((sl, k) => box.appendChild(slotRow(r, sl, si + ":" + k)));
        add(box, bitsTable(r), why);
        pane.appendChild(box);
      });
      requestAnimationFrame(() => L.sparks.forEach(f => f()));
    }
    function slotRow(r, sl, key) {
      const row = el("div", "lg-slot");
      const head = el("div", "lg-slothead");
      const full = r.full || Math.max(1, sl.max);
      add(head, el("b", null, sl.name),
          el("div", "mut", sl.n ? `${sl.n} · ${sl.min}–${sl.max} · spread ${sl.spread}` : "no readings"),
          sl.step > 1 ? el("div", "mut", `every ${sl.step}th drawn`) : null);
      const cvw = el("div", "lg-spark"), sc = el("canvas");
      cvw.appendChild(sc);
      const pos = el("div", "mut lg-rdpos");
      const nav = el("div", "btnrow lg-rdnav");
      const prev = btn("◀", null, () => pick((L.rdAt[key] ?? 0) - 1)), next = btn("▶", null, () => pick((L.rdAt[key] ?? -1) + 1));
      prev.setAttribute("aria-label", sl.name + ": the reading before"); next.setAttribute("aria-label", sl.name + ": the next reading");
      prev.disabled = next.disabled = !sl.series.length;
      add(nav, prev, next);
      head.appendChild(pos);
      add(row, head, cvw, nav);
      // the data a reading takes lies before its edge when read "before": show more of that side
      const wb = (r.at === "before" ? 120 : 40) * 1e-6, wa = (r.at === "before" ? 40 : 120) * 1e-6;
      function pick(i) {
        if (!sl.series.length) return;
        i = Math.max(0, Math.min(sl.series.length - 1, i));
        L.rdAt[key] = i;
        jumpTo(sl.at[i], wb, wa);
        paint();
      }
      function paint() {
        const i = L.rdAt[key];
        pos.textContent = i != null ? `#${i * sl.step + 1} of ${sl.n}: ${sl.series[i]}` : "tap the line";
        drawSpark();
      }
      function drawSpark() {
        if (!sc.isConnected) return;
        const b = sc.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
        if (!b.width) return;
        sc.width = Math.round(b.width * dpr); sc.height = Math.round(b.height * dpr);
        const g = sc.getContext("2d");
        g.setTransform(dpr, 0, 0, dpr, 0, 0);
        g.clearRect(0, 0, b.width, b.height);
        const pad = 6, w = b.width - 2 * pad, h = b.height - 2 * pad, v = sl.series, n = v.length;
        const x = i => pad + (n > 1 ? i / (n - 1) : .5) * w, y = val => pad + h - (val / full) * h;
        g.strokeStyle = "rgba(61,30,107,.9)"; g.lineWidth = 1;          // full scale: the top and bottom
        g.beginPath(); g.moveTo(pad, pad + .5); g.lineTo(pad + w, pad + .5); g.moveTo(pad, pad + h - .5); g.lineTo(pad + w, pad + h - .5); g.stroke();
        if (!n) return;
        g.strokeStyle = "#7dfaff"; g.lineWidth = 1.6;
        g.beginPath();
        v.forEach((val, i) => (i ? g.lineTo(x(i), y(val)) : g.moveTo(x(i), y(val))));
        if (n === 1) g.lineTo(x(0) + 1, y(v[0]));
        g.stroke();
        const i = L.rdAt[key];
        if (i != null) {
          g.fillStyle = "#ff2e9f";
          g.beginPath(); g.arc(x(i), y(v[i]), 4, 0, 2 * Math.PI); g.fill();
        }
      }
      sc.addEventListener("click", e => {
        const b = sc.getBoundingClientRect(), n = sl.series.length;
        if (!n) return;
        pick(Math.round((e.clientX - b.left - 6) / Math.max(1, b.width - 12) * (n - 1)));
      });
      L.sparks.push(drawSpark);
      paint();
      return row;
    }
    function bitsTable(r) {
      const t = el("table", "t lg-meas lg-bits"), hr = el("tr");
      for (const h of ["BIT", "CH", "WEIGHT", "0s", "1s", ""]) hr.appendChild(el("th", null, h));
      t.appendChild(hr);
      r.bits.forEach(b => {
        const tr = el("tr"), ch = el("td", null, lab(b.ch));
        ch.style.color = COLORS[Math.max(0, CH.indexOf(b.ch))];
        add(tr, el("td", null, b.signal), ch, el("td", null, String(b.weight)), el("td", null, String(b.n0)),
            el("td", null, String(b.n1)), b.stuck != null ? el("td", "bad", "STUCK " + b.stuck) : el("td", null, ""));
        t.appendChild(tr);
      });
      r.missing.forEach(b => {
        const tr = el("tr");
        add(tr, el("td", null, b.signal), el("td", "mut", "—"), el("td", null, String(b.weight)), el("td", "mut", "—"),
            el("td", "mut", "—"), el("td", "warn", "NOT CLIPPED"));
        t.appendChild(tr);
      });
      const wrap = el("div", "lg-tablewrap");
      wrap.appendChild(t);
      return wrap;
    }
    function paneMeasure() {
      const c = L.cur, t = el("table", "t lg-meas");
      pane.appendChild(el("div", "mut", `${fmtRate(c.samplerate)} · ${(c.nsamples / 1e6).toFixed(2)} M samples · ${fmtT(c.duration_s)}. ` +
                                        "Widths are min · avg · max."));
      const hr = el("tr");
      for (const h of ["CH", "NAME", "EDGES", "RISES/S", "AVG FREQ", "HIGH", "LOW"]) hr.appendChild(el("th", null, h));
      t.appendChild(hr);
      const w3 = s => s ? `${fmtT(s.min)} · ${fmtT(s.avg)} · ${fmtT(s.max)}` : "—";
      c.order.forEach(ch => {
        const m = c.measure[ch], tr = el("tr"), name = el("td", null, zeroBased() ? lab(ch) : `${lab(ch)} · ${ch}`);
        name.style.color = COLORS[Math.max(0, CH.indexOf(ch))];
        add(tr, name, el("td", null, (L.names[ch] || "").trim()),
            m.edges === 0 ? el("td", "warn", `stuck ${m.init ? "HIGH" : "LOW"}`) : el("td", null, String(m.edges)),
            el("td", null, m.rate_per_s ? trim(m.rate_per_s) + " /s" : "—"), el("td", null, fmtHz(m.freq)),
            el("td", null, w3(m.high)), el("td", null, w3(m.low)));
        t.appendChild(tr);
        if (m.partial) { const pr = el("tr"), td = el("td", "warn", `${lab(ch)}: widths from its first 2 M edges`); td.colSpan = 7; pr.appendChild(td); t.appendChild(pr); }
      });
      const wrap = el("div", "lg-tablewrap");
      wrap.appendChild(t);
      pane.appendChild(wrap);
      paneGlitches();
    }
    // SHORT PULSES (LOGIC v4b, P3): every pulse on one line shorter than a width, from the whole file (no edge cap).
    // There's no default width: what counts as short depends on the signal, so it is picked or typed.
    function paneGlitches() {
      const c = L.cur, one = 1 / c.samplerate, g = L.gl && L.gl.for === c.meta.id ? L.gl : null;
      pane.appendChild(el("h3", null, "SHORT PULSES"));
      const row = el("div", "btnrow lg-row");
      const ch = (g && g.ch) || L.glCh, w = (g && g.w) || L.glW;
      add(row, btn(ch ? `LINE: ${(L.names[ch] || "").trim() || lab(ch)}` : "PICK A LINE", null, async () => {
        const k = await host.choose("Which line?", "Every pulse on it shorter than the width is listed.",
                                    c.order.map(x => [x, `${lab(x)} ${(L.names[x] || "").trim()}`, x === ch]));
        if (k != null) { L.glCh = k; L.gl = null; renderPane(); }
      }), btn(w ? `SHORTER THAN ${fmtT(w)}` : "PICK A WIDTH", null, pickWidth),
      btn("FIND", "primary", findGlitches));
      row.lastChild.disabled = !ch || !w;
      pane.appendChild(row);
      pane.appendChild(el("div", "mut lg-sub", `One sample here is ${fmtT(one)}. A pulse one sample wide may be noise; anything ` +
                                               "shorter than a sample isn't seen at all. To see those, use a scope."));
      if (!g) return;
      if (g.busy) { pane.appendChild(el("div", "mut", "Reading the whole file…")); return; }
      if (g.error) { pane.appendChild(el("div", "bad", g.error)); return; }
      const r = g.res;
      pane.appendChild(el("div", r.found ? "warn" : "ok", r.found ? `${r.found} pulse${r.found === 1 ? "" : "s"} shorter than ${fmtT(r.under_s)}` +
                                                        (r.one_sample ? `, ${r.one_sample} of them one sample wide` : "")
                                                      : `No pulse shorter than ${fmtT(r.under_s)} on this line.`));
      if (r.capped) pane.appendChild(el("div", "mut", `The first ${r.listed.length} are listed.`));
      const list = el("div", "lg-list");
      for (const p of r.listed) {
        const b = btn(`${fmtT(p.at / r.samplerate)} · ${p.level ? "HIGH" : "LOW"} for ${fmtT(p.width / r.samplerate)}` +
                      (p.width === 1 ? " (1 sample)" : ""), "lg-wide", () => jumpTo(p.at, 20 * p.width / r.samplerate + 2e-6,
                                                                               20 * p.width / r.samplerate + 2e-6));
        list.appendChild(b);
      }
      pane.appendChild(list);
    }
    async function pickWidth() {
      const c = L.cur, one = 1 / c.samplerate;
      const opts = [2, 5, 10, 50].map(n => n * one).concat([1e-6, 10e-6, 100e-6, 1e-3]).filter((v, i, a) => a.indexOf(v) === i)
        .sort((a, b) => a - b).map(v => [String(v), fmtT(v) + (Math.abs(v / one - Math.round(v / one)) < 1e-9 ? ` (${Math.round(v / one)} samples)` : ""), v === L.glW]);
      const k = await host.choose("Shorter than", "Pick a width, or TYPE one.", opts.concat([["type", "TYPE A WIDTH (ns)", false]]));
      if (k == null) return;
      if (k === "type") {
        const v = await host.keypad({title: "Width in nanoseconds (1 µs = 1000)", max: 12, value: ""});
        const ns = parseFloat(v);
        if (!(ns > 0)) return;
        L.glW = ns / 1e9;
      } else L.glW = +k;
      L.gl = null; renderPane();
    }
    async function findGlitches() {
      const c = L.cur, id = c.meta.id, ch = L.glCh, w = L.glW;
      L.gl = {for: id, ch, w, busy: true}; renderPane();
      try {
        const r = await api("GET", `/glitches/${encodeURIComponent(id)}?ch=${ch}&under_ns=${Math.round(w * 1e9 * 1000) / 1000}`);
        L.gl = {for: id, ch, w, res: r};
      } catch (e) { L.gl = {for: id, ch, w, error: msg(e)}; }
      if (L.cur && L.cur.meta.id === id && L.pane === "measure") renderPane();
    }
    // DECODE: sigrok's protocol decoders. The spec comes from the signal's preset or is picked; the lines are read here,
    // and ◀ ▶ step the waveform through them (a line can be tapped too).
    function paneDecode() {
      const row = el("div", "btnrow lg-row");
      add(row, btn(L.spec ? "DECODER: " + L.spec : "PICK A DECODER", "lg-spec", pickSpec),
          btn("BITS", L.bits ? "on" : null, () => { L.bits = !L.bits; renderPane(); }),
          btn("DECODE", "primary", runDecode));
      pane.appendChild(row);
      if (!zeroBased()) pane.appendChild(el("div", "mut lg-sub", "A decoder spec names sigrok's ids: D0 is CH1, D1 is CH2, up to D7 = CH8."));
      const d = L.dec;
      if (!d) return;
      if (d.error) { pane.appendChild(el("div", "bad", d.error)); return; }
      if (d.busy) { pane.appendChild(el("div", "mut", "decoding…")); return; }
      if (!d.lines.length) {
        pane.appendChild(el("div", "mut", "Nothing decoded: check the channels in the spec (D0, D1…) against the clip map" +
                                          (zeroBased() ? "." : " (D0 is CH1).")));
        return;
      }
      const nav = el("div", "btnrow lg-row"), pos = el("span", "mut");
      const go = k => { L.decAt = Math.max(0, Math.min(d.lines.length - 1, k)); jumpLine(d.lines[L.decAt]); paint(); };
      add(nav, btn("◀ LINE", null, () => go(L.decAt - 1)), btn("LINE ▶", null, () => go(L.decAt + 1)), pos);
      pane.appendChild(nav);
      const list = el("div", "lg-dec");
      d.lines.forEach((l, i) => {
        const r = el("div", "lg-line");
        add(r, el("span", "mut", l.t != null ? fmtT(l.t) : ""), document.createTextNode(l.text));
        r.addEventListener("click", () => go(i));
        list.appendChild(r);
      });
      pane.appendChild(list);
      if (d.truncated) pane.appendChild(el("div", "warn", "The first 5000 lines only."));
      function paint() {
        pos.textContent = L.decAt >= 0 ? `${L.decAt + 1} of ${d.lines.length}` : `${d.lines.length} lines`;
        [...list.children].forEach((r, i) => r.classList.toggle("on", i === L.decAt));
        const on = list.children[L.decAt];
        if (on) on.scrollIntoView({block: "nearest"});
      }
      paint();
    }
    function jumpLine(l) {
      if (l.a == null) return;
      const w = Math.max(l.b - l.a, 40);
      setView(l.a - w * 2, l.b + w * 6);
      L.cursors = [l.a, l.b]; L.next = 0; draw(); readout();
    }
    async function pickSpec() {
      const specs = [];
      for (const p of Object.values(L.presets || {})) if (p.decoder && !specs.includes(p.decoder)) specs.push(p.decoder);
      const opts = specs.map(s => [s, s, s === L.spec]);
      opts.push(["\u0000type", "TYPE ONE"]);
      const k = await host.choose("Which decoder?", "sigrok's decoder and the channels it reads, e.g. i2c:scl=D1:sda=D0", opts);
      if (k == null) return;
      if (k === "\u0000type") {
        const v = await host.keypad({title: "Decoder spec, e.g. uart:rx=D0:baudrate=9600", max: 200, value: L.spec});
        if (v == null) return;
        L.spec = v.trim();
      } else L.spec = k;
      L.dec = null; renderPane();
    }
    async function runDecode() {
      if (!L.cur || !L.spec) return;
      const id = L.cur.meta.id;
      L.dec = {busy: true}; L.decAt = -1; renderPane();
      try {
        const d = await api("POST", "/decode/" + encodeURIComponent(id), {spec: L.spec, bits: L.bits});
        if (!L.cur || L.cur.meta.id !== id) return;
        L.dec = d;
      } catch (e) { L.dec = {error: msg(e)}; }
      if (L.pane === "decode") renderPane();
    }
    function paneInfo() {
      const m = L.cur.meta;
      const kv = [["id", m.id], ["created", m.created ? `${m.created} (${m.clock || "host"} clock)` : ""], ["label", m.label],
        ["machine", m.machine || "unassigned"], ["signal", (presetOf(m.preset) || {}).name || m.preset], ["rate", fmtRate(m.samplerate)],
        ["samples", L.cur.nsamples.toLocaleString("en-US") + (m.samples_requested ? " of " + m.samples_requested.toLocaleString("en-US") + " asked for" : "")],
        ["length", fmtT(L.cur.duration_s)], ["from", m.source], ["device", m.device], ["command", m.command],
        ["took", m.took_s != null ? m.took_s + " s" : ""], ["notes", m.notes],
        ["sweep", m.sweep ? "yes: the inputs moved while it captured" : ""],
        ["known good", m.reference ? "yes: COMPARE measures other captures against this one" : ""],
        ["trigger", m.trigger ? `${m.trigger.signal || lab(m.trigger.ch)} ${m.trigger.edge === "rise" ? "rising" : "falling"}, ` +
                    `${m.trigger.pre} % before it, waited up to ${m.trigger.wait_s} s` +
                    (L.cur.trigger_s != null ? ` · T at ${fmtT(L.cur.trigger_s)}, worked out from the file (sigrok doesn't record where it fired)`
                                               : " · the edge not found in the file") : ""],
        ["archive", (() => { const r = L.caps.find(x => x.id === m.id); return r && r.archived != null ? (r.archived ? "on the archive" : "not on the archive yet") : ""; })()],
        ["clip check", m.clipcheck ? `${ago(m.clipcheck.age_s || 0)} before it: ` +
          ((m.clipcheck.issues || []).length ? m.clipcheck.issues.join(" · ") : "every line as the signal expects") : ""],
        ["sigrok", m.sigrok_cli],
        ["sigrok said", m.sigrok_stderr]].filter(([, v]) => v !== undefined && v !== null && v !== "");
      if (m.short) add(pane, el("div", "warn", "SHORT: " + m.short), nextBox((L.cur.next || {}).short, "warn"));
      const g = el("div", "lg-kv");
      for (const [k, v] of kv) add(g, el("div", "mut", k), el("div", null, String(v)));
      pane.appendChild(g);
      const acts = el("div", "btnrow lg-row");
      const lock = b => { b.disabled = busy(); return b; };
      add(acts,
          lock(btn("LABEL", null, async () => {
            const v = await host.keypad({title: "Label", max: 80, value: m.label || ""});
            if (v != null) edit({label: v.trim()});
          })),
          lock(btn("NOTES", null, async () => {
            const v = await host.keypad({title: "Notes", max: 500, value: m.notes || ""});
            if (v != null) edit({notes: v});
          })),
          lock(btn("FILE UNDER", null, async () => {
            const p = await host.pickMachine("File this capture under which machine?", true);
            if (p) edit({machine: p.slug || "unassigned"});
          })),
          lock(sweepBtn(!!m.sweep, () => edit({sweep: !m.sweep}))),
          lock(goodBtn(!!m.reference, () => edit({reference: !m.reference}))),
          btn("COMPARE", null, openCompare),
          host.record ? btn("RECORD", null, () => host.record(m.id)) : null);
      pane.appendChild(acts);
      if (!BOX) {                                  // the kiosk has no way back from a download
        // EXPORT (v4a B1): the same capture in three files, each named for what opens it. VCD and CSV carry the
        // signal names and the capture's UTC time; the .sr is sigrok's own file, as captured.
        pane.appendChild(el("h3", null, "EXPORT"));
        const ex = el("div", "btnrow lg-row");
        for (const [ext, words] of [["sr", ".sr for PulseView"], ["vcd", ".vcd for GTKWave or PulseView"],
                                    ["csv", ".csv for a spreadsheet or a script"]]) {
          const a = el("a", "btnlink", words);
          a.href = "/logic/" + encodeURIComponent(m.id) + "." + ext;
          a.setAttribute("download", m.id + "." + ext);
          ex.appendChild(a);
        }
        pane.appendChild(ex);
      }
    }

    // ------------------------------------------------------------------------------------------- the host's side
    async function open() {
      paintTools();
      try {
        const [st, pr] = await Promise.all([api("GET", "/status"), L.presets ? null : api("GET", "/presets")]);
        if (pr) {
          L.presets = pr;
          L.st = st;
          if (!L.preset) applyPreset(Object.keys(pr)[0]);
        }
        onStatus(st);
      } catch (e) {
        L.st = L.st || null;
        host.toast(msg(e), "bad", 6000);
      }
      renderMap(); renderCaps(); renderPane();
      loadCaps();
      draw();
      if (L.cur) fetchView();
    }
    function event(st) { onStatus(st); }
    // while the tab is open: sysfs changes (the analyzer plugged in or out) send no event, so the host asks every few s
    function refresh() { if (!L.job) api("GET", "/status").then(onStatus).catch(() => {}); }
    function machineChanged() { if (!L.for) { renderCapture(); loadCaps(); } }

    renderStatus(); renderCapture(); renderMap(); renderCaps(); renderPane(); paintTools();
    return {open, event, refresh, machineChanged, openCap, state: L};
  }

  window.GLogic = {mount, fmtT, fmtHz, CH, COLORS, NONE};
})();

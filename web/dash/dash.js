/* Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE. */
/* GATBOX dashboard (M5): the 7" kiosk's main screen, also usable on a phone.
 * Live data comes from gatbox-web's SSE stream (/api/rail/live); everything else from the JSON API. No framework,
 * no CDN, no browser storage (hard rule 10): state lives in this page's memory, so a reload starts clean (and may
 * show a latched over-voltage alarm again, which is fine). No simulated data anywhere: an empty panel says why. */
(function () {
  "use strict";
  const $ = s => document.querySelector(s);
  const BOX = document.documentElement.classList.contains("box");    // the 7" kiosk's own page (index.html)
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  };
  const add = (parent, ...kids) => { kids.forEach(k => k && parent.appendChild(k)); return parent; };
  const clear = e => { while (e.firstChild) e.removeChild(e.firstChild); return e; };
  const {si, hms, range} = window.GFormat;

  const WARN = {HOLD: ["HOLD", "the meter repeats one frozen reading"],
                REL: ["REL (Δ)", "readings are offsets, not the real value"],
                MAX: ["MAX/MIN", "the meter sends its max or min, not the live value"],
                MIN: ["MAX/MIN", "the meter sends its max or min, not the live value"]};
  const BASE = {VDC: "V", VAC: "V", VACDC: "V", DIODE: "V", ADC: "A", AAC: "A", OHM: "Ω", CAP: "F", HZ: "Hz",
                DUTY: "%", CONT: ""};
  const LIVE_S = 10;

  const S = {
    st: null, profiles: [], modes: {}, sys: null, dev: null, local: false, offset: 0,
    file: null, last: null, lastAt: 0, marks: [], pending: [], events: [],
    alarmShown: null, alarmAck: new Set(), leadWarn: false, view: "meter", connected: false, fileStart: null, endedAt: 0,
    folds: {},                                       // the 7"'s folded sections that are open (key -> true)
  };

  // --- API ---------------------------------------------------------------------------------
  async function api(method, path, body) {
    const opt = {method, headers: {}};
    if (method !== "GET") { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body || {}); }
    const r = await fetch(path, opt);
    let d = null;
    try { d = await r.json(); } catch (e) { /* not JSON */ }
    if (!r.ok) throw new Error((d && d.error) || ("HTTP " + r.status));
    return d;
  }
  function toast(text, cls, ms) {
    const t = $("#toast");
    t.textContent = text; t.className = cls || "";
    clearTimeout(toast.h); toast.h = setTimeout(() => t.classList.add("hide"), ms || 4000);
  }
  const fail = e => toast(String(e.message || e), "bad", 6000);

  // --- PRIVACY (the owner, 2026-12-11) ------------------------------------------------------------------------------
  // SYSTEM's switch for filming the screen. While it is on, every open page (the 7" and a phone alike) covers what would
  // give away a network or someone's data, and shows PRIVACY ON at the right end of the header. Covered: IP and MAC addresses, web and email
  // addresses, host names, Wi-Fi network names (this Pi's and the ones in range), drive serials, the names, text and
  // pictures inside a disk image (FILES), and people's names on records. Left as they are (her answer): the roster, the
  // machines, the hub names, every reading. gatbox-web keeps the switch (rule 10): index.html arrives with html.priv set.
  //
  // Text is swapped for DOTS, not blurred, because blurred short text can be read back; pictures are blurred. A value is
  // covered by where it is (PV_SEL: .pv, or a FILES name) or by what it looks like (pvRules), so one that turns up in a
  // message or a toast is caught too. The text comes back when the switch goes off. Printing prints what is on screen.
  const DOTS = "•••";
  const PV_SEL = [".pv", ".dk-files .dk-fn > b", ".dk-files .dk-path", ".dk-files .dk-cn", ".dk-files .dk-snip", ".dk-files .dk-text",
                  ".dk-files .dk-crumbs > button:nth-child(n+3)", "#viewer.vw-priv #vw-title"].join(", ");
  const PV = {on: document.documentElement.classList.contains("priv"), ssids: new Set(), ssidRe: null, mo: null};
  const txt = s => document.createTextNode(s);
  const pv = v => el("span", "pv", v == null ? "" : String(v));     // one private value inside a line of text
  // [regex, the value is group 2 after a prefix in group 1, a check on the match]. No lookbehind: an older phone's
  // Safari can't parse it, and a parse error would stop the whole dashboard.
  const PV_TLD = "com|net|org|io|dev|app|me|co|us|uk|de|ca|au|nz|info|xyz|cloud|tech|site|online|local|lan|home|internal|arpa";
  const PV_RULES = [
    [/\b(?:https?|wss?|ftp):\/\/[^\s"'<>]+/gi],
    [/\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b/g],
    [/\b(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?:\/\d{1,2})?\b/g],
    [/\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b/g],
    // IPv6: two colons or more, and "::", a hex letter or four colons, so a time (20:58:12) is never one
    [/(^|[^\w:.])([0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?:\/\d{1,3})?)(?![\w:.])/g, true,
     m => /[0-9a-f]/i.test(m) && (m.includes("::") || /[a-f]/i.test(m) || (m.match(/:/g) || []).length >= 4)],
    [new RegExp(`\\b[a-z0-9-]+(?:\\.[a-z0-9-]+)*\\.(?:${PV_TLD})\\b`, "gi")],
    [/(\bserial\s+)(\S*\d\S*)/gi, true],                         // a drive's "serial WD-WCC4…" in a record or a message
  ];
  function pvRanges(s) {
    const r = [];
    for (const [re, pre, ok] of PV.ssidRe ? PV_RULES.concat([[PV.ssidRe, true]]) : PV_RULES) {
      re.lastIndex = 0;
      for (let m; (m = re.exec(s));) {
        if (!m[0]) { re.lastIndex++; continue; }
        const v = pre ? m[2] : m[0], at = m.index + (pre ? m[1].length : 0);
        if (!ok || ok(v)) r.push([at, at + v.length]);
      }
    }
    r.sort((a, b) => a[0] - b[0]);
    const out = [];
    for (const x of r) { const l = out[out.length - 1]; if (l && x[0] <= l[1]) l[1] = Math.max(l[1], x[1]); else out.push(x); }
    return out;
  }
  // Swap E's content for DOTS, keeping what it held. Code that writes into a covered value (a header that redraws) puts
  // real text back, and the observer covers it again before the screen is drawn.
  function pvCover(e) {
    const kids = Array.from(e.childNodes);
    if (e._pvDot && kids.length === 1 && kids[0] === e._pvDot) return;
    const had = e._pvDot && kids.includes(e._pvDot) ? e._pvKids : [];
    e._pvKids = had.concat(kids.filter(n => n !== e._pvDot));
    e._pvDot = e._pvDot || txt(DOTS);
    e.replaceChildren(e._pvDot);
    e.classList.add("pv-on");
  }
  function pvUncover(e) {
    if (e._pvDot && e.childNodes.length === 1 && e.firstChild === e._pvDot) e.replaceChildren(...e._pvKids);
    e._pvKids = e._pvDot = null;
    e.classList.remove("pv-on");
  }
  function pvText(t) {
    const p = t.parentElement;
    if (!p || p.namespaceURI !== "http://www.w3.org/1999/xhtml" || p.closest("script, style, #h-priv")) return;
    const host = p.closest(PV_SEL);
    if (host) return pvCover(host);
    const s = t.nodeValue, rs = s ? pvRanges(s) : [];
    if (!rs.length) return;
    const f = document.createDocumentFragment();
    let at = 0;
    for (const [a, b] of rs) {
      if (a > at) f.appendChild(txt(s.slice(at, a)));
      const sp = pv(s.slice(a, b));
      f.appendChild(sp);
      pvCover(sp);
      at = b;
    }
    if (at < s.length) f.appendChild(txt(s.slice(at)));
    t.replaceWith(f);
  }
  function pvWalk(root) {
    if (root.nodeType === 3) return pvText(root);
    if (root.nodeType !== 1) return;
    const host = root.closest(PV_SEL);
    if (host) return pvCover(host);
    root.querySelectorAll(PV_SEL).forEach(pvCover);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), ts = [];
    for (let n; (n = w.nextNode());) ts.push(n);
    ts.forEach(pvText);
  }
  function pvSeen(recs) {
    for (const r of recs) {
      if (r.type === "characterData") pvText(r.target);
      else r.addedNodes.forEach(n => { if (n.isConnected) pvWalk(n); });
    }
  }
  function pvSet(on) {
    PV.on = !!on;
    document.documentElement.classList.toggle("priv", PV.on);
    if (PV.on) {
      pvWalk(document.body);
      if (!PV.mo) {
        PV.mo = new MutationObserver(pvSeen);
        PV.mo.observe(document.body, {childList: true, subtree: true, characterData: true});
      }
    } else {
      if (PV.mo) { PV.mo.disconnect(); PV.mo = null; }
      document.querySelectorAll(".pv-on").forEach(pvUncover);
    }
    const b = $("#sy-priv-on"), o = $("#sy-priv-off");
    if (b) { b.classList.toggle("on", PV.on); o.classList.toggle("on", !PV.on); }
  }
  // The Wi-Fi network names this page has seen. GATBOX is the box's own hotspot, its name printed everywhere.
  function pvSsids(names) {
    let added = false;
    for (const n of names) if (n && n.length >= 3 && n !== "GATBOX" && !PV.ssids.has(n)) { PV.ssids.add(n); added = true; }
    if (!added) return;
    const esc = [...PV.ssids].sort((a, b) => b.length - a.length).map(n => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    PV.ssidRe = new RegExp(`(^|[^\\w])(${esc.join("|")})(?![\\w])`, "g");
    if (PV.on) pvWalk(document.body);
  }

  // --- helpers ------------------------------------------------------------------------------
  const logging = () => !!S.file && S.last && (Date.now() - S.lastAt) / 1000 < LIVE_S;
  const prof = () => (S.st && S.st.profile) || {};
  const modeLabel = k => (S.modes[k] && S.modes[k].label) || k || "";
  const dialOf = k => (S.modes[k] && S.modes[k].dial) || k;
  const profBase = p => BASE[(p.modes || [])[0]] ?? "V";
  const dialOk = () => { const p = prof(); return !S.last ? null : (!(p.modes || []).length || p.modes.includes(S.last.mode)); };
  const fmtWin = (w, base) => w ? range(w[0], w[1], base) : "no window";
  function sourceText(src) {
    if (!src) return "";
    if (src.startsWith("machine:")) return "machine spec";
    if (src.startsWith("actual:")) return "this machine's actual";
    return {profile: "profile", user: "your value"}[src] || src;
  }
  function fileStart(name) {                  // rail_YYYYmmdd_HHMMSS[_N].csv -> epoch (Pi local time)
    const m = /^rail_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)(\d\d)/.exec(name || "");
    return m ? new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5], +m[6]).getTime() / 1000 : null;
  }
  function dur(s) {
    s = Math.max(0, Math.round(s));
    const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
    return h ? `${h}h ${String(m).padStart(2, "0")}m` : m ? `${m}m ${String(s % 60).padStart(2, "0")}s` : `${s}s`;
  }
  const chartSample = s => ({t: s.epoch, v: s.v, raw: s.raw, unit: s.unit, mode: s.mode, label: s.label || modeLabel(s.mode),
                             base: s.base ?? BASE[s.mode] ?? "", alarm: s.alarm});
  const rowSample = r => chartSample({epoch: r[0], raw: r[2], unit: r[3], v: r[4], mode: r[5], alarm: r[6]});

  // --- the live chart -----------------------------------------------------------------------
  const chart = new window.GChart($("#c-live"), {
    onView: v => $('[data-z="live"]').classList.toggle("on", v.follow),
  });
  document.querySelectorAll(".chart-ctl button").forEach(b => b.addEventListener("click", () => {
    const z = b.dataset.z;
    if (z === "in") chart.zoom(0.5); else if (z === "out") chart.zoom(2); else chart.live();
  }));
  function chartDecor() {
    const p = prof(), ok = dialOk();
    chart.setBand(ok !== false && p.window ? p.window : null);
    const a = S.st && S.st.alarm;
    chart.setLimit(a && a.applies && ok !== false ? (p.rail && p.rail.startsWith("-") ? -a.limit : a.limit) : null);
    chart.setMarks(S.marks.concat(S.pending).map(m => ({t: m.epoch, label: m.label || m.source, source: m.source})));
  }

  // --- the stream ---------------------------------------------------------------------------
  function connect() {
    const es = new EventSource("/api/rail/live?backlog=7200");
    const on = (k, f) => es.addEventListener(k, e => { try { f(JSON.parse(e.data)); } catch (x) { console.error(k, x); } });
    on("hello", onHello);
    on("backlog", b => { chart.setData(b.rows.map(rowSample)); $("#c-empty").classList.toggle("hide", b.rows.length > 0); });
    on("sample", onSample);
    on("session", onSession);
    on("alarm", onAlarm);
    on("mark", m => { if (m.pending) S.pending.push(m); else S.marks.push(m); chartDecor();
                      toast(`MARK ${hms(m.epoch, true)}${m.label ? " · " + m.label : ""}${m.pending ? " (goes into the next file)" : ""}`); });
    on("capture", c => {
      if (S.view === "disk" && K.list) loadChecklist(K.list.write);       // the checklist's 5 V line
      const to = c.machine === "unassigned" ? "unassigned (no machine set)"
               : c.machine === (S.st && S.st.machine) ? (S.st.machine_name || c.machine) : c.machine;
      toast(`SAVED ${c.label}: ${c.display} → ${to}`);
      loadSaved();
    });
    on("roster", r => {
      toast(r.action === "added" ? `ADDED ${r.name} · ID ${r.slug} · it's in PICK MACHINE and the label list`
                                 : `UPDATED ${r.name}`);
      if (S.view === "machine") loadMachine();
    });
    on("scan", onScan);
    on("dump", onDump);
    on("disk", onDisk);
    on("logic", onLogic);
    on("specs", x => { if (S.view === "library" && x.slug === mnSlug()) loadManuals(); });
    on("manuals", x => { if (S.view === "library" && x.slug === mnSlug()) loadManuals(); });
    on("library", () => { LB.data = null; if (S.view === "library") loadManuals(); });
    on("state", st => onState(st));
    on("privacy", p => pvSet(p.on));
    on("heartbeat", () => { S.connected = true; renderHeader(); });
    es.addEventListener("resync", () => { es.close(); setTimeout(connect, 300); });
    es.onopen = () => { S.connected = true; renderHeader(); };
    es.onerror = () => { S.connected = false; renderHeader(); };   // EventSource reconnects on its own
  }
  function onScan(s) {                        // gatbox-scand: a code from the EY-H2 (a mark has its own toast)
    if (s.action === "machine") toast(`SCANNED ${s.name}${s.new_file ? " · new file started" : ""}`);
    else if (s.action === "same-machine") toast(`SCANNED ${s.name} (already the machine)`);
    else if (s.action === "new") toast("SCANNED NEW FILE");
    else if (s.action === "unknown") toast(`UNKNOWN CODE: ${s.code}`, "warn", 8000);
    if (S.view === "devices") loadDevices();
  }
  function onHello(m) {
    S.connected = true;
    onState({profile: m.profile, alarm: {on: m.alarm.on, applies: m.alarm.applies, limit: m.alarm.limit},
             machine: m.machine, machine_name: m.machine_name, stopped: m.stopped, phase: m.phase, jobs: m.jobs}, true);
    S.file = m.session.file; S.fileStart = fileStart(S.file);
    S.marks = (m.session.marks || []).slice(); S.pending = (m.marks_pending || []).slice();
    S.events = m.alarm.events || [];
    if (m.logging && m.raw != null) {
      S.last = {epoch: m.epoch, raw: m.raw, unit: m.unit, v: m.value, ol: m.ol, display: m.display, mode: m.mode,
                label: m.mode_label, base: m.base, warn: m.warn, alarm: m.alarm.state, file: m.file};
      S.lastAt = Date.now() - (m.age_s || 0) * 1000;
    }
    const last = S.events.filter(e => e.kind === "alarm").pop();   // a reload may show a latched alarm again
    if (last && S.st.alarm.on) showAlarm(last);
    chartDecor(); renderMeter(); renderHeader();
  }
  function onSample(s) {
    if (s.file !== S.file) { S.file = s.file; S.fileStart = fileStart(s.file); }
    const modeChanged = !S.last || S.last.mode !== s.mode;
    S.last = s; S.lastAt = Date.now();
    chart.push(chartSample(s));
    if (modeChanged) chartDecor();
    $("#c-empty").classList.add("hide");
    const d = $("#h-dot"); d.classList.remove("pulse"); void d.offsetWidth; d.classList.add("pulse");
    renderMeter(); renderHeader();
  }
  function onSession(d) {
    if (d.file) {
      S.file = d.file; S.fileStart = fileStart(d.file); S.marks = d.marks || []; S.events = [];
      S.pending = S.pending.filter(p => !S.marks.some(m => Math.abs(m.epoch - p.epoch) < 0.01));
      chart.setData([]); $("#c-empty").textContent = "Waiting for readings…";
    } else {
      S.file = null; S.endedAt = Date.now();
      $("#c-empty").textContent = "Logging ended. The last session stays on the chart until the next one starts.";
    }
    chartDecor(); renderMeter(); renderHeader();
    if (S.view === "sessions") loadSessions();
  }
  function onState(st, quiet) {
    const was = prof();
    S.st = Object.assign({}, S.st || {}, st);
    const now = prof();
    // a current profile left: the red lead may still be in the A jack, which shorts the next rail through the meter
    if (!quiet && was.jack && !now.jack) S.leadWarn = true;
    if (now.jack) S.leadWarn = false;
    chartDecor(); renderMeter(); renderHeader(); renderNav();
    if (S.view === "machine") loadMachine();
    if (S.view === "dump" && D.st) renderDump();          // FOR <machine> and its chip list follow the machine
    if (S.view === "logic" && LG) LG.machineChanged();
    if (S.view === "library" && !M.slug && M.for !== (S.st.machine || null)) { M.for = S.st.machine || null; loadManuals(); }
    if (S.savedFor !== (S.st.machine || null)) loadSaved();
  }

  // SAVE READING's notes: the current machine's last three, on one line under the reading
  const savedText = k => /inf/i.test(k.value) ? "OL" : `${k.value} ${k.unit}`;
  async function loadSaved() {
    const slug = (S.st && S.st.machine) || null;
    S.savedFor = slug;
    let d;
    try { d = await api("GET", "/api/captures" + (slug ? "?machine=" + encodeURIComponent(slug) : "")); } catch (e) { return; }
    if (S.savedFor !== slug) return;                // the machine changed while this was on its way
    const L = d.captures.slice(-3).reverse(), box = clear($("#m-saved"));
    box.classList.toggle("hide", !L.length);
    if (!L.length) return;
    box.appendChild(document.createTextNode("SAVED: "));
    L.forEach((k, i) => add(box, document.createTextNode(i ? " · " : ""), el("b", null, k.label), document.createTextNode(" " + savedText(k))));
  }

  // --- over-voltage -------------------------------------------------------------------------
  function onAlarm(ev) {
    const i = S.events.findIndex(e => e.epoch === ev.epoch);
    if (i >= 0) S.events[i] = ev; else S.events.push(ev);
    if (ev.kind === "alarm" && S.st && S.st.alarm.on && !S.alarmAck.has(ev.epoch)) showAlarm(ev);
    else if (S.alarmShown === ev.epoch) showAlarm(ev);      // keep the latched card's peak up to date
    if (ev.kind === "alarm") chart.escalate(ev.epoch);
    if (ev.kind === "spike" && !ev.open)
      toast(`SPIKE ${si(ev.peak, "V", 0.001)} at ${hms(ev.epoch, true)}: one reading over the ${si(ev.limit, "V", 0.001)} limit, `
            + "likely an autorange glitch", "warn", 8000);
  }
  function showAlarm(ev) {
    S.alarmShown = ev.epoch;
    $("#al-v").textContent = si(ev.peak, "V", 0.001);
    const p = prof();
    $("#al-sub").textContent = `${hms(ev.epoch, true)} · ${ev.n} reading${ev.n > 1 ? "s" : ""} over the ${si(ev.limit, "V", 0.001)} limit`
      + ` · ${p.label || ""}${S.st.machine_name ? " · " + S.st.machine_name : ""}${ev.open ? "" : " · back under now"}`;
    $("#alarm").classList.remove("hide");
  }
  $("#al-ack").addEventListener("click", () => { S.alarmAck.add(S.alarmShown); S.alarmShown = null; $("#alarm").classList.add("hide"); });

  // --- header -------------------------------------------------------------------------------
  function renderHeader() {
    const on = logging(), stopped = S.st && S.st.stopped;
    $("#h-dot").classList.toggle("on", on);
    const t = $("#h-logtxt");
    t.textContent = !S.connected ? "NO LINK" : stopped ? "STOPPED" : on ? "LOGGING" : "IDLE";
    t.className = !S.connected || stopped ? "bad" : on ? "ok" : "mut";
    const sys = S.sys;
    if (sys) {
      const src = (sys.clock && sys.clock.source) || "?";
      const b = $("#h-src");
      b.textContent = {ntp: "NTP", rtc: "RTC", unverified: "UNVERIFIED"}[src] || src.toUpperCase();
      b.className = "badge " + ({ntp: "ok", rtc: "cy", unverified: "warn"}[src] || "mut");
      const n = sys.network || {}, net = $("#h-net");
      if (n.hotspot && n.hotspot.active) { net.replaceChildren(txt("HOTSPOT " + (n.hotspot.ssid || "GATBOX") + " "), pv(n.hotspot.address || "")); net.className = "cy"; }
      else if (n.wifi) { net.replaceChildren(txt("WIFI "), pv(n.wifi.ssid), txt(" "), pv((n.wifi.ipv4 || [])[0] || "")); net.className = "mut"; }
      else {
        const eth = (n.interfaces || []).find(i => i.ipv4 && i.ipv4.length);
        if (eth) net.replaceChildren(txt(eth.name.toUpperCase() + " "), pv(eth.ipv4[0])); else net.textContent = "OFFLINE";
        net.className = eth ? "mut" : "warn";
      }
    }
  }
  function tick() {
    const d = new Date(Date.now() + S.offset);
    $("#h-clock").textContent = d.toTimeString().slice(0, 8);
    if (S.view === "meter") renderMeter();
    renderHeader();
  }
  setInterval(tick, 1000);

  // --- METER --------------------------------------------------------------------------------
  function banner(cls, big, small, btn) {
    const b = el("div", "banner " + cls);
    add(b, el("span", null, big), small ? el("small", null, small) : null, btn || null);
    return b;
  }
  function renderMeter() {
    if (!S.st) return;
    const p = prof(), on = logging(), s = on ? S.last : null, ok = dialOk(), a = S.st.alarm || {};
    // banners
    const B = clear($("#banners"));
    if (S.st.stopped) B.appendChild(banner("warn", "LOGGER STOPPED", "Nothing is being recorded. START LOGGING starts a new file."));
    if (s && ok === false) {
      const want = (p.modes || []).map(k => dialOf(k) + " " + modeLabel(k)).join(" or ");
      B.appendChild(banner("warn", "SET DIAL TO " + want, `the dial is on ${modeLabel(s.mode)}`));
    }
    if (s && ok && p.kind === "rail" && p.rail && s.v != null && Math.abs(s.v) >= 0.5 && (s.v < 0) !== p.rail.startsWith("-"))
      B.appendChild(banner("warn", "LEADS REVERSED?", `a ${p.rail} rail reading ${s.display}`));
    if (s) for (const k of [...new Set((s.warn || []).map(w => WARN[w] && WARN[w][0]))].filter(Boolean)) {
      const w = Object.values(WARN).find(x => x[0] === k);
      B.appendChild(banner("warn", k + " IS ON", w[1] + (k === "HOLD" ? ": an overnight log would repeat one value" : "")));
    }
    if (p.jack) B.appendChild(banner("info", "RED LEAD IN THE A OR mA/µA JACK", "move it back to VΩ before measuring a rail"));
    if (S.leadWarn) {
      const done = el("button", null, "DONE");
      done.addEventListener("click", () => { S.leadWarn = false; renderMeter(); });
      B.appendChild(banner("bad", "MOVE THE RED LEAD BACK TO VΩ", "left in the A jack it shorts the next rail through the meter", done));
    }
    if (!s && !S.st.stopped) {
      if (Date.now() - S.endedAt < 6000) B.appendChild(banner("dim", "SESSION ENDED", "the next reading starts a new file"));
      else B.appendChild(banner("dim", "NO READINGS", "meter off, D02 head off the IR window, or adapter unplugged"));
    }
    // hero
    $("#m-mode").textContent = s ? (s.label || modeLabel(s.mode)) : "—";
    $("#m-profile").textContent = (p.label || "PROFILE") + " ▸";
    const base = profBase(p);
    const who = S.st.machine_name ? " · " + S.st.machine_name + (S.st.phase ? " · " + phaseText(S.st.phase) : "") : "";
    $("#m-window").textContent = p.window ? `${fmtWin(p.window, base)} · ${sourceText(p.source)}${who}` : `no window${who}`;
    let val = "no reading", unit = "";
    if (s) {
      if (s.ol || s.v == null) val = s.display || "OL";
      else { val = s.raw; unit = (s.display || "").slice(s.raw.length).trim(); }
      if (s.mode === "CONT") { val = s.display; unit = ""; }
    }
    $("#m-value").textContent = val; $("#m-unit").textContent = unit;
    $("#m-value").classList.toggle("none", !s);
    const st = $("#m-state");
    let badge = null;
    if (s && ok && s.v != null && p.window) {
      if (p.kind === "rail" && Math.abs(s.v) < 0.5) badge = ["OFF", "mut"];
      else if (s.alarm === "alarm") badge = ["OVER-VOLTAGE", "bad"];
      else if (s.alarm === "spike") badge = ["SPIKE", "warn"];
      else if (s.v < p.window[0]) badge = ["LOW", "warn"];
      else if (s.v > p.window[1]) badge = ["HIGH", "warn"];
      else badge = ["IN WINDOW", "ok"];
    }
    st.classList.toggle("hide", !badge);
    if (badge) { st.textContent = badge[0]; st.className = "badge glow " + badge[1]; }
    const sess = $("#m-session");
    if (on) {
      const age = S.fileStart ? Date.now() / 1000 + S.offset / 1000 - S.fileStart : null;
      sess.textContent = `LOGGING${age != null ? " · " + dur(age) : ""} · ${S.file}`;
      sess.className = "ok";
    } else {
      // Not stopped and no readings: the logger is ready, and the first reading starts a file. "not logging" beside a STOP
      // LOGGING button read as a contradiction (2026-11-17's review). Kept short: a longer line makes METER scroll on the 7".
      sess.textContent = S.st.stopped ? "not logging (stopped)" : "waiting for readings";
      sess.className = "mut";
    }
    // actions. STOP LOGGING sits by the logging line while it isn't stopped; once it is, START LOGGING takes the NEW
    // FILE spot (the owner, 2026-10-27: stopping shouldn't mean hunting through SYSTEM)
    $("#b-stop").classList.toggle("hide", !!S.st.stopped);
    const nb = $("#b-new");
    nb.firstChild.textContent = S.st.stopped ? "START LOGGING" : "NEW FILE";
    nb.lastChild.textContent = S.st.stopped ? "logging is stopped" : "end this one";
    const ab = $("#b-alarm");
    ab.disabled = !a.applies;
    ab.firstChild.textContent = !a.applies ? "NO ALARM" : a.on ? "ALARM ON" : "ALARM OFF";
    ab.className = "act " + (!a.applies ? "" : a.on ? "okk" : "warn");
    ab.lastChild.textContent = a.applies ? `over ${si(a.limit, "V", 0.001)} takes the screen` : "this profile has no limit";
    const cb = $("#b-capture");
    cb.disabled = !(p.kind === "bench" && on);
    const to = S.st.machine ? `to ${S.st.machine_name || S.st.machine}` : "to unassigned (no machine)";
    cb.lastChild.textContent = p.kind === "bench" ? (on ? to : "needs a live reading") : "bench profiles only";
  }

  // MARK: tap = now; hold = now, then a label on the keypad (the time is the press, not the typing)
  (function () {
    const b = $("#b-mark");
    let t = null, held = false;
    b.addEventListener("pointerdown", () => { held = false; t = setTimeout(() => { held = true; markLabelled(); }, 700); });
    ["pointerup", "pointerleave", "pointercancel"].forEach(k => b.addEventListener(k, () => clearTimeout(t)));
    b.addEventListener("click", () => { if (!held) api("POST", "/api/mark", {source: S.local ? "dashboard" : "phone"}).catch(fail); });
  })();
  async function markLabelled() {
    const label = await keypad({title: "Mark label", max: 40});
    if (label == null) return;
    api("POST", "/api/mark", {source: S.local ? "dashboard" : "phone", label}).catch(fail);
  }
  $("#b-new").addEventListener("click", async () => {
    const stopped = S.st && S.st.stopped;
    if (!stopped && !await confirmBox("NEW FILE?", "The current file ends here and the next reading starts a new one.", "NEW FILE")) return;
    api("POST", "/api/session/new").then(() => toast(stopped ? "Logging started" : "New file requested")).catch(fail);
  });
  $("#b-stop").addEventListener("click", async () => {
    if (!await confirmBox("STOP LOGGING?", "Nothing is recorded until someone presses START LOGGING.", "STOP")) return;
    api("POST", "/api/session/stop").then(() => toast("Logging stopped", "warn")).catch(fail);
  });
  $("#b-alarm").addEventListener("click", () => {
    const on = !(S.st.alarm && S.st.alarm.on);
    api("PUT", "/api/meter/alarm", {on}).then(st => { onState(st); toast(on ? "ALARM ON" : "ALARM OFF: over-voltage won't take the screen (still logged)", on ? "" : "warn"); }).catch(fail);
  });
  $("#b-capture").addEventListener("click", async () => {
    const label = await keypad({title: "Save reading: a label (e.g. U12 PIN 3)", max: 40});
    if (!label) return;
    const body = {label};
    if (S.st && S.st.jobs) {
      // A machine whose hub takes jobs: the reading says which end of the job it is. That is the
      // session's phase (a change starts a new file), so the trace the job gets carries it too.
      const ph = await askPhase("Save reading", "Which end of the job is this reading?");
      if (ph === null) return;
      body.phase = ph || null;
    }
    api("POST", "/api/captures", body).catch(fail);
  });
  $("#m-profile").addEventListener("click", profilePicker);

  // --- sheets: profile picker, keypad, confirm, machine picker --------------------------------
  function sheet(title, build) {
    const pane = clear($("#pane"));
    pane.className = "pane";                         // a keypad marks its sheet (kp, num); the next sheet starts clean
    const head = el("div", "pane-head");
    add(head, el("h2", null, title));
    const close = el("button", null, "CLOSE");
    add(head, close);
    pane.appendChild(head);
    $("#sheet").classList.remove("hide");
    return new Promise(resolve => {
      const done = v => { $("#sheet").classList.add("hide"); document.removeEventListener("keydown", S.kd); resolve(v); };
      close.addEventListener("click", () => done(null));
      build(pane, done);
    });
  }
  // One text keyboard for the whole dashboard: six rows, always. Four of keys, a modifier row,
  // and the actions.
  //
  // The symbols are a *layer*, not extra rows appended underneath. Appended, they pushed the
  // confirm button past the bottom of the 7" panel -- which has no scrollbar and no keyboard --
  // so there was no visible way to save at all. And they were only offered to two of the
  // twenty-one places on this dashboard that type text, so no two keypads looked alike.
  const KP_LETTERS = ["1234567890", "QWERTYUIOP", "ASDFGHJKL-", "ZXCVBNM./\u232B"];
  // The rest of printable ASCII. With the letters layer's - . / ' & this covers every character
  // a WPA passphrase may contain, which is the hardest thing anyone types here.
  const KP_SYMBOLS = ["1234567890", "!\"#$%^&*()", "+=,:;<>?@[", "]\\_`{|}~-\u232B"];
  const KP_NUMBERS = ["789\u232B", "456-", "123.", "0"];

  // The keys every typed field uses: letters and symbols as two layers of the same size, case, and the modifier row;
  // or the number pad. press(k) gets each character, and "\u232B" for delete. keypad() and the 7" picker's SEARCH
  // both build from this, so there is one keyboard.
  function keyGrid(press, number) {
    const keys = el("div", "keys");
    let lower = false, layer = 0;                    // 0 letters, 1 symbols
    const paint = () => {
      clear(keys);
      const key = (k, cls, label, onclick) => {
        const b = el("button", cls || null, label === undefined ? k : label);
        b.addEventListener("click", onclick || (() => press(k)));
        keys.appendChild(b);
        return b;
      };
      if (number) { for (const r of KP_NUMBERS) for (const k of r) key(k); return; }
      for (const r of (layer ? KP_SYMBOLS : KP_LETTERS))
        for (const k of r) {
          const isLetter = /^[A-Z]$/.test(k);
          key(k, null, isLetter && lower ? k.toLowerCase() : k,
              isLetter ? () => press(lower ? k.toLowerCase() : k) : undefined);
        }
      // The modifier row, in the same five slots on both layers so nothing moves under a
      // finger: case, layer, space, and the two commonest marks for that layer.
      // "aA", not "abc": the layer button has to read ABC to mean "back to letters", and two
      // buttons reading abc and ABC beside each other is a coin toss.
      const sh = key("aA", "wide shift", "aA", () => { lower = !lower; paint(); });
      if (lower) sh.classList.add("on");
      const lay = key("?#+", "wide shift", layer ? "ABC" : "?#+",
                      () => { layer = layer ? 0 : 1; paint(); });
      if (layer) lay.classList.add("on");
      key(" ", "x4", "SPACE");
      key(layer ? "," : "'");
      key(layer ? "." : "&");
    };
    paint();
    return keys;
  }

  function keypad({title, max, number, value, keep, secret}) {
    return sheet(title, (pane, done) => {
      let txt = value || "";
      // A long text (a complaint, a note) gets two lines; either way the field follows the cursor, so the end of what
      // is being typed is always the part on screen.
      const field = el("div", "kp-field" + ((max || 40) > 80 ? " long" : ""));
      const show = () => {
        field.textContent = secret && PV.on ? "\u2022".repeat(txt.length) : txt; field.appendChild(el("span", "cur"));
        field.scrollLeft = field.scrollWidth; field.scrollTop = field.scrollHeight;
      };
      pane.appendChild(field);
      show();
      pane.classList.add("kp");
      if (number) pane.classList.add("num");
      const press = k => {
        if (k === "\u232B") txt = txt.slice(0, -1);
        else if (txt.length < (max || 40)) txt += k;
        show();
      };
      pane.appendChild(keyGrid(press, number));
      // Outside the key grid, so the grid can never push it off the screen. `.keys` scrolls if
      // it ever has to; this row does not move.
      const actions = el("div", "kp-actions");
      const cancel = el("button", null, "CANCEL");
      const ok = el("button", "primary", "SAVE");
      cancel.addEventListener("click", () => done(null));
      ok.addEventListener("click", () => done(keep ? txt : txt.trim()));
      add(actions, cancel, ok);
      pane.appendChild(actions);
      S.kd = e => {                                  // a real keyboard works too (phone, bench keyboard)
        if (e.key === "Enter") done(keep ? txt : txt.trim());
        else if (e.key === "Escape") done(null);
        else if (e.key === "Backspace") press("\u232B");
        else if (e.key.length === 1) press(e.key);
      };
      document.addEventListener("keydown", S.kd);
    });
  }
  function confirmBox(title, text, okLabel) {
    return sheet(title, (pane, done) => {
      pane.appendChild(el("p", "big", text));
      const row = el("div", "btnrow"), ok = el("button", null, okLabel || "OK"), no = el("button", null, "CANCEL");
      ok.style.borderColor = "var(--mag)";
      ok.addEventListener("click", () => done(true)); no.addEventListener("click", () => done(false));
      add(row, ok, no); pane.appendChild(row);
    });
  }
  async function loadProfiles() {
    const d = await api("GET", "/api/meter/profile");
    S.profiles = d.profiles; S.modes = d.modes;
    onState(d, true);
  }
  async function profilePicker() {
    if (!S.profiles.length) await loadProfiles().catch(fail);
    const pick = await sheet("Profile: what are you measuring?", (pane, done) => {
      const tiles = el("div", "tiles");
      for (const p of S.profiles) {
        const b = el("button", "tile" + (p.id === prof().id ? " on" : ""));
        add(b, el("b", null, p.label),
            el("span", "mut", (p.modes || []).map(k => dialOf(k)).join(" / ") || "any dial"),
            el("span", null, p.window ? fmtWin(p.window, profBase(p)) : p.user_window ? "you set the " + (p.user_window === "ceiling" ? "ceiling" : "range") : "no window"),
            el("span", "mut", p.notes.length > 70 ? p.notes.slice(0, 68) + "…" : p.notes));
        b.addEventListener("click", () => done(p));
        tiles.appendChild(b);
      }
      pane.appendChild(tiles);
    });
    if (!pick) return;
    const body = {id: pick.id};
    if (pick.user_window === "ceiling") {
      const v = await keypad({title: `${pick.label}: ceiling in mV (empty = keep)`, number: true, max: 8});
      if (v) body.ceiling = parseFloat(v) / 1000;
    } else if (pick.user_window === "range") {
      const u = profBase(pick) === "A" ? ["mA", 1e-3] : [profBase(pick), 1];
      const lo = await keypad({title: `${pick.label}: low limit in ${u[0]} (empty = none)`, number: true, max: 10});
      const hi = lo ? await keypad({title: `${pick.label}: high limit in ${u[0]}`, number: true, max: 10}) : null;
      if (lo && hi) body.window = [parseFloat(lo) * u[1], parseFloat(hi) * u[1]];
    }
    try {
      const st = await api("PUT", "/api/meter/profile", body);
      onState(st);
      toast(`Profile: ${st.profile.label}${st.new_file ? " · new file started" : ""}`);
    } catch (e) { fail(e); }
  }

  // --- TOUCH TEST (the 7") --------------------------------------------------------------------
  // Crosses across the screen one at a time; where each tap lands against the cross's centre. The verdict says whether
  // there's a steady offset (a touch calibration fixes that) or only scatter (bigger buttons do). pointerdown, not
  // click: where the finger came down, before Chromium's tap adjustment moves it onto a button. The run is kept
  // (/api/touchtest) so a calibration is made from measurements.
  const TT_AT = [[.12, .16], [.5, .16], [.88, .16], [.12, .5], [.5, .5], [.88, .5], [.12, .84], [.5, .84], [.88, .84]];
  function touchTest() {
    let ov = $("#tt");
    if (!ov) { ov = el("div", "hide"); ov.id = "tt"; document.body.appendChild(ov); }
    const taps = [], target = el("div", "tt-target"), note = el("div", "tt-note"), msg = el("span"), stop = el("button", null, "CANCEL");
    stop.addEventListener("pointerdown", e => e.stopPropagation());       // not a tap of the test
    stop.addEventListener("click", () => { ov.removeEventListener("pointerdown", down); ov.classList.add("hide"); });
    add(note, msg, stop);
    const step = () => {
      const [fx, fy] = TT_AT[taps.length], x = Math.round(innerWidth * fx), y = Math.round(innerHeight * fy);
      Object.assign(target.style, {left: (x - 30) + "px", top: (y - 30) + "px"});
      Object.assign(target.dataset, {x, y});
      msg.textContent = `Tap the centre of the cross · ${taps.length + 1} of ${TT_AT.length}`;
    };
    const down = e => {
      e.preventDefault();
      taps.push({tx: +target.dataset.x, ty: +target.dataset.y, x: Math.round(e.clientX * 10) / 10, y: Math.round(e.clientY * 10) / 10});
      if (taps.length < TT_AT.length) return step();
      ov.removeEventListener("pointerdown", down);
      result();
    };
    const result = async () => {
      clear(ov);
      for (const t of taps) {                        // every cross, and where its tap landed
        const c = el("div", "tt-target dim"), d = el("div", "tt-dot");
        Object.assign(c.style, {left: (t.tx - 30) + "px", top: (t.ty - 30) + "px"});
        Object.assign(d.style, {left: (t.x - 7) + "px", top: (t.y - 7) + "px"});
        add(ov, c, d);
      }
      let run = null;
      try { run = await api("POST", "/api/touchtest", {w: innerWidth, h: innerHeight, taps}); } catch (e) { /* said below */ }
      const r = el("div", "tt-result card");
      if (!run) r.appendChild(el("div", "warn", "The run wasn't saved (gatbox-web didn't answer)."));
      else {
        const off = (v, plus, minus) => Math.abs(v) < 0.5 ? null : `${Math.round(Math.abs(v))} px ${v > 0 ? plus : minus}`;
        const parts = [off(run.dy, "below", "above"), off(run.dx, "right", "left")].filter(Boolean);
        const spread = Math.round(Math.max(run.sdx, run.sdy));
        const steady = (Math.abs(run.dy) >= 5 && Math.abs(run.dy) > run.sdy) || (Math.abs(run.dx) >= 5 && Math.abs(run.dx) > run.sdx);
        add(r, el("div", "big " + (steady ? "warn" : "ok"), steady ? "A STEADY OFFSET" : "NO STEADY OFFSET"),
            el("div", null, parts.length ? `Touches land ${parts.join(" and ")} of where you aim (give or take ${spread} px).`
                                         : `Touches land where you aim (give or take ${spread} px).`),
            el("div", "mut", steady ? "A touch calibration shifts every touch back by that much. It's a system setting: you see it before anything changes."
                                    : "The misses are scatter, not an offset: bigger, better-spaced buttons are the fix."));
      }
      const row = el("div", "btnrow"), again = el("button", null, "AGAIN"), done = el("button", "primary", "DONE");
      again.addEventListener("click", touchTest);
      done.addEventListener("click", () => ov.classList.add("hide"));
      add(row, again, done);
      r.appendChild(row);
      ov.appendChild(r);
    };
    clear(ov); add(ov, note, target);
    ov.classList.remove("hide");
    ov.addEventListener("pointerdown", down);
    step();
  }
  $("#sy-touch").addEventListener("click", touchTest);

  // --- navigation ---------------------------------------------------------------------------
  function show(view) {
    S.view = view;
    document.querySelectorAll("#nav button").forEach(b => b.classList.toggle("on", b.dataset.view === view));
    document.querySelectorAll(".view").forEach(v => v.classList.toggle("on", v.id === "v-" + view));
    if (view === "sessions") loadSessions();
    if (view === "machine") loadMachine();
    if (view === "library") loadManuals();
    if (view === "system") loadSystem();
    if (view === "devices" || view === "dump") loadDevices();
    if (view === "disk") { K.sig = null; loadDisk(); loadImages(); }   // the images' archive state moves on its own (gatbox-disk-send)
    if (view === "logic") logicTab().open();
    if (view === "meter") chart.redraw();
  }
  document.querySelectorAll("#nav button").forEach(b => b.addEventListener("click", () => show(b.dataset.view)));
  function renderNav() {
    $("#n-machine").textContent = (S.st && (S.st.machine_name || S.st.machine)) || "none";
    const t48 = S.dev && S.dev.t48 && S.dev.t48.present;
    $("#n-dump").classList.toggle("dim", !t48);
    $("#n-dump-s").textContent = t48 ? "T48 ready" : "T48 not plugged in";
    // LOGIC: the job's last word (S.logic, from its events) over the 15 s device poll; short words, so the tab stays one
    // line on the 7" (nine tabs fill the side exactly)
    const lu = (S.logic && S.logic.usb) || (S.dev && S.dev.logic);
    $("#n-logic").classList.toggle("dim", !(lu && lu.present));
    $("#n-logic-s").textContent = S.logic && S.logic.busy ? "busy" : !lu ? "…" : !lu.present ? "unplugged" : lu.firmware ? "ready" : "plugged in";
  }

  // --- SESSIONS -----------------------------------------------------------------------------
  let histChart = null;
  // The Wi-Fi spool is a single slot and status.json is a single outcome, so the card has to
  // remember two things across the SYSTEM view's 5 s repaint: which request it asked for, and
  // that a request was once abandoned. Without the first it shows the previous join's
  // "failed" under a JOIN that is still running, and someone retypes a key that was right.
  // Without the second the warning flashes for one paint -- the GET that finds a stale
  // request is the same one that sweeps it -- and is gone before anyone reads it.
  let wifiReq = null, wifiStuck = null;
  async function loadSessions() {
    let d;
    try { d = await api("GET", "/api/rail/sessions?limit=200"); } catch (e) { return fail(e); }
    const L = clear($("#s-list"));
    if (!d.sessions.length) L.appendChild(el("div", "card mut", "No sessions yet."));
    for (const s of d.sessions) {
      const b = el("button", "row" + (S.selSession === s.file ? " on" : ""));
      const top = el("div");
      add(top, el("b", null, (s.start || "").replace("T", " ")),
          el("span", "tag " + ({ntp: "ok", rtc: "cy", unverified: "warn"}[s.clock.source] || "mut"), (s.clock.source || "?").toUpperCase()),
          s.live ? el("span", "tag ok", "LIVE") : null,
          s.ov ? el("span", "tag " + (s.ov > s.ov_suspect ? "bad" : "warn"), `OV ${s.ov}${s.ov_suspect ? ` (${s.ov_suspect} suspect)` : ""}`) : null,
          s.marks ? el("span", "tag cy", `${s.marks} mark${s.marks > 1 ? "s" : ""}`) : null);
      add(b, top,
          el("div", "mut", `${dur(s.duration_s)} · ${s.modes.map(m => m.label).join(", ") || "?"} · ${s.profile ? s.profile.label : "?"}`),
          s.machine ? el("div", "cy", s.machine) : null);
      b.addEventListener("click", () => openSession(s.file));
      L.appendChild(b);
    }
  }
  async function openSession(name) {
    S.selSession = name;
    document.querySelectorAll("#s-list .row").forEach(r => r.classList.remove("on"));
    const D = clear($("#s-detail"));
    D.appendChild(el("div", "card mut", "Loading " + name + "…"));
    let J, smp;
    try {
      [J, smp] = await Promise.all([api("GET", "/api/rail/report/" + encodeURIComponent(name)),
                                    api("GET", "/api/rail/samples/" + encodeURIComponent(name) + "?max=1500")]);
    } catch (e) { clear(D); D.appendChild(el("div", "card bad", String(e.message))); return; }
    clear(D);
    const head = el("div", "card");
    add(head, el("h2", null, name),
        el("div", "mut", [J.profile && J.profile.label, J.machine, J.window ? `window ${fmtWin([J.window.lo, J.window.hi], J.window.unit || "V")} (${J.window.source.startsWith("default") ? "default" : sourceText(J.window.source)})` : "no window",
                          J.clock && J.clock.source ? "clock " + J.clock.source.toUpperCase() : null].filter(Boolean).join(" · ")));
    if (J.powered) head.appendChild(el("div", null,
        `powered ${si(J.powered.min, "V", 0.001)} – ${si(J.powered.max, "V", 0.001)}, mean ${si(J.powered.mean, "V", 0.0001)} · ${J.powered.in_window_pct != null ? J.powered.in_window_pct.toFixed(2) + "% in window" : ""}`));
    const btns = el("div", "btnrow");
    const rec = el("button", null, "RECORD");   // the session's printable record: the report's numbers and the bench's blanks
    rec.addEventListener("click", () => openRecord("session", name));
    btns.appendChild(rec);
    if (!S.local && !BOX) {                     // on the kiosk a PDF has no way back: phone only
      const pdf = el("a", null, "PDF"); pdf.href = J.pdf; pdf.target = "_blank";
      const csv = el("a", null, "CSV"); csv.href = J.csv;
      add(btns, pdf, el("span", "mut", " · "), csv, el("span", "mut", " · "));
    }
    if (!BOX) { const ph = el("a", null, "phone page"); ph.href = "/s/" + name; btns.appendChild(ph); }   // no way back on the 7"
    head.appendChild(btns);
    D.appendChild(head);
    const box = el("div", "chartbox"), cv = el("canvas");
    const ctl = el("div", "chart-ctl");
    for (const [z, t] of [["out", "−"], ["in", "+"], ["fit", "ALL"]]) {
      const b = el("button", null, t);
      b.addEventListener("click", () => z === "fit" ? histChart.fit() : histChart.zoom(z === "in" ? 0.5 : 2));
      ctl.appendChild(b);
    }
    add(box, cv, ctl);
    D.appendChild(box);
    if (histChart) histChart.destroy();
    histChart = new window.GChart(cv, {history: true});
    const rows = smp.rows.map(rowSample);
    histChart.setData(rows);
    if (J.window && (!rows.length || BASE[rows[0].mode] === (J.window.unit || "V"))) histChart.setBand([J.window.lo, J.window.hi]);
    if (smp.alarm_hi != null) histChart.setLimit(J.profile && /neg/.test(J.profile.id || "") ? -smp.alarm_hi : smp.alarm_hi);
    histChart.setMarks((smp.marks || []).map(m => ({t: m.epoch, label: m.label || m.source})));
    D.appendChild(el("div", "mut", `${smp.n} readings${smp.downsampled ? ` (drawn from ${smp.rows.length}: every spike kept)` : ""} · tap for a reading, drag to pan, pinch to zoom`));
    D.appendChild(reportCards(J));
    const full = el("details", "card sect"), sum = el("summary", null, "Full text report");
    add(full, sum, el("pre", null, J.text || J.error || ""));
    D.appendChild(full);
    loadSessions();
  }

  // the report as a verdict, stat tiles and short tables (the same layout as the phone page's; full text collapsed)
  const ROWS = 8;
  function durS(s) { s = Math.max(0, +s || 0); return s < 90 ? (s < 10 ? s.toFixed(1) : s.toFixed(0)) + " s" : dur(s); }
  const vtxt = x => x == null ? "—" : (x.toFixed(3) + " V").replace("-", "−");
  const clock = iso => (iso || "").slice(11, 19);
  // The report decides the verdict (report.verdict in report.py) and sends it. This used to
  // re-derive the rule here, so the dashboard and the phone view each had their own copy and
  // could in principle disagree about the same session.
  function verdictOf(J) {
    return J.verdict ? [J.verdict.title, J.verdict.css, J.verdict.detail] : null;
  }
  function reportCards(J) {
    const c = el("div", "card");
    if (J.error) { c.appendChild(el("div", "warn", J.error)); return c; }
    const v = verdictOf(J);
    if (v) { const h = el("div", "verdict " + v[1], v[0]); h.appendChild(el("small", null, v[2])); c.appendChild(h); }
    const ses = J.session || {}, pw = J.powered, w = J.window;
    const ov = J.over_voltage || [], exc = J.excursions || [], pc = J.power_cycles || [], mk = J.marks || [];
    const tiles = [["Duration", dur(ses.duration_s || 0), `${clock(ses.start)} → ${clock(ses.end)}`],
                   ["Readings", (ses.samples || 0).toLocaleString("en-US"), `${(ses.rate || 0).toFixed(1)} per second`]];
    if (pw && pw.min != null) {
      tiles.push(["Powered", `${pw.min.toFixed(3)}–${pw.max.toFixed(3)} V`, `mean ${pw.mean.toFixed(4)} V`]);
      if (pw.in_window_pct != null) tiles.push(["In window", pw.in_window_pct.toFixed(2) + "%", `of ${(pw.readings || 0).toLocaleString("en-US")} readings on`]);
    } else if ((J.modes || []).length) tiles.push([J.modes[0].label, J.modes[0].stats.split("   ")[0].replace("mean ", ""), "mean"]);
    if (pc.length) tiles.push(["Power cycles", String(pc.length), durS(pc.reduce((a, p) => a + p.duration_s, 0)) + " off in all"]);
    if (w) {
      const sus = ov.filter(o => o.suspect).length;
      tiles.push(["Over-voltage", String(ov.length), ov.length && sus === ov.length ? "all suspect" : sus ? `${sus} suspect`
                  : J.alarm_hi != null ? `above ${J.alarm_hi} V` : "no limit"]);
      tiles.push(["Excursions", String(exc.length), "outside the window"]);
    }
    if (mk.length) tiles.push(["Marks", String(mk.length), ""]);
    const st = el("div", "stat");
    for (const [a, b, d] of tiles) add(st, add(el("div"), el("i", null, a), el("b", null, b), el("span", null, d)));
    c.appendChild(st);
    const table = (title, head, rows) => {
      if (!rows.length) return;
      const t = el("table", "t"), hr = el("tr");
      head.forEach(h => hr.appendChild(el("th", null, h)));
      t.appendChild(hr);
      for (const r of rows.slice(0, ROWS)) {
        const tr = el("tr");
        r.forEach(x => tr.appendChild(x instanceof Node ? add(el("td"), x) : el("td", null, x)));
        t.appendChild(tr);
      }
      add(c, el("h3", null, title), t, rows.length > ROWS ? el("div", "mut", `+${rows.length - ROWS} more in the full text`) : null);
    };
    const tag = (txt, cls) => el("span", "tag " + cls, txt);
    table("Over-voltage", ["at", "peak", "readings", ""],
          ov.map(o => [clock(o.start), vtxt(o.peak), String(o.samples), o.suspect ? tag("suspect", "warn") : tag("real", "bad")]));
    table("Excursions", ["from", "for", "worst", "readings"], exc.map(x => [clock(x.start), durS(x.duration_s), vtxt(x.worst), String(x.samples)]));
    table("Power cycles", ["off at", "back at", "down for"], pc.map(p => [clock(p.off_at), p.back_at ? clock(p.back_at) : "end of log", durS(p.duration_s)]));
    table("Marks", ["at", "from", "label"], mk.map(m => [clock(m.iso), m.source, (m.label || "(no label)") + (m.before_start ? " (before the file)" : "")]));
    table("Open input (OL)", ["at", "for", "mode"], (J.ol_events || []).map(o => [clock(o.at), durS(o.duration_s), o.mode]));
    table("Warnings", ["flag", "readings", "first"], (J.warnings || []).map(x => [x.flag, String(x.samples), clock(x.first)]));
    table("Dial turns", ["at", "from", "to"], (J.mode_changes || []).map(x => [clock(x.at), x.from, x.to]));
    table("Gaps", ["until", "for"], (J.gaps || []).map(x => [clock(x.end), durS(x.duration_s)]));
    table("Clock steps", ["at", "jump"], (J.clock_steps || []).map(x => [clock(x.at), (x.jump_s > 0 ? "+" : "") + x.jump_s.toFixed(1) + " s"]));
    if ((J.modes || []).length > 1) table("Per mode", ["mode", "readings", "stats"], J.modes.map(m => [m.label, String(m.samples), m.stats]));
    return c;
  }

  // --- MACHINE ------------------------------------------------------------------------------
  // A section on the 7" that starts closed: one full-width button with its title, a short summary and SHOW; the
  // content is only built once it's open. Open ones stay open across redraws (S.folds) until tapped shut. redraw()
  // redraws the page it's on.
  async function fold(parent, key, title, summary, build, redraw) {
    const open = !!S.folds[key], b = el("button", "fold" + (open ? " open" : ""));
    add(b, el("span", "fold-t", title), el("span", "fold-s mut", summary || ""), el("span", "fold-act", open ? "HIDE" : "SHOW"));
    b.addEventListener("click", () => { S.folds[key] = !open; redraw(); });
    parent.appendChild(b);
    if (!open) return;
    const body = el("div", "fold-b");
    parent.appendChild(body);
    await build(body);
  }

  // An explanation on the 7" sits behind a small button (the page is for the numbers); a phone shows it as it was.
  function foldText(parent, label, text) {
    const d = el("div", "mut", text);
    if (!BOX) return parent.appendChild(d);
    const b = el("button", "mini why", label + " ▸");
    d.classList.add("hide");
    b.addEventListener("click", () => { const open = d.classList.toggle("hide") === false; b.textContent = label + (open ? " ▾" : " ▸"); });
    add(parent, b, d);
  }

  async function loadMachine() {
    // Every state event reloads this card, and so does the button that caused the event: two reloads overlap, and
    // each appends after its awaits. Only the newest one draws. It's built off-screen and swapped in whole: emptied
    // first, the page used to blank and jump back to the top whenever it redrew -- under a finger reaching for NEW JOB.
    const gen = S.mcGen = (S.mcGen || 0) + 1, stale = () => gen !== S.mcGen;
    const B = el("div");
    const swap = () => {
      if (stale()) return;
      const sc = $("#v-machine"), top = sc.scrollTop;
      $("#mc-body").replaceChildren(...B.childNodes);
      sc.scrollTop = top;
    };
    let m;
    try { m = await api("GET", "/api/machine"); } catch (e) { return fail(e); }
    if (stale()) return;
    $("#mc-clear").disabled = !m.slug;
    $("#mc-pick").disabled = $("#mc-export").disabled = $("#mc-labels").disabled = !m.roster;
    if (!m.roster) { B.appendChild(el("div", "card warn", "No roster installed on this Pi (data/gatbox-barcade-roster.json). + ADD MACHINE starts one here.")); return swap(); }
    if (!m.slug) { B.appendChild(el("div", "card mut", "No machine set. PICK MACHINE, or scan its QR code.")); return swap(); }
    const e = m.entry, c = el("div", "card"), hubOnly = e.kind == null;   // a machine only a hub has (Phase 8)
    add(c, el("div", "big", e.name), el("div", "mut", hubOnly
      ? [e.slug, e.location, e.status].filter(Boolean).join(" · ")
      : `${e.slug} · ${e.mfr || ""} · ${e.kind === "pinball" ? "pinball" : "video game"}`));
    if (e.hub || e.conflict) {
      const r = el("div", "chips");
      if (e.hub) r.appendChild(el("span", "badge cy", "HUB: " + e.hub.label));
      // On two hubs' rosters: gatbox-sync sends this machine's sessions and orders to neither until one lets go.
      if (e.conflict) r.appendChild(el("span", "badge bad", `CONFLICT: on ${e.conflict.join(" and ")}; sent to neither`));
      c.appendChild(r);
    }
    if (hubOnly) c.appendChild(e.library
      ? el("div", null, e.linked_here ? `Linked on this Pi to ${e.library_name || e.library} (LIBRARY): its manuals, limits and ROM list are that game's.`
                                      : `Model: ${e.library_name || e.library}. Its manuals, limits and ROM list are this Pi's ${e.library_name || e.library}.`)
      : el("div", "mut", e.model_key ? `Model ${e.model_key}: not in this Pi's library, so no manuals or ROM list.`
                                     : "No model on the hub's record, so no manuals or ROM list."));
    if (e.added) {
      const r = el("div", "btnrow"), ed = el("button", null, "EDIT");
      r.style.cssText = "align-items:center;margin-top:6px";
      ed.addEventListener("click", () => editMachine(e));
      add(r, el("span", "badge cy", "ADDED ON THIS PI"), el("span", "mut", "EXPORT ROSTER takes it to the maintenance app"), ed);
      c.appendChild(r);
    }
    if (e.platform_info) add(c, el("div", null, e.platform_info.desc || e.platform));
    else if (e.platform === NOT_SURE) add(c, el("div", "warn", "Platform: not sure yet"));
    // The rest as pieces: a phone draws them in one card as it always has; the 7" puts the actions first and folds
    // the reference behind SHOW.
    const details = d => {
      if (e.notes) add(d, el("div", "mut", e.notes));
      if (e.risk_info && e.risk_info.length) {
        const ch = el("div", "chips");
        for (const r of e.risk_info) ch.appendChild(el("span", "badge warn", r.flag + (r.meaning ? ": " + r.meaning : "")));
        add(d, el("h3", null, "Risks"), ch);
      }
      const list = (title, items) => {
        if (!items || !items.length) return;
        const ul = el("ul", "plain");
        items.forEach(i => ul.appendChild(el("li", null, i)));
        add(d, el("h3", null, title), ul);
      };
      list("Faults", e.faults_all); list("Parts", e.parts_all);
      if (e.platform_info && e.platform_info.pm) add(d, el("h3", null, "PM"), el("div", null, e.platform_info.pm));
    };
    const critical = d => {
      if (!e.critical_actions || !e.critical_actions.length) return;
      d.appendChild(el("h3", null, "Critical actions"));
      for (const a of e.critical_actions) {
        const k = el("div", "card");
        add(k, el("b", "bad", a.path.replace(/_/g, " ").replace(/\//g, " › ")), a.note ? el("div", null, a.note) : null);
        if (a.detail) for (const [x, v] of Object.entries(a.detail)) {
          if (x === "sources") continue;
          k.appendChild(el("div", "mut", `${x.replace(/_/g, " ")}: ${typeof v === "string" ? v : JSON.stringify(v)}`));
        }
        d.appendChild(k);
      }
    };
    const rails = d => {
      d.appendChild(el("h3", null, "Rail specs"));
      if (e.spec && e.spec.rails) {
        for (const [r, w] of Object.entries(e.spec.rails))
          d.appendChild(el("div", null, `${r.replace("-", "−")}  ${w[0]}–${w[1]} V` +
                                           ((e.spec.sources && srcLabel(e.spec.sources[r])) ? ` · ${srcLabel(e.spec.sources[r])}` : "")));
        if (e.spec.source) d.appendChild(el("div", "mut", e.spec.source));
      } else d.appendChild(el("div", "mut", hubOnly && !e.library ? "None yet."
        : "None yet: the LIBRARY tab has the machine's spec sheet (CONFIRM a limit from its manual)."));
      if (!hubOnly || e.library) {
        const sp = el("button", null, "SPEC SHEET & MANUALS ▸");
        sp.addEventListener("click", () => { M.slug = M.name = null; show("library"); });   // the card is the current machine's
        d.appendChild(sp);
      }
    };
    let cp = null, cpErr = null, dumps = null, burns = [];
    try { cp = await api("GET", "/api/captures?machine=" + encodeURIComponent(e.slug)); } catch (x) { cpErr = x; }
    try {
      const r = await api("GET", "/api/dumps?machine=" + encodeURIComponent(e.slug));
      dumps = r.dumps; burns = r.burns || [];
    } catch (x) { /* none */ }
    if (stale()) return;
    const saved = d => {
      if (cpErr) return d.appendChild(el("div", "bad", String(cpErr.message)));
      if (!cp.captures.length) d.appendChild(el("div", "mut", "None yet: pick a bench profile and press SAVE READING."));
      for (const k of cp.captures.slice(-30).reverse())
        d.appendChild(el("div", null, `${k.iso.replace("T", " ")}  ${k.label}  ${savedText(k)}  (${modeLabel(k.mode)}${k.flags ? ", " + k.flags : ""})`));
    };
    const dumpsInto = d => {
      if (dumps) { dumpList(d, dumps, e.slug); burnList(d, burns); } else d.appendChild(el("div", "mut", "No dump archive on this Pi yet."));
    };
    if (!BOX) {
      details(c); critical(c); rails(c);
      c.appendChild(el("h3", null, "Saved readings")); saved(c);
      await mameSection(c, e.slug);
      c.appendChild(el("h3", null, "Dumps")); dumpsInto(c);
      if (stale()) return;
      B.appendChild(c);
      await ordersSection(B, e, stale);
      return swap();
    }
    B.appendChild(c);
    await ordersSection(B, e, stale);                // the work orders / job card: what gets acted on, first
    if (stale()) return;
    const r = el("div", "card");
    critical(r); rails(r);
    const n = (x, one) => x == null ? "" : `${x} ${one}${x === 1 ? "" : "s"}`;
    let rom = "";
    try { const [, v] = await mameList(e.slug); if (v) rom = `${v.dumped} of ${v.roms.length} dumped · ${v.name}`; } catch (x) { /* shown when open */ }
    await fold(r, "mc-details", "DETAILS", ["risks", "faults", "parts", "PM"].join(" · "), details, loadMachine);
    await fold(r, "mc-saved", "SAVED READINGS", cp ? n(cp.captures.length, "reading") : "", saved, loadMachine);
    await fold(r, "mc-rom", "ROM CHIPS (MAME)", rom, d => mameSection(d, e.slug, true), loadMachine);
    await fold(r, "mc-dumps", "DUMPS", dumps ? n(dumps.length, "dump") + (burns.length ? " · " + n(burns.length, "burn") : "") : "", dumpsInto, loadMachine);
    B.appendChild(r);
    swap();
  }

  // --- WORK ORDERS ---------------------------------------------------------------------------
  // Raise one at the bench, or attach a trace to one the hub already has. gatbox-web only
  // queues it: gatbox-sync is what reaches the hub, so everything here is "queued" until it
  // has been.
  const PRIORITIES = ["Low", "Medium", "High", "Critical", "Urgent"];

  async function ordersSection(B, entry, stale) {
    let d;
    try { d = await api("GET", "/api/orders"); } catch (x) { return; }   // not on the Pi's screen
    if (stale && stale()) return;
    if (d.hub && d.hub.jobs) return jobSection(B, entry, d);          // Phase 8: a hub that takes jobs
    const c = el("div", "card");
    c.appendChild(el("h3", null, "Work orders"));
    const open = d.hub_open || [], queued = (d.orders || []).filter(o => o.machine === entry.slug
                                                                      || o.kind === "session_tag");

    if (open.length) {
      c.appendChild(el("div", "mut", "Already open at the hub:"));
      for (const o of open) {
        const row = el("div", "btnrow");
        row.appendChild(el("span", null, `#${o.id} ${o.issue || ""}`.slice(0, 60)));
        const att = el("button", null, "ATTACH LAST TRACE");
        att.addEventListener("click", () => attachTrace(o));
        row.appendChild(att);
        c.appendChild(row);
      }
      // Filing a separate one stays available on purpose: two distinct faults on one machine
      // are two orders, not a duplicate to be steered away from.
      c.appendChild(el("div", "mut", "A different fault is a different order — NEW ORDER below."));
    } else {
      c.appendChild(el("div", "mut", "Nothing open at the hub for this machine."));
    }

    for (const o of queued) {
      const what = o.kind === "session_tag"
        ? `trace → order #${o.order}` : (o.issue || "").slice(0, 50);
      const row = el("div", "btnrow");
      add(row, el("span", o.state === "sent" ? "ok" : "warn", `${o.state}: ${what}`));
      if (o.state === "queued") {
        const x = el("button", null, "CANCEL");
        x.addEventListener("click", async () => {
          if (await confirmBox("CANCEL THAT ORDER?",
                "It has not gone to the hub yet. Once it has, there is no taking it back.",
                "CANCEL IT")) {
            api("DELETE", "/api/orders/" + encodeURIComponent(o.uid)).then(loadMachine).catch(fail);
          }
        });
        row.appendChild(x);
      }
      c.appendChild(row);
    }

    const bar = el("div", "btnrow");
    const neu = el("button", "primary", "NEW ORDER");
    neu.addEventListener("click", () => newOrder(entry));
    bar.appendChild(neu);
    c.appendChild(bar);
    B.appendChild(c);
  }

  // --- JOB (Phase 8) -------------------------------------------------------------------------
  // Only for a machine whose hub lists "jobs" in its health: the machine's open job from that hub's
  // cache (minutes old by nature), which end of the job this session is, and the same queue as
  // Work orders. An order to such a hub becomes a job there.
  function jobSection(B, entry, d) {
    const c = el("div", "card"), lab = d.hub.label;
    c.appendChild(el("h3", null, "Job · " + lab));
    const open = d.hub_open || [];
    if (!open.length) c.appendChild(el("div", "mut", `No open job for this machine at ${lab} (as of the last sync).`));
    for (const o of open) {
      const j = el("div", "card");
      add(j, el("b", null, o.issue || "(no complaint written)"),
          el("div", "mut", [o.work_order || "no work order", o.status, o.priority].filter(Boolean).join(" · ")),
          el("div", null, o.nte ? "NTE " + o.nte : "no NTE"));
      const att = el("button", null, "ATTACH LAST TRACE");
      att.addEventListener("click", () => attachTrace(o, true));
      j.appendChild(att);
      c.appendChild(j);
    }
    // Which end of the job the trace being logged now is. A change starts a new file, so each
    // trace is one phase from start to end, and the job receives it marked.
    const ph = el("div", "btnrow");
    ph.style.alignItems = "center";
    ph.appendChild(el("span", null, "THIS SESSION:"));
    for (const [k, t] of [["as_found", "AS-FOUND"], ["as_left", "AS-LEFT"], [null, "NO PHASE"]]) {
      const b = el("button", (S.st && S.st.phase || null) === k ? "primary" : null, t);
      b.addEventListener("click", () => api("PUT", "/api/phase", {phase: k})
        .then(r => { if (r.changed) toast((k ? phaseText(k) : "No phase") + (r.new_file ? " · new file started" : "")); loadMachine(); })
        .catch(fail));
      ph.appendChild(b);
    }
    c.appendChild(ph);
    for (const o of (d.orders || []).filter(o => o.machine === entry.slug)) {
      const what = o.kind === "session_tag" ? `trace → job #${o.order}${o.phase ? " (" + phaseText(o.phase) + ")" : ""}`
                                            : (o.issue || "").slice(0, 50);
      c.appendChild(el("div", o.state === "sent" ? "ok" : "warn", `${o.state}: ${what}`));
    }
    const bar = el("div", "btnrow"), neu = el("button", "primary", "NEW JOB");
    neu.addEventListener("click", () => newOrder(entry, lab));
    bar.appendChild(neu);
    c.appendChild(bar);
    B.appendChild(c);
  }

  async function newOrder(entry, jobsHub) {
    // keypad(), not a field in the card: loadMachine() rebuilds #mc-body, so anything typed
    // into a tile is destroyed mid-entry -- and the kiosk has no keyboard to type with. The
    // same reason the Wi-Fi key goes through it.
    const issue = await keypad({title: "WHAT IS WRONG WITH " + entry.name.toUpperCase(),
                               max: 2000, keep: true});
    if (issue === null || !issue.trim()) return;
    const priority = await pickFrom("How urgent?",
      PRIORITIES.map(p => ({key: p, title: p, find: [p.toLowerCase()]})), "Medium");
    if (!priority) return;
    // pickFrom, not confirmBox: "with" and "without" are both ordinary answers here, and a
    // CANCEL button would read as "abandon the order" rather than "file it without a trace".
    const withTrace = await pickFrom("Attach the last trace?", [
      {key: "yes", title: "With the last trace", find: ["with"],
       sub: "the most recent finished session on this Pi"},
      {key: "no", title: "Without a trace", find: ["without"],
       sub: "nothing metered, or the fault is not electrical"}], "yes");
    if (!withTrace) return;
    api("POST", "/api/orders", {issue: issue, priority: priority, attach: withTrace === "yes"})
      .then(() => { toast(jobsHub ? "Job queued for " + jobsHub : "Order queued for the hub"); loadMachine(); })
      .catch(fail);
  }

  async function attachTrace(order, jobs) {
    let phase;
    if (jobs) {
      phase = await askPhase("Attach the last trace", "Which end of the job is that trace?");
      if (phase === null) return;
    }
    const n = await keypad({title: "A NOTE? (OPTIONAL)", max: 200, keep: true});
    if (n === null) return;
    // No session_file: the server resolves "the last finished one", which is what the
    // button says and what this page cannot work out without listing every session.
    api("POST", "/api/orders/tag", {order: order.id, note: n || undefined, phase: phase || undefined})
      .then(() => { toast(`Trace queued for ${jobs ? "job" : "order"} #${order.id}`); loadMachine(); })
      .catch(fail);
  }
  // LABEL LIST: what to type into a label maker's QR text (Katasymbol and the like). Tap COPY, paste in the app.
  function copyText(t) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(t);
    const ta = el("textarea");                     // plain http on the LAN: the old way still works
    ta.value = t; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok ? Promise.resolve() : Promise.reject(new Error("copy blocked: long-press the code instead"));
  }
  $("#mc-labels").addEventListener("click", async () => {
    let R;
    try { R = await api("GET", "/api/roster"); } catch (e) { return fail(e); }
    // On the 7" there is no keyboard for a text box: SEARCH opens the dashboard's own, then the list comes back filtered.
    let find = "";
    for (;;) {
      const act = await sheet("Label list: the text for each QR", (pane, done) => {
        const note = el("div", "mut", "Each QR holds just this text. Tap COPY, then paste it as the QR text in the label app.");
        const filter = BOX ? null : el("input");
        if (filter) { filter.placeholder = "filter"; filter.className = "kp-field"; filter.style.fontSize = "18px"; }
        const list = el("div", "scroll");
        list.style.cssText = "overflow:auto;min-height:0;flex:1";
        const row = (name, code) => {
          const r = el("div", "row card");
          r.style.cssText = "display:flex;align-items:center;gap:10px";
          const txt = el("div");
          txt.style.flex = "1";
          add(txt, el("b", null, name), el("div", "cy", code));
          txt.lastChild.style.userSelect = "all";
          const b = el("button", null, "COPY");
          b.addEventListener("click", () => copyText(code).then(() => toast("Copied " + code)).catch(fail));
          add(r, txt, b);
          return r;
        };
        const draw = () => {
          clear(list);
          const Q = (filter ? filter.value : find).trim().toLowerCase();
          if (!Q) { list.appendChild(row("MARK (it just crashed)", "GATBOX:MARK")); list.appendChild(row("NEW FILE", "GATBOX:NEW")); }
          for (const m of R.machines.slice().sort((a, b) => a.name.localeCompare(b.name)))
            if (!Q || m.name.toLowerCase().includes(Q) || m.slug.includes(Q)) list.appendChild(row(m.name, m.slug));
        };
        if (filter) { filter.addEventListener("input", draw); add(pane, note, filter, list); }
        else {
          const row = el("div", "btnrow"), s = el("button", null, "SEARCH");
          row.style.alignItems = "center";
          s.addEventListener("click", () => done("search"));
          row.appendChild(s);
          if (find) {
            const x = el("button", null, "SHOW ALL");
            x.addEventListener("click", () => done("all"));
            add(row, el("span", "cy", `"${find}"`), x);
          }
          add(pane, note, row, list);
        }
        if (!S.local && !BOX) { const a = el("a", null, "Or a printable sheet of all of them (PDF) →"); a.href = "/labels.pdf"; a.target = "_blank"; pane.appendChild(a); }
        draw();
      });
      if (act === "search") { const v = await keypad({title: "Search the label list", max: 30, value: find}); if (v != null) find = v; continue; }
      if (act === "all") { find = ""; continue; }
      break;
    }
  });
  $("#mc-clear").addEventListener("click", async () => {
    if (!await confirmBox("CLEAR MACHINE?", "New files won't carry a machine (a live session starts a new file).", "CLEAR")) return;
    api("DELETE", "/api/machine").then(() => loadMachine()).catch(fail);
  });
  // The roster as a pick list: a heading per hub when there are several (Phase 8), THIS PI for the rest. -> the entry
  // misc: NOT ARCADE first in the list (the DISK tab: a drive that is no machine's, kept under "unassigned"; the owner, 2026-11-17)
  const NOT_ARCADE = {slug: "unassigned", name: "NOT ARCADE"};
  const machineWord = slug => !slug || slug === "unassigned" ? "NOT ARCADE" : slug;
  async function pickRosterMachine(title, cur, misc) {
    let R;
    try { R = await api("GET", "/api/roster"); } catch (e) { fail(e); return null; }
    const item = m => ({
      key: m.slug, title: m.name, find: [m.name.toLowerCase(), m.slug],
      sub: m.slug + (m.spec ? " · rail spec" : "") + (m.added ? " · added here" : "") + (m.location ? " · " + m.location : "")
           + (m.conflict ? " · CONFLICT" : ""), subCls: m.conflict ? "bad" : null});
    // Several hubs (Phase 8): a heading per hub label, THIS PI for the rest. One hub or none: the flat list.
    const by = {};
    R.machines.forEach(m => { by[m.slug] = m; });
    let items = R.groups ? R.groups.flatMap(g => [{head: g.label}].concat(g.slugs.filter(sl => by[sl]).map(sl => item(by[sl]))))
                         : R.machines.map(item);
    if (misc) {
      by.unassigned = NOT_ARCADE;
      items = [{key: "unassigned", title: "NOT ARCADE", find: ["not arcade", "misc", "unassigned"],
                sub: "no machine's: a personal, donor or camera drive"}].concat(items);
    }
    const pick = await pickFrom(title, items, cur);
    return pick ? by[pick] : null;
  }
  $("#mc-pick").addEventListener("click", async () => {
    const m = await pickRosterMachine("Pick the machine", S.st && S.st.machine);
    if (!m) return;
    api("PUT", "/api/machine", {slug: m.slug}).then(r => { toast(`Machine: ${r.entry.name}${r.new_file ? " · new file started" : ""}`); loadMachine(); }).catch(fail);
  });

  // a pick list filtered with its own letter keys (the kiosk has no keyboard): machines, platforms
  function pickFrom(title, items, cur) {
    if (BOX) return pickBox(title, items, cur);
    return sheet(title, (pane, done) => {
      let q = "";
      const field = el("div", "kp-field"), list = el("div", "picklist");
      const draw = () => {
        field.textContent = q || "type to filter"; field.appendChild(el("span", "cur"));
        clear(list);
        const Q = q.toLowerCase();
        let shown = 0, head = null;
        for (const it of items) {
          if (it.head) { head = it.head; continue; }      // a group heading: drawn only above a match under it
          if (Q && !it.find.some(f => f.includes(Q))) continue;
          if (shown++ >= 60) break;
          if (head) { list.appendChild(el("div", "grp", head)); head = null; }
          const b = el("button", "row" + (it.key === cur ? " on" : ""));
          add(b, el("b", null, it.title), el("div", it.subCls || "mut", it.sub));
          b.addEventListener("click", () => done(it.key));
          list.appendChild(b);
        }
      };
      const keys = el("div", "keys");
      for (const k of "QWERTYUIOPASDFGHJKL⌫ZXCVBNM-0123456789") {
        const b = el("button", null, k);
        b.addEventListener("click", () => { q = k === "⌫" ? q.slice(0, -1) : q + k; draw(); });
        keys.appendChild(b);
      }
      S.kd = e => { if (e.key === "Backspace") q = q.slice(0, -1); else if (e.key.length === 1) q += e.key; else return; draw(); };
      document.addEventListener("keydown", S.kd);
      add(pane, field, list, keys);
      draw();
    });
  }

  // On the 7" a picker is buttons first. A handful of choices (how urgent, with or without the trace) is big buttons
  // and nothing else. A long list (the machines, the platforms) is a grid of big buttons, and SEARCH brings up the
  // keyboard -- the same one, the same size, in the same place -- with the matches above it; the field takes the
  // title's place so two rows of matches fit.
  function pickBox(title, items, cur) {
    const few = items.filter(it => !it.head).length <= 8;
    return sheet(title, (pane, done) => {
      let q = "", searching = false, kb = null, acts = null;
      const head = pane.querySelector(".pane-head"), h2 = head.querySelector("h2"), close = head.lastChild;
      const list = el("div", "picklist" + (few ? " few" : "")), field = el("div", "kp-field");
      const draw = () => {
        field.textContent = q || "type to search"; field.classList.toggle("ph", !q);
        field.appendChild(el("span", "cur")); field.scrollLeft = field.scrollWidth;
        clear(list);
        const Q = q.toLowerCase();
        let shown = 0, grp = null;
        for (const it of items) {
          if (it.head) { grp = it.head; continue; }              // a group heading: drawn only above a match under it
          if (Q && !it.find.some(f => f.includes(Q))) continue;
          if (Q && shown >= 60) break;
          shown++;
          if (grp) { list.appendChild(el("div", "grp", grp)); grp = null; }
          const b = el("button", "row" + (it.key === cur ? " on" : ""));
          add(b, el("b", null, it.title), it.sub ? el("div", it.subCls || "mut", it.sub) : null);
          b.addEventListener("click", () => done(it.key));
          list.appendChild(b);
        }
        if (!shown) list.appendChild(el("div", "mut", "Nothing matches: fewer letters?"));
      };
      const press = k => { q = k === "\u232B" ? q.slice(0, -1) : (q + k).slice(0, 40); draw(); };
      const srch = el("button", "search", "SEARCH");
      const mode = on => {
        searching = on;
        pane.classList.toggle("kp", on); h2.classList.toggle("hide", on); srch.classList.toggle("hide", on);
        if (on) {
          head.insertBefore(field, close);
          kb = keyGrid(press); acts = el("div", "kp-actions");
          const clr = el("button", null, "CLEAR"), dn = el("button", "primary", "DONE");
          clr.addEventListener("click", () => { q = ""; draw(); });
          dn.addEventListener("click", () => mode(false));
          add(acts, clr, dn); add(pane, kb, acts);
        } else { field.remove(); if (kb) kb.remove(); if (acts) acts.remove(); kb = acts = null; }
      };
      if (!few) { srch.addEventListener("click", () => mode(true)); head.insertBefore(srch, close); }
      pane.appendChild(list);
      S.kd = e => { if (e.key === "Backspace") press("\u232B"); else if (e.key.length === 1) press(e.key); };
      document.addEventListener("keydown", S.kd);
      draw();
      const on = list.querySelector(".row.on");
      if (on) on.scrollIntoView({block: "center"});
    });
  }

  // + ADD MACHINE / EDIT: the roster's own fields. The server makes the ID from the name; a dry run shows it before
  // saving, because it's permanent (it's what the QR code holds). EDIT is for machines added here: ID and kind stay.
  const NOT_SURE = "confirm";           // the roster's own mark for a board nobody has confirmed yet
  async function machineForm(f, slug) {
    let plats = [];
    try { plats = (await api("GET", "/api/roster")).platforms || []; } catch (e) { /* no roster yet: NOT SURE only */ }
    const pdesc = k => k === NOT_SURE ? "NOT SURE (confirm later)" : ((plats.find(p => p.key === k) || {}).desc || k);
    for (;;) {
      const act = await sheet(slug ? `Edit ${f.name}` : "Add a machine", (pane, done) => {
        const form = el("div", "form");
        const fld = (label, value, a, hint) => {
          const b = el(a ? "button" : "div", "row fld");
          add(b, el("span", "mut", label), el("b", value ? null : "mut", value || hint));
          if (a) b.addEventListener("click", () => done(a));
          return b;
        };
        add(form, fld("NAME", f.name, "name", "tap to type"), fld("MAKER", f.mfr, "mfr", "tap to type"));
        if (slug) form.appendChild(fld("TYPE", f.kind === "pinball" ? "Pinball" : "Video game"));
        else {
          const seg = el("div", "seg");
          for (const [k, t] of [["video_games", "VIDEO GAME"], ["pinball", "PINBALL"]]) {
            const b = el("button", f.kind === k ? "on" : null, t);
            b.addEventListener("click", () => done("kind:" + k));
            seg.appendChild(b);
          }
          form.appendChild(seg);
        }
        add(form, fld("PLATFORM", f.platform ? pdesc(f.platform) : "", "platform", "tap to pick"),
            fld("NOTES", f.notes, "notes", "optional"));
        const idl = el("div", "idline mut"), row = el("div", "btnrow");
        const save = el("button", "primary", slug ? "SAVE" : "ADD MACHINE"), cancel = el("button", null, "CANCEL");
        save.disabled = true;
        save.addEventListener("click", () => done("save"));
        cancel.addEventListener("click", () => done(null));
        add(row, save, cancel);
        add(pane, form, idl, row);
        const ready = f.name && f.mfr && f.platform;
        if (slug) { idl.textContent = `ID ${slug} (permanent)`; save.disabled = !ready; }
        else if (!ready) idl.textContent = "Needs a name, a maker and a platform (NOT SURE is fine).";
        else {
          idl.textContent = "checking the name…";
          api("POST", "/api/roster", Object.assign({}, f, {dry_run: true})).then(d => {
            idl.textContent = `ID ${d.entry.slug} · permanent: it's what the QR code holds`;
            idl.className = "idline ok"; save.disabled = false;
          }).catch(e => { idl.textContent = e.message; idl.className = "idline bad"; });
        }
      });
      if (act == null) return null;
      if (act === "name") { const v = await keypad({title: "Machine name (as on the marquee)", max: 60, value: f.name}); if (v != null) f.name = v; }
      else if (act === "mfr") { const v = await keypad({title: "Maker (e.g. CAPCOM, WILLIAMS)", max: 40, value: f.mfr}); if (v != null) f.mfr = v; }
      else if (act === "notes") { const v = await keypad({title: "Notes (optional)", max: 200, value: f.notes}); if (v != null) f.notes = v; }
      else if (act === "platform") {
        const p = await pickFrom("Platform: the board family", [
          {key: NOT_SURE, title: pdesc(NOT_SURE), sub: "flagged 'confirm' until someone checks the board", find: ["not sure", NOT_SURE]},
          ...plats.map(p => ({key: p.key, title: p.desc, sub: p.key, find: [p.desc.toLowerCase(), p.key]}))], f.platform);
        if (p) f.platform = p;
      }
      else if (act.startsWith("kind:")) f.kind = act.slice(5);
      else if (act === "save") {
        const body = {name: f.name, mfr: f.mfr, platform: f.platform, notes: f.notes};
        try {
          return (slug ? await api("PUT", "/api/roster/" + encodeURIComponent(slug), body)
                       : await api("POST", "/api/roster", Object.assign(body, {kind: f.kind}))).entry;
        } catch (e) { fail(e); }
      }
    }
  }
  const editMachine = e => machineForm({name: e.name, mfr: e.mfr || "", kind: e.kind, platform: e.platform, notes: e.notes || ""}, e.slug);
  $("#mc-add").addEventListener("click", () => machineForm({name: "", mfr: "", kind: "video_games", platform: null, notes: ""}));

  // EXPORT ROSTER: the roster file + the machines added here, for the maintenance app (a download on a phone; the
  // kiosk can't hand a file to anyone, so it shows the address to open)
  function piAddr() {
    const n = (S.sys && S.sys.network) || {};
    if (n.hotspot && n.hotspot.active && n.hotspot.address) return n.hotspot.address;
    if (n.wifi && (n.wifi.ipv4 || []).length) return n.wifi.ipv4[0];
    const i = (n.interfaces || []).find(x => x.ipv4 && x.ipv4.length);
    return i ? i.ipv4[0] : null;
  }
  $("#mc-export").addEventListener("click", async () => {
    let R;
    try { R = await api("GET", "/api/roster"); } catch (e) { return fail(e); }
    const mine = R.machines.filter(m => m.added);
    const pick = await sheet("Export the roster", (pane, done) => {
      pane.appendChild(el("div", null, (mine.length ? `The roster file plus the ${mine.length} machine${mine.length > 1 ? "s" : ""} added on this Pi`
                                                    : "The roster file as installed (nothing added on this Pi yet)")
                                        + ", in the file's own format, ready for the maintenance app to import."));
      if (S.local || BOX) {
        const a = piAddr();
        add(pane, el("div", "mut", "On your phone (same network), open:"),
            el("div", "big cy", `http://${a ? a.split("/")[0] : "<the Pi's address>"}/roster.json`));
      } else {
        const a = el("a", "btnlink", "DOWNLOAD gatbox-barcade-roster.json");
        a.href = "/roster.json"; a.setAttribute("download", "gatbox-barcade-roster.json");
        pane.appendChild(a);
      }
      if (!mine.length) return;
      const list = el("div", "form");
      for (const m of mine) {
        const r = el("div", "row card"), t = el("div"), b = el("button", null, "EDIT");
        r.style.cssText = "display:flex;align-items:center;gap:10px"; t.style.flex = "1";
        add(t, el("b", null, m.name), el("div", "mut", `${m.slug} · ${m.mfr || ""}`));
        b.addEventListener("click", () => done(m.slug));
        add(r, t, b);
        list.appendChild(r);
      }
      add(pane, el("h3", null, "Added on this Pi"), list);
    });
    if (!pick) return;
    try { editMachine(await api("GET", "/api/roster/" + encodeURIComponent(pick))); } catch (e) { fail(e); }
  });

  // --- SYSTEM -------------------------------------------------------------------------------
  async function loadSystem() {
    try {
      const d = await api("GET", "/api/system");
      const wasLocal = S.local;
      S.sys = d; S.local = !!(d.client && d.client.local);
      const nw = d.network || {};
      pvSsids([nw.wifi && nw.wifi.ssid, nw.hotspot && nw.hotspot.ssid]);
      if (d.privacy && d.privacy.on !== PV.on) pvSet(d.privacy.on);
      if (wasLocal !== S.local) {            // the controls are the Pi's own screen's: a view drawn before this answer redraws
        if (S.view === "disk") renderDisk();
        else if (S.view === "library") loadManuals();
      }
      S.offset = d.time.epoch * 1000 - Date.now();
      // a new install changed the dashboard's files: load them (the 7" kiosk never reloads on its own). Not at once:
      // the install restarts gatbox-web a second or two after it writes them, and a reload into that restart comes
      // up without its stylesheet or script (2026-11-05). 5 s later the restart is over.
      if (d.dash_version) {
        if (!S.dashVersion) S.dashVersion = d.dash_version;
        else if (S.dashVersion !== d.dash_version && !S.reloading) S.reloading = setTimeout(() => location.reload(), 5000);
      }
    } catch (e) { return; }
    renderHeader();
    if (S.view !== "system") return;
    S.writes = await api("GET", "/api/writes?limit=1").catch(() => null);   // the WRITES tile: how many, and the last
    S.sweep = await api("GET", "/api/disk/sweep").catch(() => null);        // the Image integrity tile
    if (S.view !== "system") return;
    const d = S.sys, G = clear($("#sy-grid"));
    const tile = (title, rows, cls) => {
      const c = el("div", "card " + (cls || ""));
      c.appendChild(el("h2", null, title));
      const dl = el("dl", "kv");
      for (const [k, v, vc] of rows) if (v != null) add(dl, el("dt", null, k), v instanceof Node ? add(el("dd", vc || null), v) : el("dd", vc || null, String(v)));
      c.appendChild(dl);
      G.appendChild(c);
      return c;
    };
    const th = d.throttled;
    tile("Temperature + power", [
      ["CPU", d.temp_c != null ? d.temp_c.toFixed(1) + " °C" : "?", d.temp_c > 80 ? "bad" : d.temp_c > 70 ? "warn" : "ok"],
      ["fan", d.fan_rpm != null ? Math.round(d.fan_rpm) + " rpm" : null],
      ["EXT5V", d.ext5v_v != null ? d.ext5v_v.toFixed(3) + " V" : "?", d.ext5v_v < 4.8 ? "bad" : "ok"],
      ["under-voltage now", d.undervoltage_now == null ? "?" : d.undervoltage_now ? "YES" : "no", d.undervoltage_now ? "bad" : "ok"],
      ["throttling now", th ? (th.now.join(", ") || "none") : "?", th && th.now.length ? "bad" : "ok"],
      ["since boot", th ? (th.since_boot.join(", ") || "none") : "?", th && th.since_boot.length ? "warn" : "ok"]]);
    const c = d.clock || {}, r = c.rtc || {};
    tile("Clock", [
      ["source", (c.source || "?").toUpperCase(), {ntp: "ok", rtc: "cy", unverified: "warn"}[c.source]],
      ["NTP", c.ntp_synced == null ? "?" : c.ntp_synced ? "synced" : "not synced"],
      ["RTC", r.present ? (r.trusted ? "trusted" : "not trusted") : "missing", r.trusted ? "ok" : "warn"],
      ["RTC − system", r.rtc_minus_system_s != null ? r.rtc_minus_system_s + " s" : null],
      ["set from NTP", r.last_set_from_ntp ? r.last_set_from_ntp.replace("T", " ") : "never"],
      ["cell", r.cell_v != null ? r.cell_v.toFixed(2) + " V" : null],
      ["charging", r.charging || "?", r.charging === "off" ? "ok" : "bad"]]);
    const n = d.network || {};
    tile("Network", [
      ["Wi-Fi", n.wifi ? add(el("span"), pv(n.wifi.ssid), txt(` (${n.wifi.device})`)) : "not connected"],
      ["hotspot", n.hotspot && n.hotspot.active ? add(el("span"), txt(`${n.hotspot.ssid || "GATBOX"} `), pv(n.hotspot.address || "")) : "off (comes up when no known Wi-Fi)"],
      ...(n.interfaces || []).map(i => [i.name, i.ipv4.length ? pv(i.ipv4.join(", ")) : (i.up ? "up, no address" : "down")])]);
    tile("Storage", Object.entries(d.disk || {}).map(([k, v]) =>
      [k, v ? `${v.used_pct}% used · ${(v.free / 1e9).toFixed(1)} GB free` : "no folder yet: made with the first one", v && v.used_pct > 90 ? "bad" : null]));
    const lb = d.library || {}, sz = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n >= 1e3 ? `${Math.round(n / 1e3)} KB` : `${n || 0} B`;
    tile("Library", [
      ["games", lb.seeded ? `${lb.games}${lb.missing ? ` · ${lb.missing} missing a manual` : ""}` : "not set up yet", lb.seeded ? null : "mut"],
      ...(lb.seeded ? [["documents", `${lb.fetched} on the Pi of ${lb.documents} listed`], ["limits", `${lb.confirmed} confirmed of ${lb.limits}`],
                       ["ROM images", String(lb.images)],
                       ...(lb.no_chips ? [["chip lists", `${lb.no_chips} game${lb.no_chips > 1 ? "s" : ""} without one (${lb.chip_job ? "being made" : "MAME's job isn't installed"})`, "warn"]] : [])] : []),
      ["size on the Pi", `${sz((lb.manuals_bytes || 0) + (lb.roms_bytes || 0) + (lb.db_bytes || 0))} · manuals ${sz(lb.manuals_bytes)}, ROM images ${sz(lb.roms_bytes)}`
                         + (lb.seeded ? `, library ${sz(lb.db_bytes)}` : "")],
      ["room on /srv", lb.free == null ? "not there yet" : `${(lb.free / 1e9).toFixed(1)} GB free${lb.low ? " · LOW: make room before the next manual or dump" : ""}`,
       lb.low ? "bad" : null],
      ...syncRows(lb.sync, lb.seeded)]);
    const lg = d.logger || {};
    const lt = tile("Logger", [
      ["service", lg.running ? "running" : "NOT RUNNING", lg.running ? "ok" : "bad"],
      ["state", lg.stopped ? "stopped from a web page" : lg.logging ? "logging" : "waiting for readings", lg.stopped ? "warn" : lg.logging ? "ok" : null],
      ["file", lg.file]]);
    const row = el("div", "btnrow");
    const go = el("button", null, lg.stopped ? "START LOGGING" : "NEW FILE"), stop = el("button", null, "STOP LOGGING");
    stop.disabled = !!lg.stopped;
    go.addEventListener("click", () => api("POST", "/api/session/new").then(loadSystem).catch(fail));
    stop.addEventListener("click", async () => {
      if (await confirmBox("STOP LOGGING?", "Nothing is recorded until someone presses START.", "STOP")) api("POST", "/api/session/stop").then(loadSystem).catch(fail);
    });
    add(row, go, stop); lt.appendChild(row);
    // The hub push (gatbox-sync). Absent means the job has never run, which is the normal
    // state of a Pi with no token in /etc/gatbox/hub.conf -- not a fault, so say so plainly
    // rather than showing a failure.
    const hb = d.hub;
    const ago = t => t ? `${Math.max(0, Math.round(Date.now() / 1000 - t) / 60).toFixed(0)} min ago` : "never";
    const hubRows = h => [
      ["reachable", h.ok ? (h.url ? pv(h.url) : "yes") : (h.error || "no"), h.ok ? "ok" : "bad"],
      ["queued", h.queued === 0 ? "nothing waiting" : `${h.queued} session${h.queued === 1 ? "" : "s"}`,
       h.queued ? "warn" : null],
      ["last run", ago(h.at)],
      ["last push", h.last && h.last.created != null
        ? `${h.last.created} new, ${h.last.duplicate} already there${h.last.rejected ? `, ${h.last.rejected} refused` : ""}`
        : "nothing yet", h.last && h.last.rejected ? "bad" : null],
      ["sent in all", h.sent_total != null ? String(h.sent_total) : "-"],
      ...(h.roms_waiting != null || h.roms_parked ? [["dumps and burns",
        (h.roms_waiting ? `${h.roms_waiting} waiting` : "none waiting") + (h.roms_parked ? `, ${h.roms_parked} refused` : ""),
        h.roms_parked ? "bad" : h.roms_waiting ? "warn" : null]] : []),
    ];
    // What no hub was sent (Phase 8): a machine two rosters claim, one no roster has, a hub file refused.
    const routing = hb ? [
      ...((hb.waiting || []).length ? [["waiting", `no roster yet from ${hb.waiting.join(", ")}: nothing is sent to any hub until it answers once`, "warn"]] : []),
      ...(hb.conflicts || []).map(x => ["conflict", `${x.machine}: on ${(x.hubs || []).join(" and ")}, sent to neither`, "bad"]),
      ...((hb.held || []).length && !(hb.waiting || []).length ? [["held", `no hub has ${hb.held.join(", ")}`, "warn"]] : []),
      ...(hb.refused || []).map(x => ["refused", `hubs.d/${x.name}.conf: ${x.reason}`, "bad"]),
    ] : [];
    if (hb && (hb.hubs || []).length > 1) {
      for (const h of hb.hubs) tile("Hub · " + h.label, hubRows(h).concat(h.jobs ? [["takes", "jobs", "cy"]] : []));
      if (routing.length) tile("Hub routing", routing, "warn");
    } else tile("Hub", hb ? hubRows(hb).concat(routing) : [["sync", "not configured (no /etc/gatbox/hub.conf)", "mut"]]);
    // Wi-Fi. Fetched separately rather than folded into /api/system, because /api/system is
    // readable from the network and these are not: a join needs someone at the box, and the
    // saved list goes with it. On anything but the Pi's own screen the card says why.
    const wcard = tile("Wi-Fi", [["on", (d.network && d.network.wifi)
      ? add(el("span"), pv(d.network.wifi.ssid), txt(` (${d.network.wifi.device})`))
      : ((d.network && d.network.hotspot && d.network.hotspot.active)
         ? "the GATBOX hotspot" : "nothing"),
      (d.network && d.network.wifi) ? "ok" : "warn"]]);
    if (!(d.client && d.client.local)) {
      wcard.appendChild(el("div", "mut", "Joining a network needs the Pi's own screen: asking "
        + "for it over the hotspot would cut the connection doing the asking."));
    } else {
      const body = el("div");
      wcard.appendChild(body);
      const paint = w => {
        clear(body);
        const p = w.pending;
        pvSsids([...(w.saved || []), ...((w.in_range && w.in_range.ssids) || []), p && p.ssid, w.last && w.last.ssid, w.last && w.last.where]);
        if (p && p.stale) wifiStuck = p;
        const working = p && !p.stale;
        if (working) {
          body.appendChild(el("div", "warn",
            `${p.action}${p.ssid ? " " + p.ssid : ""}: working\u2026`));
        } else if (wifiStuck) {
          body.appendChild(el("div", "bad", `${wifiStuck.action}`
            + `${wifiStuck.ssid ? " " + wifiStuck.ssid : ""}: left unanswered \u2014 `
            + "nothing took it. Is gatbox-wifi.path enabled?"));
        }
        // Only once nothing is in flight: an outcome shown beside "working" is the previous
        // one, and the two together read as a result.
        const last = w.last;
        if (last && !working) {
          // mine: this card asked for it. An outcome with no id predates request ids; an
          // outcome this page did not ask for is history, not an answer, so it is dimmed
          // rather than presented as the result of the last button pressed.
          const answered = !wifiReq || !last.id || last.id === wifiReq;
          // Plain words, not the state slug. "on-other-network" told someone whose rejoin
          // had failed nothing at all about where the box actually was.
          const said = {
            joined: "joined",
            "restored-hotspot": "could not join \u2014 the GATBOX hotspot is back up",
            "on-other-network": "could not join \u2014 still on " + (last.where || "another network"),
            failed: "could not join",
            forgotten: "forgotten",
            refused: "refused",
            scanned: "scanned",
          }[last.state] || last.state;
          body.appendChild(el("div", answered ? (last.ok ? "ok" : "bad") : "mut",
            `${answered ? "" : "earlier: "}${last.action} ${last.ssid || ""}: ${said}`));
        }
        const saved = w.saved || [], range = (w.in_range && w.in_range.ssids) || [];
        if (saved.length) {
          body.appendChild(el("h3", null, "Saved"));
          for (const ssid of saved) {
            const row = el("div", "btnrow");
            row.appendChild(pv(ssid));
            const f = el("button", null, "FORGET");
            f.addEventListener("click", async () => {
              if (await confirmBox("FORGET " + ssid + "?",
                    "The box will not rejoin it on its own.", "FORGET")) {
                api("DELETE", "/api/wifi/" + encodeURIComponent(ssid)).then(asked).catch(fail);
              }
            });
            row.appendChild(f);
            body.appendChild(row);
          }
        }
        body.appendChild(el("h3", null, "In range"));
        if (!range.length) body.appendChild(el("div", "mut", "nothing seen yet — SCAN looks"));
        for (const ssid of range) {
          const row = el("div", "btnrow");
          row.appendChild(pv(ssid));
          const j = el("button", null, "JOIN");
          j.addEventListener("click", async () => {
            // keypad() is a sheet() overlay, not a tile. loadSystem() rebuilds #sy-grid
            // every 5 s, so a field inside this card was wiped mid-entry -- and the kiosk
            // has no on-screen keyboard to type into one with anyway.
            const psk = await keypad({ title: "KEY FOR " + ssid, max: 63, keep: true, secret: true });
            if (psk === null) return;        // CANCEL; "" is a legitimate open network
            api("POST", "/api/wifi", { ssid: ssid, psk: psk }).then(asked).catch(fail);
          });
          row.appendChild(j);
          body.appendChild(row);
        }
        const row = el("div", "btnrow");
        const scan = el("button", null, "SCAN");
        scan.addEventListener("click", () =>
          api("POST", "/api/wifi", { action: "scan" })
            .then(r => { asked(r); setTimeout(load, 4000); }).catch(fail));
        row.appendChild(scan);
        body.appendChild(row);
      };
      const load = () => api("GET", "/api/wifi").then(paint).catch(() =>
        body.appendChild(el("div", "mut", "could not read the Wi-Fi state")));
      // One request accepted: its id is what the next outcome is matched against, and it
      // supersedes any earlier complaint that a request went unanswered.
      const asked = r => { wifiReq = (r && r.id) || null; wifiStuck = null; return load(); };
      load();
    }
    const v = d.versions || {}, ins = d.installed;
    // What the bootstrap installed: the release (or commit) and whether it had local changes.
    const installedRow = ins && ins.describe
      ? ["GATBOX", `${ins.describe}${ins.branch ? " on " + ins.branch : ""}${ins.local_changes ? " (local changes)" : ""}`,
         ins.local_changes ? "warn" : null]
      : ["GATBOX", "not recorded yet: the next bootstrap run records it"];
    const wt = tile("Hardware writes", S.writes ? [
      ["logged", String(S.writes.total)],
      ["last", S.writes.writes[0] ? `${S.writes.writes[0].kind.toUpperCase()} ${S.writes.writes[0].ok ? "" : "STOPPED "}· ${stamp(S.writes.writes[0].epoch)}`
        : "nothing yet", S.writes.writes[0] && !S.writes.writes[0].ok ? "warn" : null],
      ["disk writes", S.writes.store ? null : "logged on the image store: plug it in to list them", "warn"]] : [["log", "couldn't be read", "warn"]]);
    const wb = el("button", null, "WRITES");
    wb.addEventListener("click", () => openWrites(""));
    wt.appendChild(add(el("div", "btnrow"), wb));
    integrityTile(tile);
    tile("Software", [installedRow, ...Object.entries(v).map(([k, x]) => [k, x])]);
    if (d.errors && Object.keys(d.errors).length) tile("Couldn't read", Object.entries(d.errors).map(([k, x]) => [k, x, "warn"]));
    if (!BOX) {                                     // the 7" has no way back from a page it leaves for
      const lk = el("div", "card");
      const a = el("a", null, "Phone view (sessions, PDF, CSV) →"); a.href = "/";
      add(lk, el("h2", null, "Elsewhere"), a);
      G.appendChild(lk);
    }
    $("#sy-kiosk").classList.toggle("hide", !S.local);
  }
  // SYSTEM's Image integrity tile: the sweep's last run, what it found, and SWEEP NOW (the owner, 2026-12-08), which checks every
  // image and CHD, due or not. The Pi's own screen only (the server's write gate); a phone reads the tile.
  function integrityTile(tile) {
    const sw = S.sweep;
    if (!sw) return tile("Image integrity", [["sweep", "couldn't be read", "warn"]]);
    if (!sw.installed) return tile("Image integrity", [["sweep", "not installed yet: the next bootstrap run installs it", "mut"]]);
    const run = sw.run || {}, n = sw.counts || {}, cur = sw.current;
    const rows = [
      ["last sweep", !sw.ran ? "not run yet" : sw.running ? "running now"
        : `${stamp(run.ended || run.started)} · ` + (run.result === "done" ? (run.checked ? `${run.checked} checked` : "nothing was due") : run.why || run.result),
       run.result === "no_store" ? "warn" : null],
      ["now", sw.running && cur ? `checking ${base(cur.image || cur.key || "")}` + (cur.bytes ? ` (${Math.floor(100 * (cur.done || 0) / cur.bytes)} %)` : "") : null, "cy"],
      ["checked", sw.ran ? `${sw.images} image${sw.images === 1 ? "" : "s"}, ${sw.chds} CHD${sw.chds === 1 ? "" : "s"}` : null],
      ["found", sw.ran ? (n.bad ? `${n.bad} failed` : n.warn ? `${n.warn} read error${n.warn === 1 ? "" : "s"}: tried again next run` : "all match") : null,
       n.bad ? "bad" : n.warn ? "warn" : "ok"],
      ...(sw.problems || []).slice(0, 6).map(p => [p.kind === "chd" ? "CHD" : "image", `${base(p.key)}: ${p.words}`, p.level]),
      ["each one", "re-hashed once a week; the sweep looks every 4 hours"],
      ["SWEEP NOW", sw.asked ? "asked: it starts within a few seconds, or when the running one ends" : null, "cy"]];
    const c = tile("Image integrity", rows);
    if (!S.local) { c.appendChild(el("div", "mut", "SWEEP NOW is on the Pi's own screen.")); return c; }
    const b = el("button", null, "SWEEP NOW");
    b.disabled = !!sw.asked;
    b.addEventListener("click", () => api("POST", "/api/disk/sweep", {})
      .then(() => { toast("SWEEP NOW: every image and CHD, at the lowest priority. A disk job pauses it."); loadSystem(); }).catch(fail));
    c.appendChild(add(el("div", "btnrow"), b));
    return c;
  }
  // EXIT KIOSK / SHUT DOWN: this screen only (the server refuses them from anywhere else), hold to confirm
  document.querySelectorAll("#sy-kiosk .hold").forEach(b => {
    let t = null;
    const idle = b.textContent;
    const stop = () => { clearTimeout(t); b.classList.remove("arm"); if (!b.dataset.done) b.textContent = idle; };
    b.style.setProperty("--ms", b.dataset.ms + "ms");
    b.addEventListener("pointerdown", e => {
      e.preventDefault(); b.classList.add("arm"); b.textContent = "KEEP HOLDING…";
      t = setTimeout(() => {
        b.dataset.done = 1;
        b.textContent = b.dataset.act === "exit" ? "CLOSING…" : "SHUTTING DOWN…";
        fetch("/kiosk/" + b.dataset.act, {method: "POST"});
        if (b.dataset.act === "shutdown") $("#kx-off").hidden = false;
      }, +b.dataset.ms);
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach(k => b.addEventListener(k, stop));
  });

  // --- DEVICES + DUMP -----------------------------------------------------------------------
  async function loadDevices() {
    try { S.dev = await api("GET", "/api/devices"); } catch (e) { return; }
    renderNav();
    const d = S.dev;
    if (S.view === "devices") {
      const G = clear($("#dv-grid"));
      const card = (title, lines, cls) => {
        const c = el("div", "card " + (cls || ""));
        c.appendChild(el("h2", null, title));
        lines.forEach(([t, k]) => c.appendChild(el("div", k || null, t)));
        G.appendChild(c);
      };
      const a = d.dmm.adapter, rd = d.dmm.readings;
      card("DMM chain", [[d.dmm.chain, "mut"],
        [a.present ? `adapter ${a.usb_id}${a.tty ? " on " + a.tty : ""}` : "adapter NOT PLUGGED IN", a.present ? "ok" : "bad"],
        [rd.flowing ? `readings flowing · ${modeLabel(rd.mode)}` : "no readings (meter off, or D02 head off the IR window)", rd.flowing ? "ok" : "warn"]]);
      card("T48 programmer", [[d.t48.present ? `connected · USB ${d.t48.usb_id}` : "not plugged in", d.t48.present ? "ok" : "mut"],
                              ["READ and BURN: the DUMP tab", "mut"]]);
      const lg = d.logic || {};
      card("Logic analyzer", [[!lg.present ? "not plugged in" : `${lg.firmware ? "fx2lafw firmware running" : "plugged in (firmware loads at the first scan)"} · USB ${lg.usb_id}`,
                               lg.present ? "ok" : "mut"],
                              ["Captures: the LOGIC tab", "mut"]]);
      const sc = d.scanner;
      card("Barcode scanner", [
        [sc.present ? `Eyoyo EY-H2 · USB ${sc.usb_id}` : "Eyoyo EY-H2 not plugged in", sc.present ? "ok" : "mut"],
        [!sc.daemon ? "gatbox-scand isn't running: scans type into the focused window"
                    : sc.grabbed ? "held by gatbox-scand: scans go to GATBOX, not into windows" : "gatbox-scand waiting for it",
         sc.grabbed ? "ok" : "warn"],
        ...(sc.recent || []).slice(0, 3).map(r => [`${hms(r.at, true)}  ${r.action === "unknown" ? "unknown code " + r.code
                                                     : r.action === "mark" ? "MARK" : r.action === "new" ? "NEW FILE" : r.name || r.code}`, "mut"])]);
      card("Touch panel", [[d.touch.present ? `Waveshare 7" (C) · USB ${d.touch.usb_id}` : "not found", d.touch.present ? "ok" : "warn"]]);
      for (const [t, why] of [["M2K SCOPE", "ADALM2000: not fitted"], ["HUB ARM", "uhubctl port switching: not used (the MEGA4 is a plain hub)"],
                              ["BOARD POWER", "not fitted: GATBOX never powers a board"]])
        card(t, [[why, "mut"]], "notfit");
    }
    if (S.view === "dump") loadDump();
  }

  // --- MANUALS: a machine's documents (fetched, dropped in, uploaded) and its spec sheet -------------------------
  // The spec sheet keeps the manual's numbers as the manual gives them (its words, its page) and this machine's actual
  // values from the field beside them. A manual limit reaches the logger only after CONFIRM, with its page on screen
  // (hard rule 12); an actual only when it's given a window of its own. FOR <machine> like DUMP: reading a machine's
  // manuals never changes the logger's machine.
  const M = {slug: null, name: null, docs: null, sheet: null};
  const mnSlug = () => M.slug || (S.st && S.st.machine) || null;
  const fmtV = v => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(Math.abs(v) >= 10 ? 1 : 2)} V`;
  const fmtW = w => w ? range(w[0], w[1], "V") : "—";
  const srcLabel = s => !s ? "" : s === "actual" ? "this machine's actual" : s.startsWith("manual:") ? "the manual, confirmed"
                          : s === "specs file" ? "specs file" : s;
  const OTHER_RAILS = ["+5V", "+12V", "-5V", "+3.3V", "-12V", "+25V"];
  // SYSTEM's Library tile, the archive's half: how the last sync went, what is waiting, conflicts, and whether both libraries hold
  // the same. Nothing is shown for a deck with no archive configured except one line saying so.
  function syncRows(sy, seeded) {
    if (!sy || !sy.configured) return [["archive", seeded ? "not set up: no archive configured" : "not set up", "mut"]];
    const min = sy.at ? Math.max(0, Math.round((Date.now() / 1000 - sy.at) / 60)) : null, when = min == null ? "never" : min < 1 ? "just now" : `${min} min ago`;
    const rows = [["archive", sy.refused ? "TOKEN REFUSED: a person has to act"
                   : sy.ok ? `synced ${when}${sy.dryrun ? " (a dry run: nothing changed)" : ""}` : `${sy.error || "not reachable"} · last tried ${when}`,
                   sy.ok ? "ok" : "bad"]];
    if (sy.waiting != null) rows.push(["edits waiting", sy.waiting ? `${sy.waiting} to go up at the next sync` : "none", sy.waiting ? "warn" : null]);
    if (sy.files_to_send != null) rows.push(["files moving", `${sy.files_to_send} to send · ${sy.files_to_fetch || 0} to fetch`, sy.files_to_send || sy.files_to_fetch ? "warn" : null]);
    rows.push(["conflicts", sy.conflicts ? `${sy.conflicts}: LIBRARY → CONFLICTS` : "none", sy.conflicts ? "bad" : null]);
    if (sy.identical != null) rows.push(["identical", sy.identical ? "yes: both libraries hold the same" : "not yet", sy.identical ? "ok" : "warn"]);
    return rows;
  }
  async function loadManuals() {
    const B = $("#lb-body"), slug = mnSlug(), seq = LB.seq = (LB.seq || 0) + 1;   // only the newest load draws: two at once doubled cards
    LB.data = null;                                  // fresh each time: a seed or an import from the command line shows at once
    try { await libState(); } catch (e) { LB.data = {seeded: false}; }
    const head = el("div", "card"), row = el("div", "btnrow"), other = el("button", null, "OTHER MACHINE");
    row.style.alignItems = "center";
    other.addEventListener("click", pickManualsMachine);
    add(row, el("b", null, "FOR"), el("span", "chip", slug ? (M.slug ? M.name : (S.st.machine_name || slug)) || slug : "no machine"), other);
    if (M.slug) {
      const back = el("button", null, "CURRENT");
      back.addEventListener("click", () => { M.slug = M.name = null; loadManuals(); });
      row.appendChild(back);
    }
    head.appendChild(row);
    libraryBar(head, slug);
    if (!slug) {
      add(clear(B), head, el("div", "card mut", "No machine set: OTHER MACHINE or ALL GAMES picks one to read (the logger's machine stays as it is)."));
      return;
    }
    let d, s;
    try {
      [d, s] = await Promise.all([api("GET", "/api/manuals/" + encodeURIComponent(slug)), api("GET", "/api/specs/" + encodeURIComponent(slug))]);
    } catch (e) { add(clear(B), head, el("div", "card warn", e.message)); return; }
    if (mnSlug() !== slug || seq !== LB.seq) return;  // another machine was picked meanwhile, or a newer load is drawing
    M.docs = d; M.sheet = s;
    add(clear(B), head, specCard(slug, s, d), docsCard(slug, d));
    const g = LB.data && LB.data.seeded ? gameOf(slug) : null;
    if (g) {
      const ic = await imagesCard(g);
      if (ic && mnSlug() === slug && seq === LB.seq) B.appendChild(ic);
    }
    const dc = await diskImagesForGame(g, slug);
    if (dc && mnSlug() === slug && seq === LB.seq) B.appendChild(dc);
  }
  async function pickManualsMachine() {
    let R, O;
    try { [R, O] = await Promise.all([api("GET", "/api/roster"), api("GET", "/api/manuals")]); } catch (e) { return fail(e); }
    const pick = await pickFrom("Whose manuals?", R.machines.map(m => {
      const n = (O.machines[m.slug] || {}).docs || 0;
      return {key: m.slug, title: m.name, find: [m.name.toLowerCase(), m.slug],
              sub: `${m.slug} · ${n ? `${n} document${n > 1 ? "s" : ""}` : "no documents yet"}`};
    }), mnSlug());
    if (!pick) return;
    M.slug = pick; M.name = (R.machines.find(m => m.slug === pick) || {}).name || pick;
    loadManuals();
  }
  // --- LIBRARY: the games (docs/plans/2026-11-03-phase-b-library.md, B4) -----------------------------------------------
  // Once the deck is seeded the library holds every game: documents, limits, facts, the MAME set. This view reads a game
  // through the machine-keyed calls above (a game's key works wherever a machine's slug does), and ADD GAME / EDIT change
  // the game itself. A key is the title as a slug and is permanent, so ADD GAME shows it before saving. Editing is the 7"
  // only; a phone reads. Before the seed, none of this shows and the view is each machine's manuals as it always was.
  const LB = {data: null};
  async function libState() {
    if (!LB.data) LB.data = await api("GET", "/api/library");
    return LB.data;
  }
  const gameOf = slug => ((LB.data && LB.data.games) || []).find(g => g.key === slug || g.machines.some(m => m.slug === slug));
  const docsLine = g => g.fetched ? `${g.fetched} manual${g.fetched > 1 ? "s" : ""}` : "NO MANUAL";
  function libraryBar(head, slug) {
    const d = LB.data;
    if (!d || !d.seeded) {
      head.appendChild(el("div", "mut lb-note", BOX ? "The game library isn't set up yet: these are each machine's own manuals."
        : "The game library isn't set up on this Pi yet, so this is each machine's own manuals. gatbox-library seed --plan starts it."));
      return;
    }
    const g = slug ? gameOf(slug) : null, row = el("div", "btnrow");
    row.style.cssText = "align-items:center;margin-top:8px";
    const btn = (label, cls, f, off) => { const b = el("button", cls, label); b.disabled = !!off; b.addEventListener("click", f); return b; };
    add(row, btn(`ALL GAMES (${d.count})`, null, () => pickGame(false)),
        btn(`MISSING (${d.missing})`, d.missing ? "warn" : null, () => pickGame(true), !d.missing),
        d.conflicts ? btn(`CONFLICTS (${d.conflicts})`, "warn", loadConflicts) : null,
        d.from_hubs && S.local ? btn(`FROM THE HUBS (${d.from_hubs})`, "warn", fromHubs) : null);
    if (S.local) add(row, btn("+ ADD GAME", null, addGame), btn("EDIT GAME", null, () => editGame(g), !g),
                     slug && !g ? btn("FIND GAME (MAME)", "primary", () => findGame(slug)) : null,
                     g ? btn("FIND A MANUAL", g.missing ? "primary" : null, () => findManual(g)) : null,
                     g && !g.mame ? btn("SET MAME SET", null, () => setMame(g)) : null);
    head.appendChild(row);
    const info = el("div", "lb-game");
    if (g) {
      add(info, el("b", null, g.title), el("span", "mut", ` ${[g.mfr, g.year].filter(Boolean).join(" ")} · key ${g.key}${g.mame ? " · MAME " + g.mame : ""} · ${docsLine(g)}`
          + (g.machines.length ? ` · machines: ${g.machines.map(m => m.name).join(", ")}` : " · no machine")),
          g.conflicts ? conflictBadge(g.conflicts) : null);
      if (g.why && g.missing) info.appendChild(el("div", "warn", "Why no manual: " + g.why));
    } else if (slug) {
      info.appendChild(el("div", "warn", `${machineName(slug)} has no game in the library yet. ` + (S.local ? "FIND GAME (MAME) searches MAME's list; ALL GAMES picks one; + ADD GAME types it in."
                                                                                                      : "Pick it on the Pi's own screen.")));
    }
    head.appendChild(info);
  }
  async function pickGame(onlyMissing) {
    let d;
    try { d = await libState(); } catch (e) { return fail(e); }
    const games = d.games.filter(g => !onlyMissing || g.missing);
    const pick = await pickFrom(onlyMissing ? `Missing a manual (${games.length})` : `Which game? (${games.length})`, games.map(g => ({
      key: g.key, title: g.title, find: [g.title.toLowerCase(), g.key, (g.mfr || "").toLowerCase()],
      sub: [g.mfr, g.year].filter(Boolean).join(" ") + (onlyMissing ? ` · ${g.why || "no reason noted"}` : ` · ${docsLine(g)}`)
           + (g.machines.length ? "" : " · no machine") + (g.conflicts ? ` · CONFLICT${g.conflicts > 1 ? ` ×${g.conflicts}` : ""}` : ""),
      subCls: g.missing || g.conflicts ? "warn" : null})), (gameOf(mnSlug()) || {}).key);
    if (!pick) return;
    const g = games.find(x => x.key === pick), cur = mnSlug();
    if (S.local && cur && !gameOf(cur)) {
      const how = await choose(g.title, `${machineName(cur)} has no game yet. Open ${g.title}, or use it for ${machineName(cur)}?`,
                               [["use", `USE IT FOR ${machineName(cur).toUpperCase()}`, true], ["open", "JUST OPEN IT"]]);
      if (!how) return;
      if (how === "use") return linkMachine(cur, g.key, g.title);
    }
    M.slug = g.primary; M.name = g.title;
    loadManuals();
  }
  const machineName = slug => (M.slug === slug ? M.name : null) || (S.st && S.st.machine === slug && S.st.machine_name) || slug;
  async function linkMachine(slug, key, title) {
    try {
      await api("POST", `/api/library/games/${encodeURIComponent(key)}/machines`, {slug});
      toast(`${machineName(slug)} now uses ${title}`);
    } catch (e) { fail(e); }
    LB.data = null;
    loadManuals();
  }
  // FIND GAME: MAME's own list (offline), for a machine the library has no game for. A hit becomes a game (with its MAME
  // set noted for a dump to settle) and is linked to the machine; a game already in the library is just linked.
  async function findGame(slug) {
    const q = await keypad({title: "Search MAME's list for this game's title", max: 60, value: machineName(slug)});
    if (!q) return;
    let r;
    try { r = await api("GET", "/api/library/titles?q=" + encodeURIComponent(q)); } catch (e) { return fail(e); }
    if (!r.built) return toast(r.why, "warn", 8000);
    if (!r.results.length) return toast(`Nothing in MAME's list for "${q}". + ADD GAME types it in (pinball, and games MAME lacks).`, "warn", 7000);
    const pick = await pickFrom(`MAME: ${r.count} for "${q}"`, r.results.map(x => ({
      key: x.set, title: x.title, find: [x.desc.toLowerCase(), x.set],
      sub: `${[x.mfr, x.year].filter(Boolean).join(" ")} · set ${x.set}${x.clone_of ? ` (clone of ${x.clone_of})` : ""}${x.in_library ? ` · already in the library` : ""}`,
      subCls: x.in_library ? "warn" : null})));
    if (!pick) return;
    const x = r.results.find(y => y.set === pick);
    if (x.in_library) {
      const ok = await choose(`${x.title} is in the library`, `Use it for ${machineName(slug)}?`, [["ok", `USE IT FOR ${machineName(slug).toUpperCase()}`, true]]);
      if (ok) linkMachine(slug, x.in_library, x.title);
      return;
    }
    const ok = await choose(`Add ${x.title}`, `Its key will be ${x.key}: its permanent ID in the library. MAME set ${x.clone_of || x.set}. ` +
                            `Then ${machineName(slug)} uses it.`, [["ok", "ADD IT AND USE IT", true]]);
    if (!ok) return;
    try {
      const body = {title: x.title, mfr: x.mfr, kind: "video", key: x.key, mame_set: x.clone_of || x.set};
      if (x.year) body.year = x.year;
      const g = await api("POST", "/api/library/games", body);
      await api("POST", `/api/library/games/${encodeURIComponent(g.key)}/machines`, {slug});
      toast(`ADDED ${g.title} · key ${g.key} · ${machineName(slug)} uses it`);
    } catch (e) { fail(e); }
    LB.data = null;
    loadManuals();
  }
  // SET MAME SET: a game that has no MAME set gets one from MAME's own list (the audit, 2026-11-17: carnevil was made without
  // one, and nothing on screen could add it). The ROM-list job then builds its chips and disks; MAME CHECK reads those.
  async function setMame(g) {
    const q = await keypad({title: `Search MAME's list for ${g.title}`, max: 60, value: g.title});
    if (!q) return;
    let r;
    try { r = await api("GET", "/api/library/titles?q=" + encodeURIComponent(q)); } catch (e) { return fail(e); }
    if (!r.built) return toast(r.why, "warn", 8000);
    if (!r.results.length) return toast(`Nothing in MAME's list for "${q}".`, "warn", 7000);
    const pick = await pickFrom(`MAME: ${r.count} for "${q}"`, r.results.map(x => ({
      key: x.set, title: x.title, find: [x.desc.toLowerCase(), x.set],
      sub: `${[x.mfr, x.year].filter(Boolean).join(" ")} · set ${x.set}${x.clone_of ? ` (clone of ${x.clone_of})` : ""}${x.in_library ? ` · already ${x.in_library}'s` : ""}`,
      subCls: x.in_library ? "warn" : null})));
    if (!pick) return;
    const x = r.results.find(y => y.set === pick);
    const ok = await choose(`${g.title}: MAME set ${x.clone_of || x.set}`, `${x.desc}. A dump of one of its chips settles which version.`,
                           [["ok", "SET IT", true]]);
    if (!ok) return;
    try {
      await api("PUT", `/api/library/games/${encodeURIComponent(g.key)}/mame`, {set: x.set});
      toast(`${g.title}: MAME set ${x.clone_of || x.set}`);
    } catch (e) { fail(e); }
    LB.data = null;
    loadManuals();
  }
  // FIND A MANUAL: archive.org, through the manuals service (B8). The Pi's own screen only. The service does the searching and
  // the downloading as its own user; this asks, waits for each answer, and offers the next choice: the items, then the PDFs in
  // one, then what kind of document it is. A finished download becomes the game's document in the library.
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  async function manualWait(id, seconds) {
    const end = Date.now() + seconds * 1000;
    while (Date.now() < end) {
      await sleep(1500);
      let m;
      try { m = await api("GET", "/api/library/manual"); } catch (e) { continue; }
      if (m.status && m.status.job === id && (m.status.state === "done" || m.status.state === "stopped")) return m.status;
    }
    return null;
  }
  async function findManual(g) {
    const base = `/api/library/games/${encodeURIComponent(g.key)}/manual/`;
    const q = await keypad({title: "Search archive.org for a manual: words from its title", max: 80, value: g.title});
    if (!q) return;
    let id;
    try { id = (await api("POST", base + "search", {query: q})).id; } catch (e) { return fail(e); }
    toast("Searching archive.org…", null, 20000);
    let st = await manualWait(id, 60);
    if (!st) return toast("archive.org didn't answer in time: is the Pi online?", "warn", 8000);
    if (st.state === "stopped") return toast("The search failed: " + st.error, "bad", 9000);
    if (!st.candidates.length) return toast(`Nothing on archive.org with "${q}" in its title: try fewer words.`, "warn", 8000);
    const item = await pickFrom(`archive.org: ${st.candidates.length} for "${q}"`, st.candidates.map(c => ({
      key: c.identifier, title: c.title, find: [c.title.toLowerCase(), c.identifier.toLowerCase()],
      sub: `${c.identifier}${c.downloads ? ` · ${c.downloads} downloads` : ""}`})));
    if (!item) return;
    const title = st.candidates.find(c => c.identifier === item).title;
    try { id = (await api("POST", base + "files", {identifier: item})).id; } catch (e) { return fail(e); }
    toast("Looking inside it…", null, 20000);
    st = await manualWait(id, 60);
    if (!st) return toast("archive.org didn't answer in time.", "warn", 8000);
    if (st.state === "stopped") return toast("Couldn't list that item: " + st.error, "bad", 9000);
    if (!st.files.length) return toast("That item has no PDF in it: pick another.", "warn", 8000);
    let file = st.files[0];
    if (st.files.length > 1) {
      const pick = await pickFrom("Which PDF?", st.files.map(f => ({key: f.name, title: f.name, find: [f.name.toLowerCase()],
                                                                   sub: `${(f.size / 1e6).toFixed(1)} MB`})));
      if (!pick) return;
      file = st.files.find(f => f.name === pick);
    }
    const mb = (file.size / 1e6).toFixed(1);
    const kind = await choose(`${file.name}`, `${mb} MB, from archive.org's "${title}". It goes into ${g.title}'s documents. What is it?`,
                              [["manual", "MANUAL", true], ["schematics", "SCHEMATICS"], ["parts", "PARTS"], ["other", "OTHER"]]);
    if (!kind) return;
    try { id = (await api("POST", base + "fetch", {identifier: item, file: file.name, title, kind})).id; } catch (e) { return fail(e); }
    toast(`Downloading ${file.name} (${mb} MB)…`, null, 10000);
    st = await manualWait(id, 1200);
    if (!st) return toast("Still downloading: it shows in the documents when it's done.", "warn", 8000);
    if (st.state === "stopped") return toast("The download failed: " + st.error, "bad", 10000);
    LB.data = null;
    const L = st.limits || {};
    toast(`FETCHED ${st.title}: ${st.pages} page${st.pages === 1 ? "" : "s"}` +
          (L.found ? ` · ${L.found} rail limit${L.found === 1 ? "" : "s"} read off it: check them on the spec sheet` : L.pages ? " · no rail limits found in it" : ""), "", 9000);
    if (S.view === "library") loadManuals();
  }
  // FROM THE HUBS: a hub machine's key that might be a game the library has under another key. SAME AS keeps the hub's key as a
  // retired key pointing at that game (the apps follow it); ADD AS NEW makes the game. Plainly new keys never wait here.
  async function fromHubs() {
    let r;
    try { r = await api("GET", "/api/library/hubgames"); } catch (e) { return fail(e); }
    for (const e of r.waiting) {
      const who = e.machines.map(m => `${m.name} (${m.hub})`).join(", ");
      const opts = e.similar.map((s, i) => [s.key, `SAME AS ${s.title}`, i === 0]).concat([["new", "ADD AS NEW"]]);
      const as = await choose(`The hub calls it ${e.key}`,
        `${who}: its hub names the game "${e.key}", which the library hasn't got. The library has ` +
        `${e.similar.map(s => `${s.title} (key ${s.key})`).join(", ")}, which may be the same game.`, opts);
      if (!as) break;
      try {
        await api("POST", `/api/library/hubgames/${encodeURIComponent(e.key)}`, {as});
        toast(as === "new" ? `ADDED ${e.title} · key ${e.key}` : `${e.key} is now ${e.similar.find(s => s.key === as).title}`);
      } catch (err) { fail(err); }
    }
    LB.data = null;
    loadManuals();
  }
  async function addGame() {
    const cur = mnSlug(), orphan = cur && !gameOf(cur) ? cur : null;       // the machine in view, if it has no game yet
    const title = await keypad({title: "The game's title", max: 120});
    if (!title) return;
    const kind = await choose(`${title}: what kind of game?`, "A pinball's key starts with pin-.",
                              [["video", "VIDEO", true], ["pinball", "PINBALL"], ["other", "OTHER"]]);
    if (!kind) return;
    const mfr = await keypad({title: "Maker (empty if you don't know)", max: 120});
    if (mfr == null) return;
    const year = await keypad({title: "Year (empty if you don't know)", number: true, max: 4});
    if (year == null) return;
    let key;
    try {
      key = (await api("GET", `/api/library/key?title=${encodeURIComponent(title)}&kind=${kind}&mfr=${encodeURIComponent(mfr)}&year=${year}`)).key;
    } catch (e) { return fail(e); }
    const ok = await choose(`Key: ${key}`, `This is ${title}'s permanent ID in the library. It never changes, even if you fix the title later.`,
                            [["ok", "ADD IT", true]]);
    if (!ok) return;
    const body = {title, kind, mfr, key};
    if (/^\d{4}$/.test(year)) body.year = +year;
    try {
      const g = await api("POST", "/api/library/games", body);
      LB.data = null;
      toast(`ADDED ${g.title} · key ${g.key}`);
      if (orphan && await choose(`Use ${g.title} for ${machineName(orphan)}?`, `${machineName(orphan)} has no game yet.`,
                                 [["use", `USE IT FOR ${machineName(orphan).toUpperCase()}`, true]])) return linkMachine(orphan, g.key, g.title);
      M.slug = g.key; M.name = g.title;
      loadManuals();
    } catch (e) { fail(e); }
  }
  async function editGame(g, then) {              // `then`: where to go after (a conflict's EDIT returns to the conflict)
    if (!g) return;
    const what = await choose(`Edit ${g.title}`, `Key ${g.key} stays as it is.`,
                              [["title", "TITLE"], ["mfr", "MAKER"], ["year", "YEAR"], ["notes", "NOTES"]]);
    if (!what) return;
    const cur = what === "year" ? (g.year ? String(g.year) : "") : (g[what] || "");
    const v = await keypad({title: {title: "Title", mfr: "Maker", year: "Year", notes: "Notes about the game"}[what], value: cur,
                            number: what === "year", max: {title: 120, mfr: 120, year: 4, notes: 2000}[what], keep: what === "notes"});
    if (v == null) return;
    const body = {rev: g.rev};
    if (what === "year") { if (v && !/^\d{4}$/.test(v)) return toast("A year has four digits", "warn"); body.year = v ? +v : null; }
    else body[what] = v;
    try {
      await api("PUT", `/api/library/games/${encodeURIComponent(g.key)}`, body);
      LB.data = null;
      toast(`${g.title}: ${what} saved`);
      (then || loadManuals)();
    } catch (e) { fail(e); LB.data = null; (then || loadManuals)(); }
  }
  // --- CONFLICTS: the deck and the archive both changed a record (docs/plans/2026-11-04-phase-d-archive.md, D4) ----------
  // gatbox-sync never overwrites either side: it keeps the record with both versions and what they started from. Here each
  // one is BEFORE / THIS DECK / THE ARCHIVE with the fields that differ lit, and she keeps one version (or, for a game,
  // EDITs the deck's first). The choice is a note for the sync (POST /api/library/conflicts/resolve) that applies it on its
  // next run, and only if both sides still hold what she was looking at. The Pi's own screen only; a phone reads.
  const CONFLICT_KIND = {game: "GAME", document: "DOCUMENT", fact: "FACT", rail_limit: "LIMIT", mame: "MAME SET", rom_list: "ROM LIST", rom_image: "ROM IMAGE"};
  const conflictBadge = n => {
    const b = el("button", "mini warn", n > 1 ? `CONFLICT ×${n}` : "CONFLICT");
    b.style.marginLeft = "10px";
    b.addEventListener("click", loadConflicts);
    return b;
  };
  const keepWord = k => k === "deck" ? "THIS DECK'S" : "THE ARCHIVE'S";
  const whoWhen = side => {
    if (!side) return txt("nothing");
    if (side.deleted) return txt("REMOVED");
    const at = side.at ? new Date(side.at * 1000).toISOString().slice(0, 10) : "";
    if (!side.by) return txt(at || "changed");
    return add(el("span"), pv(side.by), at ? txt(" · " + at) : null);       // a person's name: PRIVACY covers it
  };
  function conflictSummary(c) {
    if (c.deck && c.deck.deleted) return "this deck removed it; the archive changed it";
    if (c.archive && c.archive.deleted) return "the archive removed it; this deck changed it";
    const n = c.fields.filter(f => f.differs).length;
    return n ? `${n} field${n > 1 ? "s" : ""} differ: ${c.fields.filter(f => f.differs).map(f => f.label).slice(0, 4).join(", ")}` : "both changed it";
  }
  async function loadConflicts() {
    const B = $("#lb-body");
    let d;
    try { d = await api("GET", "/api/library/conflicts"); } catch (e) { return fail(e); }
    const head = el("div", "card"), row = el("div", "btnrow");
    const back = el("button", null, "◂ LIBRARY");
    back.addEventListener("click", () => { LB.data = null; loadManuals(); });
    add(row, back);
    add(head, row, el("h2", null, `Conflicts (${d.count})`),
        el("div", "mut", d.count ? "The deck and the archive both changed these since they last agreed. Nothing has been overwritten on either side: open one and keep a version."
                                 : "None. The deck and the archive agree, or the sync hasn't found a difference."));
    const list = el("div", "card");
    for (const c of d.conflicts) {
      const b = el("button", "row");
      add(b, el("b", null, c.name + " "), el("span", "badge warn", CONFLICT_KIND[c.kind] || c.kind.toUpperCase()),
          c.chosen ? el("span", "badge ok", `KEEPING ${keepWord(c.chosen)} · APPLIES AT THE NEXT SYNC`) : null,
          el("div", "mut", conflictSummary(c)));
      b.addEventListener("click", () => openConflict(c.key));
      list.appendChild(b);
    }
    add(clear(B), head, d.count ? list : null);
  }
  async function openConflict(key) {
    let d;
    try { d = await api("GET", "/api/library/conflicts"); } catch (e) { return fail(e); }
    const c = d.conflicts.find(x => x.key === key);
    if (!c) { toast("That conflict is gone: the deck and the archive agree now.", null, 5000); return loadConflicts(); }
    const act = await sheet(`CONFLICT · ${c.name}`, (pane, done) => {
      const row = el("div", "btnrow"), btn = (label, cls, k) => { const b = el("button", cls, label); b.addEventListener("click", () => done(k)); return b; };
      if (S.local) add(row, btn("KEEP THIS DECK'S", c.chosen === "deck" ? "primary" : null, "deck"), btn("KEEP THE ARCHIVE'S", c.chosen === "archive" ? "primary" : null, "archive"),
                       c.editable ? btn("EDIT THIS DECK'S", null, "edit") : null);
      pane.appendChild(row);
      pane.appendChild(el("div", S.local ? "mut" : "warn", S.local
        ? "Both changed this since they last agreed, so neither was kept automatically. KEEP puts that version on both sides at the next sync." + (c.editable ? " EDIT changes this deck's version first." : "")
        : "Settle conflicts on the Pi's own screen."));
      if (c.chosen) pane.appendChild(el("div", "ok", `Chosen: ${keepWord(c.chosen)} version. The sync applies it on its next run.`));
      for (const [side, label] of [["deck", "THIS DECK"], ["archive", "THE ARCHIVE"]])
        if (c[side] && c[side].deleted) pane.appendChild(el("div", "warn", `${label} REMOVED IT.`));
      const t = el("table", "t cf-t"), hr = el("tr");
      for (const h of ["", c.base ? "BEFORE" : "BEFORE (not known)", "THIS DECK", "THE ARCHIVE"]) hr.appendChild(el("th", null, h));
      t.appendChild(hr);
      const who = el("tr", "cf-who");
      add(who, el("td"), el("td", "mut", c.base ? "what both held" : "no earlier agreement"), add(el("td", "mut"), whoWhen(c.deck)), add(el("td", "mut"), whoWhen(c.archive)));
      t.appendChild(who);
      for (const f of c.fields) {
        const tr = el("tr"), cell = (v, lit, changed) => {
          const td = el("td", lit ? "cf-lit" : null);
          td.appendChild(el("span", v == null ? "mut" : null, v == null ? "(removed)" : v));
          if (changed) td.appendChild(el("div", "cf-tag", "CHANGED"));
          return td;
        };
        add(tr, el("td", "rail", f.label), el("td", "mut", f.base == null ? "—" : f.base), cell(f.deck, f.differs, f.deck_changed), cell(f.archive, f.differs, f.archive_changed));
        t.appendChild(tr);
      }
      if (!c.fields.length) t.appendChild(el("tr", null, "")).appendChild(el("td", "mut", "No field to compare: one side removed it."));
      const wrap = el("div"); wrap.style.overflowX = "auto"; wrap.appendChild(t);
      pane.appendChild(wrap);
    });
    if (act === "edit") {
      const dd = c.deck_data || {};
      return editGame({key: c.id, title: dd.title || c.name, mfr: dd.mfr || "", year: dd.year, notes: dd.notes || "", rev: c.deck.rev}, () => openConflict(key));
    }
    if (act === "deck" || act === "archive") {
      try {
        const r = await api("POST", "/api/library/conflicts/resolve", {key: c.key, keep: act, deck: c.deck_state, archive: c.archive_state});
        toast(`${c.name}: keeping ${keepWord(act)} version. ${r.note}`, null, 6000);
      } catch (e) { fail(e); }
    }
    loadConflicts();
  }
  // --- CHECK: one dump against MAME, the game's chips, her images and the machine's earlier dumps (B6) -----------------
  // The server does the comparing (GET /api/library/check) and says each result in words and a level; this draws them and,
  // on the 7", the marks: KNOWN GOOD, KNOWN BAD, UNMARK. Nothing here sends anything anywhere.
  const CHECK_AGAINST = {mame: "AGAINST MAME", game: "THE GAME'S CHIPS", images: "YOUR IMAGES", machine: "THIS MACHINE'S EARLIER DUMPS"};
  const imageOf = path => String(path || "").split("/").slice(-2).join("/");
  function checkButton(image, label) {
    const b = el("button", "mini", label || "CHECK ▸");
    b.addEventListener("click", () => openCheck(image));
    return b;
  }
  async function openCheck(image) {
    let j;
    try { j = await api("GET", "/api/library/check?image=" + encodeURIComponent(image)); } catch (e) { return fail(e); }
    const act = await sheet(`CHECK ${j.label}`, (pane, done) => {
      pane.appendChild(el("div", "mut", `${j.part || "chip"} · ${j.size.toLocaleString("en-US")} bytes · SHA-1 ${j.sha1.slice(0, 8)} · ${j.date || "no date"}`));
      for (const c of j.checks) {
        const row = el("div", "ck-row");
        add(row, el("span", "badge " + c.level, c.word), el("b", null, " " + CHECK_AGAINST[c.against]), el("div", "mut", c.detail));
        pane.appendChild(row);
      }
      if (S.local && j.library) {
        const row = el("div", "btnrow");
        for (const [k, t] of [["good", "KNOWN GOOD"], ["bad", "KNOWN BAD"], ["unknown", "UNMARK"]]) {
          const b = el("button", j.mark.verdict === k && k !== "unknown" ? "on" : null, t);
          b.disabled = k === "unknown" && j.mark.verdict === "unknown";
          b.addEventListener("click", () => done(k));
          row.appendChild(b);
        }
        pane.appendChild(row);
      } else if (!j.library) pane.appendChild(el("div", "mut", "Marks and the game's chips need the game library: it isn't set up yet."));
    });
    if (!act) return;
    let note = j.mark.note;
    if (act !== "unknown") {
      note = await keypad({title: "Note (optional): where it came from, what it was checked against", max: 200, value: j.mark.note || ""});
      if (note == null) return openCheck(image);
    }
    try {
      await api("POST", `/api/library/images/${j.sha256}/mark`, {verdict: act, note: act === "unknown" ? "" : note});
      toast(act === "unknown" ? "Mark removed" : `${j.label}: marked ${act === "good" ? "KNOWN GOOD" : "KNOWN BAD"}`);
    } catch (e) { fail(e); }
    openCheck(image);
    if (S.view === "library") loadManuals();
  }
  async function imagesCard(g) {
    let r;
    try { r = await api("GET", `/api/library/games/${encodeURIComponent(g.key)}/images`); } catch (e) { return null; }
    const c = el("div", "card");
    c.appendChild(el("h2", null, `ROM images (${r.images.length})`));
    if (!r.images.length) { c.appendChild(el("div", "mut", "None yet: every chip dumped from a machine of this game lands here.")); return c; }
    for (const i of r.images) {
      const b = el("button", "row");
      const lvl = {good: ["KNOWN GOOD", "ok"], bad: ["KNOWN BAD", "bad"], unknown: ["NOT MARKED", "mut"]}[i.verdict];
      add(b, el("b", null, (i.label || i.sha1.slice(0, 8)) + " "), el("span", "badge " + lvl[1], lvl[0]),
          el("div", "mut", `${i.size.toLocaleString("en-US")} bytes · SHA-1 ${i.sha1.slice(0, 8)}${i.match === true ? " · MAME knows it" : i.match === false ? " · NO MATCH in MAME" : ""}${i.note ? " · " + i.note : ""}`));
      if (i.image) b.addEventListener("click", () => openCheck(i.image));
      else b.disabled = true;
      c.appendChild(b);
    }
    return c;
  }
  // Drive images in the image store read for this game's machines (the owner, 2026-11-16: "No disk image." on California Speed's page).
  // A READ files an image under the machine it was read for; this lists those for every machine of the game (and the game's own key).
  // On the Pi's own screen a row opens it in DISK → FILES.
  async function diskImagesForGame(g, slug) {
    let r;
    try { r = await api("GET", "/api/disk/images"); } catch (e) { return null; }
    const mine = new Set([slug, ...(g ? [g.key, ...g.machines.map(m => m.slug)] : [])]);
    const imgs = (r.images || []).filter(i => mine.has(i.machine));
    const c = el("div", "card");
    c.appendChild(el("h2", null, `Drive images (${r.mounted === false ? "?" : imgs.length})`));
    if (r.mounted === false) { c.appendChild(el("div", "mut", "The image store isn't plugged in: its drive images show here when it is.")); return c; }
    if (!imgs.length) { c.appendChild(el("div", "mut", "None in the image store: DISK → READ files a drive or card read for this machine here.")); return c; }
    for (const i of imgs) {
      const b = el("button", "row");
      add(b, el("b", null, i.label || base(i.image)),
          el("div", "mut", `${GB(i.bytes)} · ${(i.media || "").toUpperCase()} · ${stamp(i.started)}${i.source ? " · from " + i.source : ""} · SHA-1 ${(i.sha1 || "").slice(0, 8)}`));
      if (S.local) b.addEventListener("click", () => { show("disk"); K.mode = "files"; fbIndexLoad(); fbOpenImage(i); });
      else b.disabled = true;
      c.appendChild(b);
    }
    if (S.local) c.appendChild(el("div", "mut", "Tap one to look inside it (DISK → FILES)."));
    return c;
  }
  const pageUrl = (slug, file, page, w) => `/manual/${encodeURIComponent(slug)}/${encodeURIComponent(file)}/${page}.png?w=${w}`;
  function specCard(slug, s, d) {
    const c = el("div", "card"), docOf = id => d.docs.find(x => x.id === id), mach = s.machine !== false;   // a bare game has no actuals
    c.appendChild(el("h2", null, "Spec sheet"));
    foldText(c, "HOW THIS WORKS", "The manual's numbers as the manual gives them (p.N opens the page), and this machine's actual " +
             "values from the field beside them. A manual limit sets the logger's window only once you CONFIRM it; an " +
             "actual only if you give it a window of its own.");
    const cite = x => {
      const doc = docOf(x.doc), b = el("button", "cite", `p.${x.page} ▸`);
      b.disabled = !doc;
      b.addEventListener("click", () => openViewer(slug, doc, x.page));
      return b;
    };
    const buttons = (...bs) => { const r = el("div", "btnrow"); bs.forEach(b => b && r.appendChild(b)); return r; };
    const btn = (label, cls, f) => { const b = el("button", "mini" + (cls ? " " + cls : ""), label); b.addEventListener("click", f); return b; };
    if (!s.rails.length && !s.facts.length) c.appendChild(el("div", "mut", "Nothing read off the manuals yet."));
    if (s.rails.length) {
      const wrap = el("div"), t = el("table", "t spec-t"), hr = el("tr");
      wrap.style.overflowX = "auto";
      for (const h of mach ? ["RAIL", "THE MANUAL", "ACTUAL · THIS MACHINE", "WINDOW IN USE"] : ["RAIL", "THE MANUAL", "WINDOW IN USE"]) hr.appendChild(el("th", null, h));
      t.appendChild(hr);
      for (const r of s.rails) {
        const man = el("td"), act = el("td");
        if (!r.manual.length && !r.file) man.appendChild(el("span", "mut", "not in the manuals"));
        for (const m of r.manual) {
          const line = el("div", "specline");
          add(line, el("b", null, fmtW([m.lo, m.hi])), cite(m));
          if (m.confirmed) add(line, el("span", "badge ok", "✓ CONFIRMED"),
                               btn("UNDO", "", () => specCall("DELETE", `/api/specs/${encodeURIComponent(slug)}/confirm`, {rail: r.rail}, `${r.rail}: confirm taken back`)));
          else line.appendChild(btn("CONFIRM", "primary", () => confirmLimit(slug, r, m, docOf(m.doc))));
          man.appendChild(line);
          if (m.quote) man.appendChild(el("div", "quote", `“${m.quote}” · ${m.title}`));
        }
        if (r.file) man.appendChild(el("div", "mut", `specs file: ${fmtW(r.file.window)}${r.file.source ? " · " + r.file.source : ""}`));
        if (r.actual) add(act, el("b", null, fmtV(r.actual.value)),
                          r.actual.window ? el("div", null, `own window ${fmtW(r.actual.window)}`) : null,
                          r.actual.note ? el("div", "quote", r.actual.note) : null,
                          el("div", "mut", `${r.actual.from === "meter" ? "from the meter" : "typed"} · ${(r.actual.date || "").slice(0, 10)}`));
        act.appendChild(buttons(btn(r.actual ? "EDIT" : "SET ACTUAL", "", () => setRailActual(slug, r)),
                                r.actual ? btn("CLEAR", "", () => specCall("DELETE", `/api/actuals/${encodeURIComponent(slug)}`, {rail: r.rail}, `${r.rail}: actual cleared`)) : null));
        const tr = el("tr");
        add(tr, el("td", "rail", r.rail.replace("-", "−")), man, mach ? act : null,
            el("td", r.window ? "ok" : "mut", r.window ? `${fmtW(r.window)} · ${srcLabel(r.source)}` : "the profile's"));
        t.appendChild(tr);
      }
      wrap.appendChild(t);
      c.appendChild(wrap);
    }
    // READ LIMITS: what the manuals job read off the documents, each waiting for the owner's look at the page (hard rule 12)
    const found = s.found || [];
    if (found.length || (s.found_notes || []).length) {
      const box = el("div", "found");
      box.appendChild(el("h3", null, `Read off the manuals (${found.length}): check each on its page`));
      for (const x of found) {
        const line = el("div", "specline");
        add(line, el("span", "rail", x.rail.replace("-", "−")), el("b", null, " " + fmtW([x.lo, x.hi]) + " "), cite(x),
            x.how === "ocr" ? el("span", "tag warn", "READ BY OCR: CHECK THE NUMBERS") : null,
            btn("CONFIRM", "primary", () => confirmFound(slug, x, docOf(x.doc))),
            btn("NOT THIS", "", () => specCall("DELETE", `/api/specs/${encodeURIComponent(slug)}/found`, {sig: x.sig}, `${x.rail} ${fmtW([x.lo, x.hi])}: set aside`)));
        box.appendChild(line);
        box.appendChild(el("div", "quote", `“${x.quote}” · ${x.title}`));
      }
      for (const n of s.found_notes || []) box.appendChild(el("div", "mut", n));
      c.appendChild(box);
    }
    if (s.facts.length) {
      const wrap = el("div"), t = el("table", "t spec-t"), hr = el("tr");
      wrap.style.overflowX = "auto";
      for (const h of mach ? ["", "THE MANUAL", "ACTUAL · THIS MACHINE"] : ["", "THE MANUAL"]) hr.appendChild(el("th", null, h));
      t.appendChild(hr);
      for (const f of s.facts) {
        const man = el("td"), act = el("td"), tr = el("tr");
        if (f.value != null) { add(man, el("span", null, f.value + " "), f.page ? cite(f) : null); if (f.quote) man.appendChild(el("div", "quote", `“${f.quote}”`)); }
        else man.appendChild(el("span", "mut", "not in the manuals"));
        if (f.actual) add(act, el("b", null, f.actual.value), f.actual.note ? el("div", "quote", f.actual.note) : null);
        act.appendChild(buttons(btn(f.actual ? "EDIT" : "SET ACTUAL", "", () => setFactActual(slug, f.what, f.actual)),
                                f.actual ? btn("CLEAR", "", () => specCall("DELETE", `/api/actuals/${encodeURIComponent(slug)}`, {fact: f.what}, `${f.what}: actual cleared`)) : null));
        add(tr, el("td", "rail", f.what), man, mach ? act : null);
        t.appendChild(tr);
      }
      wrap.appendChild(t);
      c.appendChild(wrap);
    }
    const have = new Set(s.rails.map(r => r.rail));
    if (S.local && s.library && d.docs.length) c.appendChild(buttons(btn("READ LIMITS", "", () => readLimits(s.library, d.docs))));
    if (mach) c.appendChild(buttons(
      btn("+ ACTUAL FOR A RAIL", "", async () => {
        const rail = await pickFrom("Which rail?", OTHER_RAILS.filter(r => !have.has(r)).map(r => ({key: r, title: r.replace("-", "−"), sub: "", find: [r]})));
        if (rail) setRailActual(slug, {rail, manual: [], actual: null, window: null});
      }),
      btn("+ ACTUAL FACT", "", () => setFactActual(slug, null, null))));
    return c;
  }
  // READ LIMITS on a document already here: the manuals job reads every page (OCR for a scanned one), then the proposals show
  async function readLimits(key, docs) {
    let doc = docs[0];
    if (docs.length > 1) {
      const pick = await pickFrom("Read the rail limits off which document?", docs.map(x => ({key: x.id, title: x.title, find: [x.title.toLowerCase()],
                                                                                       sub: `${x.pages} page${x.pages === 1 ? "" : "s"}`})));
      if (!pick) return;
      doc = docs.find(x => x.id === pick);
    }
    let id;
    try { id = (await api("POST", `/api/library/games/${encodeURIComponent(key)}/limits/read`, {doc_id: doc.id})).id; } catch (e) { return fail(e); }
    toast(`Reading the rail limits off ${doc.title}: a scanned manual is read by OCR, which takes minutes…`, null, 15000);
    const st = await manualWait(id, 1200);
    if (!st) return toast("Still reading: the proposals show on the spec sheet when it's done.", "warn", 8000);
    if (st.state === "stopped") return toast("Couldn't read it: " + st.error, "bad", 9000);
    const L = st.limits || {};
    toast(`${doc.title}: ${L.found || 0} limit${L.found === 1 ? "" : "s"} found on ${L.pages} page${L.pages === 1 ? "" : "s"}` +
          (L.ocr_pages ? ` (${L.ocr_pages} read by OCR)` : ""), L.found ? "" : "warn", 8000);
    if (S.view === "library") loadManuals();
  }
  async function confirmFound(slug, x, doc) {
    const ok = await sheet(`CONFIRM ${x.rail} ${fmtW([x.lo, x.hi])}?`, (pane, done) => {
      pane.appendChild(el("div", null, `${x.title}, page ${x.page}: “${x.quote}”. ` +
        (x.how === "ocr" ? "This page was read by OCR, which can misread a digit: check the numbers on the page. " : "Check it on the page. ") +
        `Once confirmed, it's this machine's ${x.rail} window in the logger (unless an actual of its own says otherwise).`));
      if (doc) { const box = el("div", "pagebox"), im = el("img"); im.src = pageUrl(slug, doc.file, x.page, 1200); box.appendChild(im); pane.appendChild(box); }
      const row = el("div", "btnrow"), y = el("button", "primary", "CONFIRM"), n = el("button", null, "CANCEL");
      y.addEventListener("click", () => done(true)); n.addEventListener("click", () => done(false));
      add(row, y, n); pane.appendChild(row);
    });
    if (ok) specCall("POST", `/api/specs/${encodeURIComponent(slug)}/found`, {sig: x.sig}, `${x.rail} ${fmtW([x.lo, x.hi])} confirmed from ${x.title} p.${x.page}`);
  }
  async function specCall(method, path, body, msg) {
    try {
      const r = await api(method, path, body);
      toast(msg + (r.new_file ? " · new file started" : ""));
      if (S.view === "library") loadManuals();
    } catch (e) { fail(e); }
  }
  // CONFIRM: the page itself on screen, the manual's words, then the owner's say-so
  async function confirmLimit(slug, r, m, doc) {
    const ok = await sheet(`CONFIRM ${r.rail} ${fmtW([m.lo, m.hi])}?`, (pane, done) => {
      pane.appendChild(el("div", null, `${m.title}, page ${m.page}: “${m.quote || ""}”. Check it on the page. Once confirmed, ` +
                                       `it's this machine's ${r.rail} window in the logger (unless an actual of its own says otherwise).`));
      if (doc) { const box = el("div", "pagebox"), im = el("img"); im.src = pageUrl(slug, doc.file, m.page, 1200); box.appendChild(im); pane.appendChild(box); }
      const row = el("div", "btnrow"), y = el("button", "primary", "CONFIRM"), n = el("button", null, "CANCEL");
      y.addEventListener("click", () => done(true)); n.addEventListener("click", () => done(false));
      add(row, y, n);
      pane.appendChild(row);
    });
    if (ok) specCall("POST", `/api/specs/${encodeURIComponent(slug)}/confirm`, {rail: r.rail, doc: m.doc, page: m.page},
                     `${r.rail} confirmed from ${m.title} p.${m.page}`);
  }
  // Phase 8: AS-FOUND / AS-LEFT for a machine whose hub takes jobs. "during" exists at the hub but isn't offered here.
  const phaseText = p => ({as_found: "AS-FOUND", as_left: "AS-LEFT"})[p] || "";
  async function askPhase(title, text) {          // -> "as_found" | "as_left" | "" (no phase) | null (cancelled)
    const cur = S.st && S.st.phase;
    const k = await choose(title, text, [["as_found", "AS-FOUND", cur === "as_found"], ["as_left", "AS-LEFT", cur === "as_left"],
                                         ["none", "NO PHASE", !cur]]);
    return k === null ? null : (k === "none" ? "" : k);
  }
  function choose(title, text, options) {           // [[key, label, primary?], ...] -> key or null
    return sheet(title, (pane, done) => {
      pane.appendChild(el("div", null, text));
      const row = el("div", "btnrow");
      for (const [k, label, primary] of options) { const b = el("button", primary ? "primary" : null, label); b.addEventListener("click", () => done(k)); row.appendChild(b); }
      const n = el("button", null, "CANCEL");
      n.addEventListener("click", () => done(null));
      row.appendChild(n);
      pane.appendChild(row);
    });
  }
  // an actual value from the field: the live reading (this machine, the right rail, logging) or typed; then whether
  // it gets a window of its own; then a note. The manual's numbers are never touched.
  async function setRailActual(slug, r) {
    const neg = r.rail.startsWith("-"), cur = r.actual;
    const live = logging() && S.last && S.last.mode === "VDC" && S.last.v != null && slug === (S.st && S.st.machine) && (S.last.v < 0) === neg;
    let v = null, from = "typed";
    if (live) {
      const how = await choose(`Actual ${r.rail} on this machine`, "What it really runs at, measured in the field. The manual's numbers stay as they are.",
                               [["live", `USE THE LIVE READING ${fmtV(S.last.v)}`, true], ["type", "TYPE IT"]]);
      if (!how) return;
      if (how === "live") { v = S.last.v; from = "meter"; }
    }
    if (v == null) {
      const t = await keypad({title: `Actual ${r.rail} on this machine, in volts`, number: true, max: 8, value: cur ? String(cur.value) : ""});
      if (!t) return;
      v = parseFloat(t);
      if (!isFinite(v)) return toast("Not a number", "bad");
    }
    const opts = [["none", "NO OWN WINDOW", !(cur && cur.window)], ["set", "SET ITS OWN WINDOW"]];
    if (cur && cur.window) opts.unshift(["same", `KEEP ITS OWN ${fmtW(cur.window)}`, true]);
    const own = await choose(`${r.rail}: a window of its own?`,
                             `Now: ${r.window ? fmtW(r.window) + " (" + srcLabel(r.source) + ")" : "the profile's window"}. Give it one of its own ` +
                             "if it runs outside that on purpose (a boosted +5V), so it doesn't read HIGH all night.", opts);
    if (!own) return;
    let win = own === "same" ? cur.window : null;
    if (own === "set") {
      const lo = await keypad({title: `${r.rail} window for this machine: low (V)`, number: true, max: 8});
      const hi = lo ? await keypad({title: `${r.rail} window for this machine: high (V)`, number: true, max: 8}) : null;
      if (!lo || !hi) return;
      win = [parseFloat(lo), parseFloat(hi)];
    }
    const note = await keypad({title: "Note (optional): why, what was done", max: 200, value: cur ? cur.note : ""});
    if (note == null) return;
    specCall("PUT", `/api/actuals/${encodeURIComponent(slug)}`, {rail: r.rail, value: v, window: win, note, from},
             `${r.rail} actual: ${fmtV(v)}${win ? " · own window " + fmtW(win) : ""}`);
  }
  async function setFactActual(slug, what, cur) {
    if (!what) { what = await keypad({title: "What is it? (e.g. MONITOR, FUSE F2, POWER SUPPLY)", max: 60}); if (!what) return; }
    const v = await keypad({title: `${what}: what this machine actually has`, max: 120, value: cur ? cur.value : ""});
    if (!v) return;
    const note = await keypad({title: "Note (optional)", max: 200, value: cur ? cur.note : ""});
    if (note == null) return;
    specCall("PUT", `/api/actuals/${encodeURIComponent(slug)}`, {fact: what, value: v, note}, `${what}: ${v}`);
  }
  function docsCard(slug, d) {
    const c = el("div", "card");
    c.appendChild(el("h2", null, `Documents (${d.docs.length})`));
    if (d.note) c.appendChild(el("div", "warn", d.note));
    if (!d.docs.length) c.appendChild(el("div", "mut", d.why ? `None here: ${d.why}` : "None here yet."));
    for (const x of d.docs) {
      const b = el("button", "row doc");
      add(b, el("b", null, x.title + " "), el("span", "tag cy", x.kind.toUpperCase()),
          el("div", "mut", `${x.pages} page${x.pages === 1 ? "" : "s"} · ${(x.bytes / 1e6).toFixed(1)} MB` +
                           (x.added === "upload" ? " · uploaded" : x.added === "folder" ? " · added by hand" : "")));
      b.addEventListener("click", () => openViewer(slug, x, 1));
      c.appendChild(b);
    }
    if (d.not_fetched.length)
      c.appendChild(el("div", "mut", `On the list, not on the Pi yet: ${d.not_fetched.map(x => x.title).join(" · ")} (gatbox-manuals fetch)`));
    const row = el("div", "btnrow");
    row.style.cssText = "align-items:center;margin-top:8px";
    if (S.local) row.appendChild(el("span", "mut", `ADD PDF: from your phone (this tab, same button), or copy it into /srv/gatbox/manuals/${slug}/ on the Pi.`));
    else {
      const inp = el("input"), b = el("button", null, "ADD PDF");
      inp.type = "file"; inp.accept = "application/pdf,.pdf"; inp.className = "hide";
      b.addEventListener("click", () => inp.click());
      inp.addEventListener("change", () => { if (inp.files[0]) uploadPdf(slug, inp.files[0]); });
      add(row, b, inp, el("span", "mut", `a PDF, up to ${Math.round(d.upload_max / 1048576)} MB`));
    }
    c.appendChild(row);
    return c;
  }
  async function uploadPdf(slug, file) {
    const title = await keypad({title: "What is it? (e.g. OPERATORS MANUAL, CPU BOARD SCHEMATIC)", max: 120, value: file.name.replace(/\.pdf$/i, "")});
    if (title == null) return;
    const kind = await pickFrom("What kind of document?", (M.docs.kinds || ["yours"]).map(k => ({key: k, title: k.toUpperCase(), sub: "", find: [k]})), "manual");
    if (!kind) return;
    toast(`Uploading ${file.name}…`, "", 120000);
    try {
      const r = await fetch(`/api/manuals/${encodeURIComponent(slug)}?title=${encodeURIComponent(title)}&kind=${encodeURIComponent(kind)}`,
                            {method: "POST", headers: {"Content-Type": "application/pdf"}, body: file});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || "HTTP " + r.status);
      toast(`Added ${d.title} (${d.pages} pages)`);
      loadManuals();
    } catch (e) { fail(e); }
  }

  // the viewer: one page as an image drawn by the Pi (no PDF plugin on the kiosk), fit to width; drag pans, pinch or
  // +/− zoom (the kiosk runs --disable-pinch, so the page does its own), a sideways swipe at fit turns the page,
  // double tap zooms in / back to fit. The next page is fetched ahead; a sharper image comes when zoomed in.
  const V = {slug: null, doc: null, page: 1, z: 1, tx: 0, ty: 0, ptrs: new Map(), pinch: null, drag: null, w: 0, lastTap: 0, url: null};
  const snapW = px => [800, 1200, 1600, 2400].find(w => w >= px) || 2400;
  function openViewer(slug, doc, page) {
    if (!doc) return toast("That document isn't on the Pi yet", "warn");
    Object.assign(V, {slug, doc, page: Math.max(1, Math.min(page || 1, doc.pages || 1)), z: 1, tx: 0, ty: 0, w: 0, url: null, titles: null, notes: null, copy: null});
    $("#vw-search").classList.remove("hide");
    $("#viewer").classList.remove("vw-priv");
    $("#vw-title").textContent = doc.title;
    const a = $("#vw-pdf");
    a.href = `/manual/${encodeURIComponent(slug)}/${encodeURIComponent(doc.file)}`;
    a.classList.toggle("hide", S.local || BOX);
    $("#vw-img").removeAttribute("src"); $("#vw-img").dataset.url = "";
    $("#viewer").classList.remove("hide");
    vwLoad();
  }
  // A photo or a PDF from inside a stored image (FILES): the same viewer, with its pages drawn by gatbox-browse. urlFn(page, width)
  // is the preview address; there is no search and no PDF link for these.
  // opts.titles: a name for each page (a folder's photos are the pages, and the title follows the photo); opts.start: the page to open on
  function openFileViewer(title, pages, urlFn, opts) {
    const o = opts || {};
    V.copy = o.copy || null;                                           // FILES: the item to copy for a page (or null)
    Object.assign(V, {slug: null, doc: {title, pages}, page: o.start || 1, z: 1, tx: 0, ty: 0, w: 0, url: urlFn, titles: o.titles || null,
                      notes: o.notes || null});
    $("#viewer").classList.add("vw-priv");                              // PRIVACY: its pictures and names are covered
    $("#vw-title").textContent = o.titles ? o.titles[V.page - 1] : title;
    $("#vw-pdf").classList.add("hide");
    $("#vw-search").classList.add("hide");
    $("#vw-img").removeAttribute("src"); $("#vw-img").dataset.url = "";
    $("#viewer").classList.remove("hide");
    vwLoad();
  }
  function vwLoad() {
    const st = $("#vw-stage"), img = $("#vw-img");
    const w = snapW(st.clientWidth * (window.devicePixelRatio || 1) * V.z);
    $("#vw-page").textContent = `${V.page} / ${V.doc.pages}`;
    if (V.titles) $("#vw-title").textContent = V.titles[V.page - 1];
    $("#vw-copy").classList.toggle("hide", !V.copy);
    const note = V.notes ? V.notes[Math.min(V.page, V.notes.length) - 1] : "";           // a deleted file's warning follows its page
    $("#vw-note").textContent = note || "";
    $("#vw-note").classList.toggle("hide", !note);
    $("#vw-prev").disabled = V.page <= 1; $("#vw-next").disabled = V.page >= V.doc.pages;
    if (w > V.w || img.dataset.page !== String(V.page)) {
      V.w = Math.max(w, img.dataset.page === String(V.page) ? V.w : 0);
      const addr = p => V.url ? V.url(p, V.w) : pageUrl(V.slug, V.doc.file, p, V.w);
      const url = addr(V.page);
      $("#vw-wait").textContent = "drawing the page…";
      $("#vw-wait").classList.remove("hide");
      img.onload = () => { $("#vw-wait").classList.add("hide"); vwClamp(); vwApply(); };
      img.onerror = () => { $("#vw-wait").textContent = "couldn't draw this page"; };
      img.dataset.url = url; img.dataset.page = String(V.page); img.src = url;
      if (V.page < V.doc.pages) new Image().src = addr(V.page + 1);
    }
    vwApply();
  }
  function vwClamp() {
    const st = $("#vw-stage"), img = $("#vw-img"), W = st.clientWidth, H = st.clientHeight;
    const h = (img.naturalWidth ? img.naturalHeight / img.naturalWidth * W : H) * V.z;
    V.tx = Math.min(0, Math.max(W - W * V.z, V.tx));
    V.ty = Math.min(0, Math.max(Math.min(0, H - h), V.ty));
  }
  const vwApply = () => { $("#vw-img").style.transform = `translate(${V.tx}px,${V.ty}px) scale(${V.z})`; };
  function vwGo(p) {
    if (!V.doc || p < 1 || p > V.doc.pages) return;
    Object.assign(V, {page: p, z: 1, tx: 0, ty: 0, w: 0});
    vwLoad();
  }
  function vwZoom(f, cx, cy) {                       // about a point on the stage
    const z = Math.max(1, Math.min(6, V.z * f)), k = z / V.z;
    V.tx = cx - (cx - V.tx) * k; V.ty = cy - (cy - V.ty) * k; V.z = z;
    vwClamp(); vwApply();
    clearTimeout(vwZoom.t); vwZoom.t = setTimeout(vwLoad, 250);    // a sharper image once the zooming stops
  }
  (function () {
    const st = $("#vw-stage"), mid = () => { const p = [...V.ptrs.values()]; return [(p[0].x + p[1].x) / 2, (p[0].y + p[1].y) / 2, Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y)]; };
    const at = e => { const r = st.getBoundingClientRect(); return {x: e.clientX - r.left, y: e.clientY - r.top}; };
    st.addEventListener("pointerdown", e => {
      st.setPointerCapture(e.pointerId); V.ptrs.set(e.pointerId, at(e));
      if (V.ptrs.size === 2) { const [cx, cy, d] = mid(); V.pinch = {cx, cy, d: d || 1, z: V.z}; V.drag = null; }
      else if (V.ptrs.size === 1) { const p = at(e); V.drag = {x: p.x, y: p.y, tx: V.tx, ty: V.ty, t: Date.now()}; }
    });
    st.addEventListener("pointermove", e => {
      if (!V.ptrs.has(e.pointerId)) return;
      V.ptrs.set(e.pointerId, at(e));
      if (V.pinch && V.ptrs.size >= 2) { const [cx, cy, d] = mid(); vwZoom(V.pinch.z * d / V.pinch.d / V.z, cx, cy); }
      else if (V.drag) { const p = at(e); V.tx = V.drag.tx + (V.z > 1 ? p.x - V.drag.x : 0); V.ty = V.drag.ty + p.y - V.drag.y; vwClamp(); vwApply(); }
    });
    const up = e => {
      if (!V.ptrs.has(e.pointerId)) return;
      const p = at(e), dr = V.drag;
      V.ptrs.delete(e.pointerId);
      if (V.ptrs.size < 2) V.pinch = null;
      if (dr && V.ptrs.size === 0) {
        const dx = p.x - dr.x, dy = p.y - dr.y;
        if (V.z === 1 && Math.abs(dx) > 80 && Math.abs(dx) > 2 * Math.abs(dy) && Date.now() - dr.t < 700) vwGo(V.page + (dx < 0 ? 1 : -1));
        else if (Math.abs(dx) < 10 && Math.abs(dy) < 10) {
          if (Date.now() - V.lastTap < 350) { if (V.z > 1) { V.z = 1; V.tx = V.ty = 0; vwApply(); } else vwZoom(2.5, p.x, p.y); V.lastTap = 0; }
          else V.lastTap = Date.now();
        }
      }
      if (V.ptrs.size === 0) V.drag = null;
    };
    st.addEventListener("pointerup", up); st.addEventListener("pointercancel", up);
    st.addEventListener("wheel", e => {
      e.preventDefault();
      const p = at(e);
      if (e.ctrlKey) vwZoom(e.deltaY > 0 ? 0.8 : 1.25, p.x, p.y);
      else { V.ty -= e.deltaY; V.tx -= e.deltaX; vwClamp(); vwApply(); }
    }, {passive: false});
    $("#vw-prev").addEventListener("click", () => vwGo(V.page - 1));
    $("#vw-next").addEventListener("click", () => vwGo(V.page + 1));
    $("#vw-in").addEventListener("click", () => vwZoom(1.5, st.clientWidth / 2, st.clientHeight / 2));
    $("#vw-out").addEventListener("click", () => vwZoom(1 / 1.5, st.clientWidth / 2, st.clientHeight / 2));
    $("#vw-fit").addEventListener("click", () => { V.z = 1; V.tx = V.ty = 0; vwApply(); });
    $("#vw-close").addEventListener("click", () => $("#viewer").classList.add("hide"));
    $("#vw-copy").addEventListener("click", () => {                      // close the viewer, and ask on the FILES screen behind it
      const item = V.copy && V.copy(V.page);
      if (!item) return;
      $("#viewer").classList.add("hide");
      fbCopyAsk(item);
    });
    $("#vw-page").addEventListener("click", async () => {
      const n = await keypad({title: `Go to page (1 to ${V.doc.pages})`, number: true, max: 5});
      if (n) vwGo(parseInt(n, 10));
    });
    $("#vw-search").addEventListener("click", async () => {
      const q = await keypad({title: `Search ${V.doc.title} (e.g. VOLT, FUSE, U12)`, max: 60});
      if (!q) return;
      let r;
      try { r = await api("GET", `/api/manuals/${encodeURIComponent(V.slug)}/search?file=${encodeURIComponent(V.doc.file)}&q=${encodeURIComponent(q)}`); }
      catch (e) { return fail(e); }
      if (!r.hits.length) return toast(r.text ? `"${q}": not in this document` : "This document has no text to search (a scan without OCR)", "warn", 6000);
      const p = await pickFrom(`"${q}": ${r.hits.length} page${r.hits.length > 1 ? "s" : ""}`,
                               r.hits.map(h => ({key: String(h.page), title: `p.${h.page}${h.count > 1 ? ` (${h.count}×)` : ""}`, sub: h.snippet, find: [String(h.page)]})), String(V.page));
      if (p) vwGo(parseInt(p, 10));
    });
    document.addEventListener("keydown", e => {
      if ($("#viewer").classList.contains("hide") || !$("#sheet").classList.contains("hide")) return;
      if (e.key === "ArrowRight" || e.key === "PageDown") vwGo(V.page + 1);
      else if (e.key === "ArrowLeft" || e.key === "PageUp") vwGo(V.page - 1);
      else if (e.key === "Escape") $("#viewer").classList.add("hide");
    });
    window.addEventListener("resize", () => { if (!$("#viewer").classList.contains("hide")) { vwClamp(); vwApply(); } });
  })();

  // --- ROM CHIPS (MAME): the machine's MAME set, every chip, ticked when the archive has a dump with its SHA-1 ------
  // (built at install from the Pi's own MAME: hashes only). A version switch when MAME knows several (revisions,
  // regions); it starts on the version the dumps match best. The pick is kept in this page's memory only.
  const KB = n => n >= 1048576 ? `${n / 1048576} MB` : `${n / 1024} KB`;
  const famsFor = n => (D.fams || []).filter(f => (f.bytes || []).includes(n));
  async function families() {
    if (!D.fams) { try { D.fams = (await api("GET", "/api/dump/parts")).families; } catch (e) { return []; } }
    return D.fams;
  }
  async function mameList(slug) {
    const j = await api("GET", "/api/mame/" + encodeURIComponent(slug));
    S.mameVer = S.mameVer || {};
    return [j, j.versions.find(x => x.name === (S.mameVer[slug] || j.default)) || j.versions[0]];
  }
  async function mameSection(c, slug, folded) {      // folded: inside the 7"'s ROM CHIPS fold, which is its title
    if (!folded) c.appendChild(el("h3", null, "ROM chips (MAME)"));
    const box = el("div");
    c.appendChild(box);
    let j, v;
    try { [j, v] = await mameList(slug); await families(); } catch (e) { box.appendChild(el("div", "mut", e.message)); return; }
    if (!v) {
      box.appendChild(el("div", j.status === "missing" ? "warn" : "mut", (j.status === "none" ? "Not in MAME: " : "") + (j.why || "No MAME set.")));
      return;
    }
    const head = el("div", "btnrow"), vb = el("button", null, `${v.name} ▸`);
    head.style.alignItems = "center";
    vb.disabled = j.versions.length < 2;
    vb.addEventListener("click", async () => {
      const pick = await pickFrom(`Which version? (${j.versions.length} in MAME ${j.mame || ""})`, j.versions.map(x => ({
        key: x.name, title: x.desc, find: [x.desc.toLowerCase(), x.name],
        sub: `${x.name}${x.parent ? " · parent" : ""} · ${x.mfr} ${x.year} · ${x.dumped} of ${x.roms.length} dumped`})), v.name);
      if (pick) { S.mameVer[slug] = pick; loadMachine(); }
    });
    add(head, vb, el("span", null, `${v.desc} · ${v.mfr} ${v.year}`),
        el("span", "badge " + (v.dumped ? "ok" : "mut"), `${v.dumped} OF ${v.roms.length} DUMPED`),
        j.status === "check" ? el("span", "badge warn", "CHECK") : null);
    box.appendChild(head);
    if (j.status === "check" && j.why) box.appendChild(el("div", "warn", "Match not confirmed: " + j.why + " A dump from the board settles it."));
    if (j.versions.length > 1) box.appendChild(el("div", "mut", `MAME knows ${j.versions.length} versions: tap ${v.name} ▸ to switch.`));
    const wrap = el("div");
    wrap.style.overflowX = "auto";
    const t = el("table", "t chips-t"), hr = el("tr");
    for (const h of ["", "CHIP", "SIZE", "CRC", "SHA-1", "ON THE BOARD"]) hr.appendChild(el("th", null, h));
    t.appendChild(hr);
    for (const r of v.roms) {
      const tr = el("tr"), d = r.dumped[0], fam = famsFor(r.size).map(f => f.label).join(" or ");
      const name = el("td");
      add(name, el("b", null, r.name), d ? el("div", "ok", `← ${d.label}${d.machine !== slug ? ` (archived under ${d.machine})` : ""}`) : null,
          d ? checkButton(`${d.machine}/${d.file}`) : null);
      add(tr, el("td", d ? "ok" : "mut", d ? "✓" : "·"), name,
          el("td", null, KB(r.size) + (fam ? ` · ${fam}` : "")), el("td", null, r.crc || "—"),
          el("td", r.sha1 ? null : "warn", r.sha1 ? r.sha1.slice(0, 8) : (r.status === "nodump" ? "no known dump" : "no hash")),
          el("td", "mut", (r.region || "") + (r.bios ? ` · BIOS ${r.bios}` : "")));
      t.appendChild(tr);
    }
    for (const dk of v.disks) {
      const tr = el("tr");
      add(tr, el("td", "mut", "▣"), el("td", null, dk.name), el("td", "mut", "hard disk / CD image: not a T48 job"),
          el("td"), el("td", null, (dk.sha1 || "").slice(0, 8)), el("td", "mut", dk.region || ""));
      t.appendChild(tr);
    }
    wrap.appendChild(t);
    box.appendChild(wrap);
  }

  // --- LOGIC: the logic analyzer. web/dash/logic.js draws the tab; this is its way into the dashboard (the API, the toast,
  // the pickers and the keyboard, the current machine). gatbox-logic.service does the capturing; nothing here opens the analyzer.
  let LG = null;
  function onLogic(st) {
    S.logic = st;
    renderNav();
    if (LG) LG.event(st);
  }
  // A roster machine, or (with none) "no machine": {slug, name}, {slug: "", name: "unassigned"}, or null for CLOSE.
  async function pickMachine(title, none) {
    let R;
    try { R = await api("GET", "/api/roster"); } catch (e) { fail(e); return null; }
    const items = (none ? [{key: window.GLogic.NONE, title: "NO MACHINE", sub: "filed under unassigned", find: ["no machine", "unassigned"]}] : [])
      .concat(R.machines.map(m => ({key: m.slug, title: m.name, sub: m.slug, find: [m.name.toLowerCase(), m.slug]})));
    const k = await pickFrom(title, items, null);
    if (k == null) return null;
    if (k === window.GLogic.NONE) return {slug: "", name: "unassigned"};
    const m = R.machines.find(m => m.slug === k);
    return m ? {slug: m.slug, name: m.name} : null;
  }
  function logicTab() {
    if (!LG) LG = window.GLogic.mount($("#v-logic"), {
      BOX, api, toast, choose, keypad, pickFrom, pickMachine,
      machine: () => S.st && S.st.machine ? {slug: S.st.machine, name: S.st.machine_name || S.st.machine} : null,
      nav: st => { if (st) { S.logic = st; renderNav(); } },
      sheetOpen: () => !$("#sheet").classList.contains("hide"),
      record: id => openRecord("logic", id),             // a capture's RECORD (LOGIC v3, C2)
    });
    return LG;
  }

  // --- DUMP (M7): part → label → DUMP → result. gatbox-web queues it; gatbox-dump.service does the reading. -----
  // READ only reads. BURN (below) is the one chip write on this screen: a burn profile for the part, a BLANK CHECK, then a
  // hold on the Pi's own screen (hard rule 6).
  const D = {part: null, label: null, family: null, parts: null, fams: null, st: null, chip: null, run: {}, profs: null, bprofile: null};
  async function loadDump() {
    D.open = null;                                   // the machine's open orders are asked afresh each time the tab opens
    try {
      const [st, pl, pr] = await Promise.all([api("GET", "/api/dump"), D.fams ? null : api("GET", "/api/dump/parts"),
                                              api("GET", "/api/burn/profiles")]);
      D.st = st; D.profs = pr;
      if (pl) D.fams = pl.families;
    } catch (e) { return fail(e); }
    renderDump();
  }
  function onDump(st) { D.st = st; if (S.view === "dump") renderDump(); }
  function dumpReq(extra) {
    const body = Object.assign({part: D.part, label: D.label}, D.machine ? {machine: D.machine} : {}, D.order ? {order: D.order} : {},
                               runBody(), extra || {});
    return api("POST", "/api/dump", body).then(() => { runSent(); toast(`DUMP queued: ${D.part} · ${D.label}`); }).catch(fail);
  }
  // RUN: the bench's words for the job's run folder in the archive (the IC17 rules, 2026-12-16): who is at the bench, the
  // board's revision, where this is in the video, and notes. OPERATOR and BOARD REV stay for the next job (a tech does
  // several in a row); VIDEO and NOTES are this job's, cleared once it is queued.
  const RUN_FIELDS = [["operator", "OPERATOR", "Who is at the bench", 60], ["board_rev", "BOARD REV", "The board's revision, as printed on it", 40],
                      ["video_at", "VIDEO", "Where this is in the video (e.g. clip 2 at 05:42)", 40], ["notes", "NOTES", "Notes for this job", 500]];
  const short = v => v.length > 22 ? v.slice(0, 20) + "…" : v;
  const runBody = () => Object.keys(D.run).length ? {run: Object.assign({}, D.run)} : {};
  const runSent = () => { delete D.run.video_at; delete D.run.notes; };
  function runRow(p) {
    const row = el("div", "btnrow");
    row.style.cssText = "align-items:center;margin-top:6px";
    row.appendChild(el("b", null, "RUN"));
    for (const [k, t, title, max] of RUN_FIELDS) {
      const v = D.run[k], b = el("button", v ? "on" : null);
      if (v) add(b, txt(t + ": "), k === "operator" ? pv(short(v)) : txt(short(v)));   // a person's name: PRIVACY covers it
      else b.textContent = t;
      b.addEventListener("click", async () => {
        const x = await keypad({title, max, value: D.run[k] || ""});
        if (x === null) return;
        if (x) D.run[k] = x; else delete D.run[k];
        renderDump();
      });
      row.appendChild(b);
    }
    p.appendChild(row);
  }
  // The run, after the job: its folder's name, and what the bench says happened next. On the Pi's own screen a tap records
  // POWER-ON or WARM RESET with its result (the video's time asked, and optional), and NOTE takes words. The job appends
  // each line (gatbox-web only reads the archive); the list is read back from the run itself. Power stays manual (hard rule 8).
  const EVENT = {"power-on": "POWER-ON", "warm-reset": "WARM RESET", note: "NOTE"};
  function runPanel(c, rid) {
    if (!rid) return;
    const box = el("div");
    box.style.marginTop = "10px";
    const list = el("div");
    add(box, el("h3", null, "RUN " + rid), list);
    const n = (D.st || {}).note;
    if (n && n.run === rid && n.state === "stopped") box.appendChild(el("div", "warn", "The last note wasn't saved: " + (n.error || "")));
    api("GET", "/api/dump/run/" + encodeURIComponent(rid)).then(r => {
      clear(list);
      if (!r.events.length) list.appendChild(el("div", "mut", "Nothing noted yet. Power the board on by hand, then say how it went."));
      for (const e of r.events)
        list.appendChild(el("div", e.result === "works" ? "ok" : e.result === "fails" ? "bad" : "mut",
                            [(EVENT[e.event] || e.event) + (e.result ? " " + e.result.toUpperCase() : ""), e.notes,
                             e.video_at ? "video " + e.video_at : null].filter(Boolean).join(" · ")));
    }).catch(e => { clear(list); list.appendChild(el("div", "warn", "The run can't be read: " + e.message)); });
    if (S.local) {
      const row = el("div", "btnrow");
      const ev = (t, event, result) => { const b = el("button", null, t); b.addEventListener("click", () => runEvent(rid, event, result)); row.appendChild(b); };
      ev("POWER-ON WORKS", "power-on", "works"); ev("POWER-ON FAILS", "power-on", "fails");
      ev("WARM RESET WORKS", "warm-reset", "works"); ev("WARM RESET FAILS", "warm-reset", "fails");
      ev("NOTE", "note");
      box.appendChild(row);
    }
    c.appendChild(box);
  }
  async function runEvent(rid, event, result) {
    const body = {run: rid, event};
    if (result) body.result = result;
    if (event === "note") {
      const v = await keypad({title: "A note for this run", max: 500});
      if (!v) return;
      body.notes = v;
    } else {
      const v = await keypad({title: `${EVENT[event]} ${result.toUpperCase()}: where is it in the video? (SAVE empty to skip)`, max: 40});
      if (v === null) return;
      if (v) body.video_at = v;
    }
    if (D.run.operator) body.operator = D.run.operator;
    try {
      await api("POST", "/api/dump/note", body);
      toast(`${EVENT[event]}${result ? " " + result.toUpperCase() : ""}: noted in run ${rid}`);
    } catch (e) { fail(e); }
  }
  // FOR ORDER: the order this dump or burn is for, listed on that order at the hub. The hubs never guess a link, so it is
  // the machine's one open order when there is exactly one (a tap clears it), a pick when there are several, and nothing
  // when there are none (the row isn't there). Open orders are the cached ones, as of the last sync.
  function orderRow(p, slug) {
    if (!slug) return;
    if (D.orderFor !== slug) { D.orderFor = slug; D.order = null; D.orderPicked = false; D.open = null; }
    const row = el("div", "btnrow");
    row.style.cssText = "align-items:center;margin-top:6px";
    p.appendChild(row);
    const draw = () => {
      clear(row);
      const open = D.open || [];
      row.style.display = open.length ? "" : "none";
      const cur = open.find(o => o.id === D.order);
      const b = el("button", cur ? "on" : null, cur ? `FOR ORDER #${cur.id} ✕` : "FOR ORDER: NONE");
      b.addEventListener("click", async () => {
        if (cur) { D.order = null; D.orderPicked = true; return draw(); }
        const k = await choose("FOR WHICH ORDER?", "It is listed on that order at the hub, with the image.",
                               [...open.map(o => [String(o.id), `#${o.id} ${String(o.issue || "").slice(0, 40)}`]), ["none", "NO ORDER"]]);
        if (k === null) return;
        D.orderPicked = true; D.order = k === "none" ? null : Number(k);
        draw();
      });
      row.appendChild(b);
      if (cur) row.appendChild(el("span", "mut", String(cur.issue || "").slice(0, 60)));
    };
    if (D.open) return draw();
    api("GET", "/api/orders/open?machine=" + encodeURIComponent(slug)).then(r => {
      if (D.orderFor !== slug) return;
      D.open = r.open || [];
      if (D.open.length === 1 && !D.orderPicked) D.order = D.open[0].id;
      if (!D.open.some(o => o.id === D.order)) D.order = null;
      draw();
    }).catch(() => {});
  }
  async function pickDumpMachine() {
    let R;
    try { R = await api("GET", "/api/roster"); } catch (e) { return fail(e); }
    const pick = await sheet("Which machine is this chip from?", (pane, done) => {
      let q = "";
      const field = el("div", "kp-field"), list = el("div", "picklist");
      const draw = () => {
        field.textContent = q || "type to filter"; field.appendChild(el("span", "cur"));
        clear(list);
        const Q = q.toLowerCase();
        for (const m of R.machines.filter(m => !Q || m.name.toLowerCase().includes(Q) || m.slug.includes(Q)).slice(0, 60)) {
          const b = el("button", "row");
          add(b, el("b", null, m.name), el("div", "mut", m.slug));
          b.addEventListener("click", () => done(m));
          list.appendChild(b);
        }
      };
      const keys = el("div", "keys");
      for (const k of "QWERTYUIOPASDFGHJKL⌫ZXCVBNM-0123456789") {
        const b = el("button", null, k);
        b.addEventListener("click", () => { q = k === "⌫" ? q.slice(0, -1) : q + k; draw(); });
        keys.appendChild(b);
      }
      S.kd = e => { if (e.key === "Backspace") q = q.slice(0, -1); else if (e.key.length === 1) q += e.key; else return; draw(); };
      document.addEventListener("keydown", S.kd);
      add(pane, field, list, keys);
      draw();
    });
    if (pick) { D.machine = pick.slug; D.machineName = pick.name; D.chip = null; renderDump(); }
  }
  // WHICH CHIP?: the machine's MAME chips, not yet dumped first. Picking one fills the label with its printed name
  // (MAME's name before the board location: epr-15781c.ic18 -> EPR-15781C) and marks the family tiles of its size.
  // The exact part is still picked off the chip: nothing here guesses it (hard rule 6).
  const chipLabel = r => r.name.split(".")[0].toUpperCase().replace(/[^A-Z0-9._-]/g, "-").slice(0, 40) || null;
  async function pickChip(slug) {
    let j, v;
    try { [j, v] = await mameList(slug); } catch (e) { return fail(e); }
    if (!v) return toast(j.status === "none" ? `Not in MAME: ${j.why}` : (j.why || "No MAME chip list for this machine"), "warn", 6000);
    const roms = v.roms.filter(r => !r.dumped.length).concat(v.roms.filter(r => r.dumped.length));
    const pick = await pickFrom(`Which chip? ${v.desc} (${v.dumped} of ${v.roms.length} dumped)`, roms.map(r => ({
      key: r.name, title: (r.dumped.length ? "✓ " : "") + r.name, find: [r.name],
      sub: `${KB(r.size)}${famsFor(r.size).length ? " · " + famsFor(r.size).map(f => f.label).join(" or ") : ""}`
           + (r.dumped.length ? ` · dumped as ${r.dumped[0].label}` : "") + (r.sha1 ? "" : " · MAME has no hash")})), D.chip && D.chip.name);
    if (!pick) return;
    D.chip = v.roms.find(r => r.name === pick); D.chipFor = slug;
    D.label = chipLabel(D.chip);
    renderDump();
  }
  async function pickFamily(f) {
    let r;
    try { r = await api("GET", "/api/dump/parts?family=" + encodeURIComponent(f.id)); } catch (e) { return fail(e); }
    const pick = await sheet(`${f.label}: which one is printed on the chip?`, (pane, done) => {
      pane.appendChild(el("div", "mut", "minipro's own names. The maker's prefix matters (TMS, AM, M, MBM…): the chip-ID check " +
                                        "stops a wrong pick and names the right one."));
      const box = el("div", "scroll");
      box.style.cssText = "overflow:auto;min-height:0;display:flex;flex-direction:column;gap:6px";
      partLists(box, r.parts, done);
      pane.appendChild(box);
    });
    if (pick) { D.part = pick; renderDump(); }
  }
  async function searchParts() {
    const q = await keypad({title: "Search minipro's part names (e.g. 27C020, MBM27, 2764)", max: 30});
    if (!q) return;
    let r;
    try { r = await api("GET", "/api/dump/parts?q=" + encodeURIComponent(q)); } catch (e) { return fail(e); }
    const pick = await sheet(`"${q}": ${r.parts.length}${r.more ? "+" : ""} parts`, (pane, done) => {
      if (!r.parts.length) pane.appendChild(el("div", "mut", "Nothing matches. Try fewer characters."));
      const box = el("div", "scroll");
      box.style.cssText = "overflow:auto;min-height:0;display:flex;flex-direction:column;gap:6px";
      partLists(box, r.parts, done);
      pane.appendChild(box);
    });
    if (pick) { D.part = pick; renderDump(); }
  }
  // DIP parts go straight in the T48's socket; TSOP / PLCC / SOP need an adapter (2026-09-29: a DIP chip picked as
  // TSOP32 by one tap answered 0xFEFF). So DIP first, and the rest apart, under a warning.
  const isDip = n => !n.includes("@") || /@DIP/i.test(n);
  function partLists(box, names, done) {
    const dip = names.filter(isDip), other = names.filter(n => !isDip(n));
    const list = items => {
      const l = el("div", "picklist");
      for (const n of items) { const b = el("button", "row", n); b.addEventListener("click", () => done(n)); l.appendChild(b); }
      return l;
    };
    if (dip.length) add(box, el("h3", null, "DIP: goes straight in the socket (names without @ are DIP too)"), list(dip));
    if (other.length) {
      const h = el("h3", "warn", "Other packages: only with a socket adapter (TSOP, PLCC, SOP…)");
      add(box, h, list(other));
    }
  }
  function renderDump() {
    if (D.holding) { D.pending = true; return; }       // a hold to burn is under a finger: redraw when it ends
    const B = clear($("#du-body")), st = D.st || {}, t48 = (st.t48 || {}).present;
    const head = el("div", "card");
    add(head, el("div", "big " + (t48 ? "ok" : "mut"), t48 ? "T48 READY" : "T48 NOT PLUGGED IN"),
        el("div", "mut", BOX ? (t48 ? `USB ${st.t48.usb_id} · READ a chip, or BURN a blank one` : "Plug the XGecu T48 into the Pi.")
                             : (t48 ? `USB ${st.t48.usb_id} · ` : "Plug the XGecu T48 into the Pi (USB a466:0a53). ") +
                               "READ a chip, or BURN one (a blank chip, armed by a hold on the Pi's own screen)"));
    if (!st.spool) head.appendChild(el("div", "warn", "The dump service isn't installed yet (no spool)."));
    B.appendChild(head);
    const s = st.status;
    const noting = st.request && st.request.op === "note";   // a note for a run: a moment's job, no progress card
    if ((st.busy && !noting) || (s && s.state === "running")) {
      const c = el("div", "card");
      const r = st.request || s || {};                 // the job queued or running, else the last one's status
      add(c, el("h2", null, `${{blank: "BLANK CHECK", burn: "BURNING"}[r.op] || "DUMPING"} ${r.part || D.part || ""}`));
      const bar = el("div"); bar.style.cssText = "height:10px;border-radius:5px;background:var(--line);overflow:hidden;margin:6px 0";
      const fill = el("div"); fill.style.cssText = `height:100%;width:${Math.round(((s && s.progress) || 0.02) * 100)}%;background:var(--cyan)`;
      bar.appendChild(fill); c.appendChild(bar);
      for (const x of (s && s.steps) || []) c.appendChild(el("div", "mut", `${x.step}${x.detail ? ": " + x.detail : ""}`));
      c.appendChild(el("div", "mut", st.queued ? "queued: starting…" : "keep the chip in the socket until it's done"));
      B.appendChild(c);
    } else if (s && s.state) {
      B.appendChild(resultCard(s));
    }
    // the picker
    const p = el("div", "card");
    // the machine this dump is archived under: the current one unless picked here (just for dumps: picking one here
    // doesn't change the logger's machine, so a bench dump never starts a new log file)
    const mrow = el("div", "btnrow");
    mrow.style.alignItems = "center";
    const cur_m = D.machine ? D.machineName : ((S.st && (S.st.machine_name || S.st.machine)) || null);
    const mchip = el("span", "chip", cur_m || "unassigned");
    const other = el("button", null, "OTHER MACHINE");
    other.addEventListener("click", pickDumpMachine);
    add(mrow, el("b", null, "FOR"), mchip, other);
    if (D.machine) {
      const back = el("button", null, "CURRENT");
      back.addEventListener("click", () => { D.machine = null; D.chip = null; renderDump(); });
      mrow.appendChild(back);
    }
    p.appendChild(mrow);
    orderRow(p, D.machine || (S.st && S.st.machine));
    runRow(p);
    const seg = el("div", "seg");
    seg.style.margin = "8px 0";
    for (const [k, t] of [["read", "READ"], ["burn", "BURN"]]) {
      const b = el("button", (D.mode || "read") === k ? "on" : null, t);
      b.addEventListener("click", () => { D.mode = k; renderDump(); });
      seg.appendChild(b);
    }
    p.appendChild(seg);
    if (D.mode === "burn") { burnPicker(p, st, t48); B.appendChild(p); return; }
    const forSlug = D.machine || (S.st && S.st.machine);
    if (D.chip && D.chipFor !== forSlug) {                    // another machine: that chip (and its label) isn't on it
      if (D.label === chipLabel(D.chip)) D.label = null;
      D.chip = null;
    }
    if (forSlug) {
      const crow = el("div", "btnrow"), cb = el("button", null, D.chip ? `CHIP: ${D.chip.name}` : "WHICH CHIP? (MAME's list)");
      crow.style.cssText = "align-items:center;margin-top:6px";
      cb.addEventListener("click", () => pickChip(forSlug));
      crow.appendChild(cb);
      if (D.chip) crow.appendChild(el("span", "mut", `${KB(D.chip.size)}${famsFor(D.chip.size).length ? " · fits " + famsFor(D.chip.size).map(f => f.label).join(" or ") : ""}`));
      p.appendChild(crow);
    }
    add(p, el("h2", null, "1 · PART"));
    partSection(p, D.chip && D.chip.size);
    add(p, el("h2", null, "2 · LABEL"));
    const lb = el("button", null, D.label ? "LABEL: " + D.label : "TYPE THE CHIP'S LABEL");
    lb.addEventListener("click", async () => {
      const v = await keypad({title: "The chip's label (e.g. EPR-15781C, LG-U12)", max: 40, value: D.label || ""});
      if (v != null) { D.label = v.replace(/ /g, "-") || null; renderDump(); }
    });
    p.appendChild(lb);
    add(p, el("h2", null, "3 · DUMP"));
    const go = el("button", null, "DUMP");
    go.style.cssText = "min-height:72px;min-width:220px;font-size:24px;border-color:var(--mag)";
    go.disabled = !(t48 && D.part && D.label && !st.busy && st.spool);
    go.addEventListener("click", () => dumpReq());
    add(p, go, el("span", "mut", "  reads the chip twice, compares, asks MAME, archives it"));
    B.appendChild(p);
    const L = el("div", "card");
    L.appendChild(el("h2", null, "Dumps for this machine"));
    B.appendChild(L);
    api("GET", "/api/dumps" + (D.machine ? "?machine=" + encodeURIComponent(D.machine) : ""))
      .then(r => { dumpList(L, r.dumps, D.machine || (S.st && S.st.machine) || "unassigned"); burnList(L, r.burns || []); }).catch(() => {});
  }
  // the part: family tiles (lit for a size: the MAME chip's, or the image's) → minipro's exact names; or SEARCH
  function partSection(p, size) {
    const row = el("div", "btnrow");
    row.style.alignItems = "center";
    if (D.part) {                                  // picked: the tiles fold away so the next steps stay on screen
      const cur = el("span", "chip", D.part);
      cur.style.fontSize = "18px";
      const change = el("button", null, "CHANGE");
      change.addEventListener("click", () => { D.part = null; renderDump(); });
      add(row, cur, change);
      if (!isDip(D.part)) row.appendChild(el("span", "warn", "not DIP: only with a socket adapter"));
    }
    const srch = el("button", null, "SEARCH");
    srch.addEventListener("click", searchParts);
    row.appendChild(srch);
    p.appendChild(row);
    if (!D.part) {
      const tiles = el("div", "tiles");
      tiles.style.gridTemplateColumns = "repeat(auto-fill,minmax(150px,1fr))";
      for (const f of D.fams || []) {
        const b = el("button", "tile" + (size && (f.bytes || []).includes(size) ? " on" : ""));
        b.style.minHeight = "64px";
        add(b, el("b", null, f.label), el("span", "mut", f.size));
        b.addEventListener("click", () => pickFamily(f));
        tiles.appendChild(b);
      }
      p.appendChild(tiles);
    }
  }

  // BURN (2026-09-29, the owner's decision): an image from the archive into a blank chip. BLANK CHECK first; then, on
  // the Pi's own screen only, a 3 s hold arms the burn (it stands in for the physical ARM button to come: the server
  // refuses a burn from anywhere else). gatbox-dump.service writes, minipro verifies, and two read-backs are compared
  // with the image. A phone sees everything but the hold.
  function burnPicker(p, st, t48) {
    add(p, el("h2", null, "1 · IMAGE"));
    const ir = el("div", "btnrow");
    ir.style.alignItems = "center";
    if (D.bimage) add(ir, el("span", "chip", "IMAGE: " + D.bimage.name),
                      el("span", "mut", `${KB(D.bimage.size)} · ${D.bimage.matches[0] || (D.bimage.match === false ? "NO MATCH" : "not identified")} · SHA-1 ${D.bimage.sha1.slice(0, 8)}`));
    const pick = el("button", null, D.bimage ? "OTHER IMAGE" : "PICK AN IMAGE (the archive, _images/)");
    pick.addEventListener("click", pickBurnImage);
    ir.appendChild(pick);
    p.appendChild(ir);
    add(p, el("h2", null, "2 · PART"));
    partSection(p, D.bimage && D.bimage.size);
    const pok = D.part ? profileLine(p) : false;
    add(p, el("h2", null, "3 · BLANK CHECK"));
    const bc = el("button", null, "BLANK CHECK");
    bc.disabled = !(t48 && D.bimage && D.part && pok && !st.busy && st.spool);
    bc.addEventListener("click", () => burnReq("/api/burn/blank"));
    add(p, bc, el("span", "mut", "  the profile and its expected image, the part's size, the pin check, minipro's blank check, the chip read all 0xFF"));
    add(p, el("h2", null, "4 · BURN"));
    const s = st.status || {}, now = (Date.now() + S.offset) / 1000;
    const ready = D.bimage && D.part && !st.busy && s.op === "blank" && s.state === "done" && s.blank_ok === true
                  && s.part === D.part && (s.image || "").endsWith("/" + D.bimage.image) && now - (s.finished_at || 0) < 300;
    if (!ready) p.appendChild(el("div", "mut", "after a BLANK CHECK of this image and part that passed (good for 5 minutes)"));
    else if (!S.local) p.appendChild(el("div", "warn", "BLANK · arm it at the Pi: the hold to burn is on the Pi's own screen"));
    else p.appendChild(holdButton(`HOLD 3 S TO BURN ${D.bimage.name} → ${D.part}`, 3000, () => burnReq("/api/burn")));
  }
  // PROFILE: the burn allowlist (data/gatbox-burn-profiles.json, the IC17 rules of 2026-12-16). A part with no complete profile
  // isn't burned: the job refuses it, and so does gatbox-web, so BLANK CHECK stays off and the line says what is missing.
  // Returns whether the part's profile is complete.
  function profileLine(p) {
    const P = D.profs || {profiles: []}, mine = (P.profiles || []).filter(x => x.part === D.part);
    if (D.bprofile && !mine.some(x => x.id === D.bprofile)) D.bprofile = null;
    const cur = mine.length === 1 ? mine[0] : mine.find(x => x.id === D.bprofile);
    const box = el("div");
    box.style.margin = "6px 0";
    p.appendChild(box);
    if (P.error) { add(box, el("div", "warn", "BURN PROFILES: " + P.error), P.hint ? el("div", "mut", "→ " + P.hint) : null); return false; }
    if (!mine.length) {
      add(box, el("div", "warn", `NOT ON THE BURN ALLOWLIST: no burn profile names ${D.part}`),
          el("div", "mut", "A burn needs one: the part, its package, the adapter, the byte order and the image it must get, " +
                           "in data/gatbox-burn-profiles.json (then re-run the bootstrap)."));
      return false;
    }
    const pick = el("button", null, cur ? "OTHER PROFILE" : `PICK A PROFILE (${mine.length})`);
    pick.addEventListener("click", async () => {
      const k = await choose("WHICH BURN PROFILE?", `${mine.length} profiles name ${D.part}.`,
                             mine.map(x => [x.id, `${x.id}${x.label ? " · " + x.label : ""}`]));
      if (k !== null) { D.bprofile = k; renderDump(); }
    });
    if (!cur) { box.appendChild(pick); return false; }
    D.bprofile = cur.id;
    add(box, el("div", cur.complete ? "ok" : "warn", `PROFILE ${cur.id}${cur.label ? " · " + cur.label : ""}${cur.complete ? "" : " · NOT COMPLETE"}`),
        el("div", "mut", `expects ${cur.expect || "?"} · adapter ${cur.adapter || "not set"} · byte order ${cur.byte_order || "not set"}`));
    if (!cur.complete) add(box, el("div", "warn", cur.error || "It needs " + cur.gaps.join("; ")),
                           el("div", "mut", "Fill it in data/gatbox-burn-profiles.json, then re-run the bootstrap. Until then this part isn't burned."));
    if (mine.length > 1) box.appendChild(pick);
    return cur.complete;
  }
  async function pickBurnImage() {
    let r;
    try { r = await api("GET", "/api/burn/images"); } catch (e) { return fail(e); }
    if (!r.images.length) return toast("No images yet: dump a chip first, or copy a .bin into /srv/gatbox/roms/_images", "warn", 6000);
    const pick = await pickFrom("Which image goes into the chip?", r.images.map(x => ({
      key: x.image, title: x.label || x.name, find: [x.image.toLowerCase(), (x.label || "").toLowerCase()],
      sub: `${x.folder} · ${x.name} · ${KB(x.size)} · ${x.matches[0] || (x.match === false ? "NO MATCH" : "not identified")}`})),
      D.bimage && D.bimage.image);
    if (!pick) return;
    D.bimage = r.images.find(x => x.image === pick); D.part = null; D.byes = null;    // a new image: pick its part next
    renderDump();
  }
  function burnReq(path) {
    // D.byes: the part the owner confirmed a non-JEDEC pinout for; it covers that part only, never a later CHANGE
    const body = Object.assign({image: D.bimage.image, part: D.part}, D.machine ? {machine: D.machine} : {},
                               D.order ? {order: D.order} : {}, D.byes && D.byes === D.part ? {yes: true} : {},
                               D.bprofile ? {profile: D.bprofile} : {}, runBody());
    return api("POST", path, body)
      .then(() => { runSent(); toast(path.endsWith("/blank") ? `BLANK CHECK queued: ${D.part}` : `BURN armed: ${D.bimage.name} → ${D.part}`); })
      .catch(e => { fail(e); renderDump(); });       // a refused burn: a fresh hold button replaces the spent one
  }
  // hold to act (like SHUT DOWN): letting go early does nothing; while it's held, the tab doesn't redraw under it.
  // One pointer holds it (a second finger is ignored, and so is its release), and once it has fired it's spent.
  // OWNER is the tab's state (its holding / pending flags), REDRAW its render: DUMP's unless given.
  function holdButton(label, ms, fire, owner, redraw) {
    owner = owner || D; redraw = redraw || renderDump;
    const b = el("button", "hold bad", label);
    b.style.cssText = "min-height:72px;font-size:20px;width:100%";
    b.style.setProperty("--ms", ms + "ms");
    let t = null, who = null;
    const end = () => { owner.holding = false; if (owner.pending) { owner.pending = false; setTimeout(redraw, 0); } };
    const stop = e => {
      if (t === null || e.pointerId !== who) return;
      clearTimeout(t); t = who = null; b.classList.remove("arm"); b.textContent = label;
      end();
    };
    b.addEventListener("pointerdown", e => {
      e.preventDefault();
      if (t !== null || b.dataset.done) return;
      who = e.pointerId; owner.holding = true; b.classList.add("arm"); b.textContent = "KEEP HOLDING…";
      t = setTimeout(() => { t = who = null; b.dataset.done = 1; b.textContent = "ARMED: STARTING…"; end(); fire(); }, ms);
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach(k => b.addEventListener(k, stop));
    return b;
  }
  function burnResult(s) {
    const c = el("div", "card"), img = (s.image || "").split("/").pop();
    const prof = s.profile && s.profile.id ? `profile ${s.profile.id}` : null;
    const expect = (s.expected || []).length ? "the image is the one it expects (" + s.expected.map(x => x.what).join(", ") + ")" : null;
    if (s.op === "blank" && s.state === "done") {
      add(c, el("div", "big ok", "BLANK"), el("div", "mut", `${s.part} · ${KB(s.size || 0)} · pin check ${s.pin_check || "?"} · ready for ${img}`),
          prof ? el("div", "mut", [prof, expect].filter(Boolean).join(" · ")) : null,
          s.preimage_sha256 ? el("div", "mut", "the chip's own read: all 0xFF") : null);
    } else if (s.op === "burn" && s.state === "done" && s.verified) {
      add(c, el("div", "big ok", "VERIFIED"), el("div", null, `${s.part} now holds ${img}`),
          el("div", "mut", `SHA-1 ${s.sha1} · ${KB(s.size || 0)} · VPP ${s.vpp || "?"}`),
          s.sha256 ? el("div", "mut", `SHA-256 ${s.sha256}`) : null,
          el("div", "mut", "minipro's verify OK · 2 read-backs identical to the image" + (s.readback_sha256 ? ", SHA-256 and all" : "")),
          prof ? el("div", "mut", [prof, expect, s.preimage_sha256 ? "written onto an all-0xFF chip" : null].filter(Boolean).join(" · ")) : null);
    } else {
      const written = s.op === "burn" && (s.written || /write failed|read-backs/.test(s.error || ""));
      const big = s.op === "blank" ? (s.blank_ok === false ? "NOT BLANK" : "STOPPED") : written ? "FAILED" : "NOT BURNED";
      add(c, el("div", "big bad", big), el("div", null, s.error || ""), s.hint ? el("div", "mut", "→ " + s.hint) : null,
          written ? el("div", "warn", "the chip was written, so it may be partly programmed: BLANK CHECK it before using it again") : null);
      const again = el("div", "btnrow");
      const btn = (t, f) => { const b = el("button", null, t); b.addEventListener("click", f); again.appendChild(b); };
      const m = /again with -p (\S+)/.exec(s.hint || "");
      if (m) btn("USE " + m[1], () => { D.part = m[1]; renderDump(); });
      if (/--yes/.test(s.hint || "") && D.bimage) btn("I CHECKED: BLANK CHECK AGAIN", () => { D.byes = D.part; burnReq("/api/burn/blank"); });
      if (again.childNodes.length) c.appendChild(again);
    }
    if (s.op === "burn" && s.log_error)               // the result stands; WRITES won't have it
      c.appendChild(el("div", "warn", `This burn isn't in the burn log (burns.jsonl couldn't be written), so WRITES won't list it: ${s.log_error}`));
    if (s.run_error) c.appendChild(el("div", "warn", "The run's record couldn't be written: " + s.run_error));
    if (s.op === "burn") runPanel(c, s.run);
    return c;
  }
  function resultCard(s) {
    if (s.op === "blank" || s.op === "burn") return burnResult(s);
    const c = el("div", "card");
    if (s.state === "done") {
      const ri = s.romident || {}, a = s.archived || {}, sw = s.byte_order_seen === "swapped" ? (s.romident_swapped || {}) : {};
      if (ri.match) {
        add(c, el("div", "big ok", "MATCH"));
        for (const m of ri.matches) c.appendChild(el("div", null, `${m.set} / ${m.rom} · ${m.description}`));
      } else if (sw.match) {                            // a 16-bit chip MAME lists with each word's bytes the other way round
        add(c, el("div", "big ok", "MATCH, BYTES SWAPPED"));
        for (const m of sw.matches) c.appendChild(el("div", null, `${m.set} / ${m.rom} · ${m.description}`));
        c.appendChild(el("div", "warn", "MAME knows it with the two bytes of each 16-bit word the other way round. The file is kept as " +
                                        "the chip gave it; a burn profile for this chip says byte order: swapped."));
      } else if (ri.match === false) {
        add(c, el("div", "big warn", "NO MATCH"),
            el("div", "mut", "MAME doesn't know this ROM: a revision, a modified dump, or a bad read. Compare with the chip's sticker."));
      } else add(c, el("div", "big warn", "NOT IDENTIFIED"), el("div", "mut", "MAME couldn't run"));
      add(c, el("div", "mut", `${s.part} · ${s.label} · ${(s.size || 0).toLocaleString("en-US")} bytes · 2 reads identical`),
          el("div", "mut", `SHA-1 ${s.sha1} · CRC32 ${s.crc32}`),
          s.sha256 ? el("div", "mut", `SHA-256 ${s.sha256}`) : null,
          s.byte_order_seen === "as-read" ? el("div", "mut", "16-bit: MAME knows it as read (a burn profile for this chip says byte order: as-read)") : null,
          el("div", "mut", (a.new ? "archived: " : "already archived: ") + (a.path || "")));
      if (s.blank) c.appendChild(el("div", "warn", "archived although it reads " + s.blank));
      if (a.path) c.appendChild(checkButton(imageOf(a.path)));
    } else {
      add(c, el("div", "big bad", "STOPPED"), el("div", null, s.error || ""), s.hint ? el("div", "mut", "→ " + s.hint) : null);
      const again = el("div", "btnrow"), same = {part: s.part, label: s.label};
      const m = /dump again with -p (\S+)/.exec(s.hint || "");
      const btn = (t, f) => { const b = el("button", null, t); b.addEventListener("click", f); again.appendChild(b); };
      if (m) btn("USE " + m[1], () => { D.part = m[1]; D.label = s.label; dumpReq(); });
      if (/--ignore-id/.test(s.hint || "")) btn("READ ANYWAY (ignore the ID)", () => { Object.assign(D, same); dumpReq({ignore_id: true}); });
      if (/--keep-blank/.test(s.hint || "")) btn("ARCHIVE ANYWAY", () => { Object.assign(D, same); dumpReq({keep_blank: true}); });
      if (/--yes/.test(s.hint || "")) btn("I CHECKED: DUMP", () => { Object.assign(D, same); dumpReq({yes: true}); });
      if (/reseat|differ|seated|lever/.test((s.hint || "") + (s.error || ""))) btn("TRY AGAIN", () => { Object.assign(D, same); dumpReq(); });
      if (again.childNodes.length) c.appendChild(again);
    }
    if (s.run_error) c.appendChild(el("div", "warn", "The run's record couldn't be written: " + s.run_error));
    runPanel(c, s.run);
    return c;
  }
  // Where a dump or a burn stands with the hubs, as gatbox-sync last left it: SENT TO <hub>, WAITING, HELD or REFUSED, in
  // words (never only a colour), with the reason under it for everything but sent. Nothing at all if the sync hasn't said.
  function sentBadge(r, s) {
    if (!s) return;
    const tone = {sent: "ok", waiting: "warn", held: "mut", refused: "bad"}[s.state] || "mut";
    r.firstChild.after(el("span", "tag " + tone, s.state === "sent" ? "SENT" + (s.hub ? " TO " + s.hub : "") : String(s.state).toUpperCase()));
    if (s.state !== "sent" && s.reason) r.appendChild(el("div", s.state === "refused" ? "bad" : "mut", s.reason));
  }
  function dumpList(box, list, machine) {
    if (!list.length) { box.appendChild(el("div", "mut", "None yet.")); return; }
    for (const d of list.slice(0, 20)) {
      const r = el("div");
      r.style.margin = "4px 0";
      add(r, el("b", null, d.label + " "), el("span", d.match ? "tag ok" : "tag warn", d.match ? "MATCH" : "NO MATCH"),
          el("div", "mut", `${(d.matches[0] && d.matches[0].set + "/" + d.matches[0].rom) || ""} ${d.part} · ${(d.date || "").slice(0, 16).replace("T", " ")} · ${d.sha1.slice(0, 8)}`),
          add(el("div", "btnrow"), d.file ? checkButton(`${machine}/${d.file}`) : null, d.key ? recordButton("dump", d.key) : null));
      sentBadge(r, d.sent);
      box.appendChild(r);
    }
  }
  function burnList(box, list) {
    if (!list || !list.length) return;
    box.appendChild(el("h3", null, "Burns"));
    for (const b of list.slice(0, 20)) {
      const r = el("div");
      r.style.margin = "4px 0";
      const when = b.epoch ? new Date(b.epoch * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC" : "";
      add(r, el("b", null, b.part + " "), el("span", b.state === "verified" ? "tag ok" : "tag bad", String(b.state).toUpperCase()),
          el("div", "mut", `${b.image || "image gone"} · ${when}${b.vpp ? " · VPP " + b.vpp : ""}${b.error ? " · " + b.error : ""}`),
          b.key ? add(el("div", "btnrow"), recordButton("burn", b.key)) : null);
      sentBadge(r, b.sent);
      box.appendChild(r);
    }
  }

  // --- DISK: hard disks, CF and SD cards on the USB dock or a card reader (docs/plans/2026-11-02-disk-imaging.md) ---
  // READ images a drive into the image store. WRITE puts a stored image onto another drive: a TARGET CHECK first, then
  // a 3 s hold on the Pi's own screen arms it (gatbox-web refuses a write from anywhere else), and the job writes it
  // and reads it back twice. gatbox-web only lists and queues; gatbox-disk.service is what opens the drives. A phone
  // sees the drives, the job, the images and the swap checklist, and can tick it; READ, WRITE and the hold are on the
  // 7" (note §10, and the owner's 2026-11-03 answer on ticking).
  const K = {st: null, sig: null, images: null, imgSig: null, list: null, cap: null, listFor: undefined, mode: "read",
             src: null, media: null, machine: null, machineName: null, label: null, image: null, target: null,
             ackFor: null, holding: false, pending: false, expT: null, info: false, swap: null, rec: null,
             fb: {view: "images", img: null, label: "", vols: null, vol: null, volName: "", path: [], sort: "name", order: "asc", kind: "all", deleted: false,
                  page: 0, ls: null, file: null, info: null, text: null, err: null, busy: null, stats: {}, poll: null,
                  index: null, ixPoll: null, hres: null, hgroup: null, hPoll: null, dmin: 1048576, dkind: "all", dpage: 0, dres: null, exp: null, expPoll: null, ask: null, q: "", scope: "names", skind: "all", syear: null, spage: 0, sres: null, from: null, at: null, hit: null, hitRow: null}};
  const GB = n => n >= 1e12 ? (n / 1e12).toFixed(2) + " TB" : n >= 1e9 ? (n / 1e9).toFixed(1) + " GB"
                : n >= 1e6 ? Math.round(n / 1e6) + " MB" : (n || 0).toLocaleString("en-US") + " bytes";
  // What an image takes on the store, beside its size, once its zero blocks are holes (the owner, 2026-11-17). Only when it is
  // less: an image that holds data all the way through needs no second number.
  const takes = x => x.allocated != null && x.bytes && x.allocated < x.bytes * 0.95 ? `, takes ${GB(x.allocated)}` : "";
  const exact = n => (n || 0).toLocaleString("en-US") + " bytes";
  const base = p => String(p || "").split("/").pop();
  // A card on the dock's IDE side reaches us with each pair of bytes in its INQUIRY swapped, the order ATA's IDENTIFY words come in
  // (SAMSUNG CF/ATA reads ASSMNU G FCA/AT: BRINGUP, Task 0). Shown the right way round only when the vendor, swapped back, is a maker
  // listed here; anything else stays as the bridge said it. Display only: sameDrive() and every record keep the raw strings.
  const MAKERS = new Set(["SAMSUNG", "SANDISK", "TRANSCEND", "KINGSTON", "LEXAR", "HITACHI", "TOSHIBA", "MICRON", "APACER", "PNY",
                          "PRETEC", "VIKING", "DELKIN", "CENTON", "ADATA", "PATRIOT", "SILICON"]);
  const unswap = s => {
    s = String(s || "");
    if (s.length % 2) s += " ";                      // sysfs trims the field's trailing pad, which can leave an odd length
    let o = "";
    for (let k = 0; k < s.length; k += 2) o += s[k + 1] + s[k];
    return o.trim();
  };
  const swappedName = i => {
    const v = (i || {}).vendor || "", m = (i || {}).model || "";
    return v && MAKERS.has(unswap(v).toUpperCase()) ? {raw: `${v} ${m}`.trim(), vendor: unswap(v), model: unswap(m)} : null;
  };
  const driveName = i => {
    const s = swappedName(i);
    return s ? `${s.vendor} ${s.model}`.trim() : `${(i || {}).vendor || ""} ${(i || {}).model || ""}`.trim() || "a drive with no name";
  };
  const sameDrive = (a, b) => ["vendor", "model", "bytes", "logical", "serial"].every(k => (a || {})[k] === (b || {})[k]);
  const stamp = t => {
    if (!t) return "";
    const d = new Date(t * 1000), p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  const DISK_ROLE = {empty: ["EMPTY SLOT", "mut"], store: ["IMAGE STORE", "cy"], system: ["THE PI'S OWN", "mut"],
                     mounted: ["MOUNTED", "warn"]};
  const DISK_MEDIA = [["hdd", "HDD"], ["cf", "CF"], ["sd", "SD"], ["ssd", "SSD"]];
  const DISK_LABEL = /^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$/;
  const DISK_DOING = {read: "READING", retry: "RETRYING", check: "CHECKING", write: "WRITING", format_check: "CHECKING", format: "FORMATTING", mame: "MAME CHECK OF",
                      file: "FILING", import: "IMPORTING", refcheck: "CHECKING", reference: "MARKING"};

  const loadImages = () => Promise.all([api("GET", "/api/disk/images"), api("GET", "/api/disk/incoming").catch(() => null)])
    .then(([r, inc]) => {
      K.images = r.images; K.send = r.send; K.sweep = r.sweep; K.incoming = inc;
      if (K.refs !== undefined) loadRefs();          // a MARK or UNMARK just ended, or the store came back
      renderDisk();
    }).catch(() => {});
  async function loadDisk() {
    let st;
    try { st = await api("GET", "/api/disk"); } catch (e) { return; }
    onDisk(st);
  }
  function onDisk(st) {                              // GET /api/disk, or the SSE "disk" event: the same shape
    K.st = st;
    diskNav();
    if (S.view !== "disk") return;
    const s = st.status || {};
    const isig = [st.store.mounted, s.job, s.state].join("|");       // a job ended, or the store came or went
    if (K.images === null || isig !== K.imgSig) {
      K.imgSig = isig;
      loadImages();
    }
    if (s.op === "write" && s.verified && K.listFor !== s.job) loadChecklist(s.job);
    else if (K.listFor === undefined) loadChecklist(null);
    // The store's free space moves with every thumbnail and index page written to it, so a poll that compared it exactly redrew the tab
    // (and a grid of thumbnails) each time one was made. It is compared in 256 MB steps; the line that shows it is as new as the last redraw.
    const sig = JSON.stringify(st, (k, v) => k === "free" && typeof v === "number" ? Math.floor(v / (256 * 1048576)) : v);
    if (sig === K.sig) return;                       // the 5 s poll: nothing changed, nothing redrawn
    K.sig = sig;
    renderDisk();
  }
  // The checklist and, for its 5 V line, the last reading saved on its machine (SAVE READING on METER; note §1 row 9)
  function loadChecklist(write) {
    K.listFor = write;
    api("GET", "/api/disk/checklist" + (write ? "?write=" + write : "")).then(async r => {
      K.list = r;
      const slug = r.machine && r.machine !== "unassigned" ? r.machine : null;
      try {
        const c = await api("GET", "/api/captures" + (slug ? "?machine=" + encodeURIComponent(slug) : ""));
        K.cap = c.captures.slice(-1)[0] || null;
      } catch (e) { K.cap = null; }
      renderDisk();
    }).catch(() => {});
  }
  function diskNav() {
    const k = K.st, s = (k && k.status) || {}, r = (k && k.request) || {};
    if (!k) return;
    const n = (k.disks || []).filter(d => d.role === "ok").length;
    const op = {read: "reading", retry: "retrying", check: "checking", write: "writing"}[r.op || s.op] || "working";
    $("#n-disk-s").textContent = k.busy ? (s.state === "running" && s.progress ? `${op} ${Math.round(s.progress * 100)}%` : op)
                               : !k.store.mounted ? "no store" : n ? `${n} drive${n > 1 ? "s" : ""}` : "no drive";
    $("#n-disk").classList.toggle("dim", !k.busy && !k.store.mounted);
  }
  // What's on a drive now, in words (gatbox-disk's TARGET CHECK reads it; gatbox-web never opens the drive)
  function contentsText(c) {
    if (!c) return "";
    if (c.blank) return "blank: no signatures, and the first MiB is empty";
    if (c.table) {
      const parts = (c.partitions || []).map(p => `partition ${p.n} ${GB(p.bytes)}${p.fs ? " " + p.fs : ""}${p.label ? ` '${p.label}'` : ""}`);
      return `a ${c.table} partition table: ${parts.join("; ") || "no partitions"}`;
    }
    if (c.fs) return `a ${c.fs} filesystem on the whole drive${c.label ? ` '${c.label}'` : ""}`;
    return "no signatures, but the first MiB isn't empty";
  }

  function renderDisk() {
    if (K.holding) { K.pending = true; return; }     // a hold to write is under a finger: redraw when it ends
    const B = clear($("#dk-body")), st = K.st;
    if (!st) { B.appendChild(el("div", "card mut", "Reading the drive list…")); return; }
    const s = st.status, ctl = S.local;
    B.appendChild(storeLine(st));
    if (st.busy || (s && s.state === "running")) B.appendChild(diskProgress(st));
    else if (s && s.state && !(ctl && K.mode === "files")) B.appendChild(diskResult(s, ctl));   // FILES needs the room: the last job's verdict is on RECORDS
    if (!ctl) {                                      // a phone: what's going on, no controls
      const c = el("div", "card");
      add(c, el("h2", null, "Drives on USB"), driveTiles(st, null, null, 0), driveInfoBlock(st),
          el("div", "mut", "READ, WRITE and FORMAT are on the Pi's own screen."));
      add(B, c, checklistCard(), recordCard(), el("div", "card mut", "FILES, for looking inside an image, is on the Pi's own screen."), diskImagesCard(st),
          referencesCard(st));
      return;
    }
    const seg = el("div", "seg dk-modes");
    for (const [k, t] of [["read", "READ"], ["write", "WRITE"], ["format", "FORMAT"], ["swap", "SWAP"], ["refs", "REFERENCES"], ["records", "RECORDS"],
                          ["files", "FILES"], ["checklist", "CHECKLIST"]]) {
      const b = el("button", K.mode === k ? "on" : null, t);
      b.addEventListener("click", () => { K.mode = k; if (k === "files" || k === "records") loadImages(); if (k === "files") fbIndexLoad(); if (k === "format") loadFormats(); renderDisk(); });
      seg.appendChild(b);
    }
    B.appendChild(seg);
    if (K.mode === "write") diskWritePanel(B, st);
    else if (K.mode === "format") diskFormatPanel(B, st);
    else if (K.mode === "swap") B.appendChild(swapCard(st));
    else if (K.mode === "records") B.appendChild(recordCard());
    else if (K.mode === "refs") B.appendChild(referencesCard(st));
    else if (K.mode === "files") B.appendChild(filesCard(st));
    else if (K.mode === "checklist") B.appendChild(checklistCard());
    else diskReadPanel(B, st);
    if (K.mode === "read" || K.mode === "write") B.appendChild(diskImagesCard(st));
  }
  function storeLine(st) {
    const c = el("div", "card dk-store"), sto = st.store;
    add(c, el("b", null, "IMAGE STORE"),
        el("span", "badge " + (sto.mounted ? "ok" : "warn"), sto.mounted ? "CONNECTED" : "NOT CONNECTED"),
        el("span", sto.mounted ? "mut" : "warn", sto.mounted ? (sto.total ? `${GB(sto.free)} free of ${GB(sto.total)}` : "")
                                                       : "Plug in the image-store drive: READ and WRITE wait for it."));
    if (!st.spool) c.appendChild(el("span", "bad", "The disk service isn't installed yet (no spool)."));
    const it = sto.mounted ? integrityText(K.sweep, K.images) : null;
    if (it) c.appendChild(el("span", "dk-integrity " + it[1], it[0]));
    return c;
  }
  // the drives on USB as tiles: a drive that can be picked is a button; the store, an empty slot, a mounted drive or
  // one too small for the image is a plain tile that says why
  function driveTiles(st, pick, picked, need) {
    const ds = st.disks || [];
    if (!ds.length) return el("div", "mut", "No drive on USB. Put the drive on the dock or the card in the reader: it shows up here within a few seconds.");
    const tiles = el("div", "tiles dk-drives");
    for (const d of ds) {
      const i = d.identity, role = DISK_ROLE[d.role], small = !!need && d.role === "ok" && i.bytes < need;
      const can = pick && d.role === "ok" && !small;
      const t = el(can ? "button" : "div", "tile" + (can ? "" : " dk-no") + (picked && picked.name === d.name ? " on" : ""));
      add(t, el("b", null, `${d.name} · ${driveName(i)}`),
          el("span", null, d.role === "empty" ? "nothing in the slot" : `${GB(i.bytes)} · ${i.logical}-byte sectors`),
          el("span", "mut", d.role === "empty" ? `USB ${i.usb}` : `${exact(i.bytes)} · USB ${i.usb}`),
          role ? el("span", "badge " + role[1], role[0] + (d.role === "mounted" ? ": " + d.mounted.join(", ") : "")) : null,
          small ? el("span", "badge warn", "TOO SMALL FOR THE IMAGE") : null);
      if (can) t.addEventListener("click", () => pick(d));
      tiles.appendChild(t);
    }
    return tiles;
  }
  function diskProgress(st) {
    const s = st.status && st.status.state === "running" ? st.status : {}, r = st.request || s;
    const c = el("div", "card");
    const what = r.op === "check" || r.op === "format_check" || r.op === "format" ? r.device : r.op === "write" ? `${base(r.image)} → ${r.device}`
               : r.op === "mame" ? base(r.image) : r.op === "file" ? `${base(r.image)} under ${machineWord(r.machine)}`
               : r.op === "import" ? `${r.file} as ${machineWord(r.machine)}/${r.label}`
               : r.op === "refcheck" ? `${r.device} against the references` : r.op === "reference" ? base(r.image)
               : `${r.label || ""}${r.device ? " · " + r.device : ""}`;
    c.appendChild(el("h2", null, `${s.verify_only ? "VERIFYING" : DISK_DOING[r.op] || "WORKING"} ${what}`));
    const bar = el("div", "dk-bar"), fill = el("div");
    fill.style.width = Math.round((s.progress || 0.02) * 100) + "%";
    bar.appendChild(fill); c.appendChild(bar);
    for (const x of (s.steps || []).slice(-4)) c.appendChild(el("div", "mut", `${x.step}${x.detail ? ": " + x.detail : ""}`));
    // where a long step has got to (the job rewrites it every few seconds: how much is read, how much hashed)
    const last = (s.steps || []).slice(-1)[0];
    if (s.detail && !(last && last.detail === s.detail)) c.appendChild(el("div", "cy dk-live", s.detail));
    c.appendChild(el("div", "mut", st.queued ? "queued: starting…"
                                  : r.op === "write" ? "Leave both drives where they are until it's done."
                                  : "Leave the drive where it is until it's done."));
    return c;
  }
  function diskResult(s, ctl) {
    const c = el("div", "card"), line = (t, cls) => c.appendChild(el("div", cls || null, t));
    const big = (t, cls) => c.appendChild(el("div", "big " + cls, t));
    const reading = s.op === "read" || s.op === "retry";
    if (reading && s.state === "done") {
      const sto = s.stored || {};
      big(sto.new ? "STORED" : "ALREADY IN THE STORE", "ok");
      line(base(sto.path));
      line(`${s.label} · ${s.machine} · ${GB(s.bytes)} (${exact(s.bytes)})${takes(s)} · ${s.reads === 2 ? "read twice, both match" : "read once"}`, "mut");
      line(`SHA-1 ${s.sha1}`, "mut");
      if (s.fingerprint) line(`fingerprint ${s.fingerprint.nonzero.toLocaleString("en-US")} non-zero bytes in the first 64 MiB`, "mut");
      if (s.source) line(`from ${driveName(s.source)}`, "mut");
      line(sto.new ? "Queued for the archive."
           : sto.machine && sto.machine !== s.machine ? `Those bytes were already stored under ${sto.machine}: this read is noted on that image, which stays there.`
           : "Those bytes were already stored: this read is noted on that image.", "mut");
    } else if (reading && s.needs_retry) {
      const d = s.ddrescue || {};
      big("BAD AREAS", "warn");
      line(`${d.rescued_pct}% read · ${d.bad_areas} bad area${d.bad_areas === 1 ? "" : "s"} · ${exact(d.bad_bytes)} not read`);
      line("The deck never retries on its own: each pass spins an old drive up again, so it's your call.", "mut");
      if (ctl) {
        const r = el("button", "primary", "RETRY THE BAD AREAS");
        r.addEventListener("click", () => api("POST", "/api/disk/retry", {machine: s.machine, label: s.label})
          .then(() => toast(`RETRY queued: ${s.label}`)).catch(fail));
        c.appendChild(r);
      } else line("RETRY is on the Pi's own screen.", "mut");
    } else if (s.op === "check" && s.state === "done") {
      big(s.already_written ? "ALREADY WRITTEN" : "TARGET OK", s.already_written ? "cy" : "ok");
      line(`${s.device} · ${driveName(s.identity)} · ${exact((s.identity || {}).bytes)}`);
      line(`for ${base(s.image)} · ${exact(s.bytes)}`, "mut");
      line(s.contents && s.contents.blank ? "It's blank." : "On it now: " + contentsText(s.contents), s.needs_ack ? "warn" : "mut");
      line(`checked ${hms(s.at, true)}: good for 5 minutes`, "mut");
    } else if (s.op === "write" && s.state === "done" && s.verified) {
      big("VERIFIED", "ok");
      line(s.verify_only ? `${s.device} holds ${base(s.image)}: read back twice, both match`
                         : `${base(s.image)} written to ${s.device}, then read back twice: both match`);
      line(`${exact(s.bytes)} · SHA-1 ${s.sha1}`, "mut");
      if (s.untouched_bytes) line(`${GB(s.untouched_bytes)} beyond the image left as it was`, "mut");
      if (ctl && K.mode !== "checklist") {
        const b = el("button", null, "THE SWAP CHECKLIST");
        b.addEventListener("click", () => { K.mode = "checklist"; renderDisk(); });
        c.appendChild(b);
      }
    } else if (s.op === "mame" && s.state === "done" && s.mame) {
      const m = s.mame, [word, cls] = MAME_WORD[m.state === "differs" ? m.verdict : m.state] || ["MAME CHECK", "mut"];
      big(word, cls);
      line(base(s.image));
      if (m.set) line(`MAME ${m.set}${m.desc ? " · " + m.desc : ""} · CHD ${m.chd}`, "mut");
      line(m.why, m.state === "match" ? "mut" : "warn");
      if (m.where && m.where.length) line("Where: " + m.where.slice(0, 6).map(([o, n]) => `${GB(o)} (${n.toLocaleString("en-US")} bytes)`).join(", ")
                                          + (m.places > 6 ? ` and ${m.places - 6} more` : ""), "mut");
    } else if (s.op === "refcheck" && s.state === "done" && s.refcheck) {
      const r = s.refcheck, written = r.verdict === "written";
      const [word, cls] = {match: ["MATCHES A REFERENCE", "ok"], differs: [written ? "DIFFERS: WRITTEN TO" : "DIFFERS", written ? "cy" : "warn"],
                           none: ["NO REFERENCE", "mut"]}[r.state] || ["CHECKED", "mut"];
      big(word, cls);
      line(`${s.device} · ${driveName(s.identity)} · ${exact(r.drive_bytes)} · for ${machineWord(r.machine)}`);
      line(r.why, r.state === "differs" && !written ? "warn" : "mut");
      if (r.where && r.where.length) line("Where: " + r.where.slice(0, 6).map(([o, n]) => `${GB(o)} (${n.toLocaleString("en-US")} bytes)`).join(", ")
                                          + (r.places > 6 ? ` and ${r.places - 6} more` : ""), "mut");
      if ((r.tried || []).length > 1 || (r.state !== "match" && (r.tried || []).length))
        line("Tried: " + r.tried.map(t => t.name + (t.match ? " (matches)" : "")).join(", "), "mut");
      for (const k of r.skipped || []) line(`Left out: ${k.name}: ${k.why}`, "mut");
      line("Only read: nothing was written to the drive.", "mut");
    } else if (s.op === "reference" && s.state === "done") {
      big(s.reference ? "MARKED AS A REFERENCE" : "NOT A REFERENCE", s.reference ? "ok" : "mut");
      line(base(s.image));
      line(s.reference ? (s.reference.note ? "note: " + s.reference.note : "Its record changed; its bytes didn't.")
                       : "Its record changed; its bytes didn't. Drives are no longer checked against it.", "mut");
    } else if (s.op === "import" && s.state === "done") {
      big("IMPORTED", "ok");
      line(base((s.stored || {}).path || ""));
      line(`${machineWord(s.machine)} · ${GB(s.bytes)}${takes(s)} · SHA-1 ${(s.sha1 || "").slice(0, 8)} · queued for the archive`, "mut");
    } else if (s.op === "file" && s.state === "done") {
      big(`FILED UNDER ${machineWord(s.machine)}`, "ok");
      line(base(s.image));
      line(s.filed ? `It was under ${machineWord(s.filed.from)}. Only its record changed: the image stays where it is.` : "It was already filed there.", "mut");
    } else if (s.op === "format_check" && s.state === "done") {
      big("FORMAT CHECK PASSED", "ok");
      line(`${s.device} · ${driveName(s.identity)} · ${exact((s.identity || {}).bytes)}`);
      line(s.contents && s.contents.blank ? "It's blank." : "On it now: " + contentsText(s.contents), s.needs_ack ? "warn" : "mut");
      line(`checked ${hms(s.at, true)}: good for 5 minutes`, "mut");
    } else if (s.op === "format" && s.state === "done" && s.verified) {
      const lay = s.layout || {}, k = s.kernel || {};
      big("FORMATTED", "ok");
      line(`${s.device} is now ${lay.table === "gpt" ? "GPT" : "MBR"} with one ${s.made} partition${s.label ? " '" + s.label + "'" : ""}, ${GB(lay.bytes)}`);
      line(`${exact(s.bytes)} written, then read back twice: both match`, "mut");
      line(k.current ? "The Pi sees the new partition."
                     : "The Pi still lists the old partitions. Switch the dock off and on (or pull the reader) before you use this drive here.", k.current ? "mut" : "warn");
    } else {
      big(s.op === "check" ? "TARGET REFUSED" : s.op === "format_check" ? "FORMAT REFUSED" : s.op === "format" ? (s.written ? "FAILED" : "NOT FORMATTED")
          : s.op === "write" ? (s.written ? "FAILED" : "NOT WRITTEN") : "STOPPED", "bad");
      // When it happened: this card is the last job's until the next one, and "another disk read or write is running" an hour
      // later read as busy now (the audit, 2026-11-17).
      const when = s.finished_at || s.at;
      if (when) line(`the last job, at ${hms(when, true)}`, "mut");
      line(s.error || "");
      if (s.hint) line("→ " + s.hint, "mut");
      if (s.op === "format" && s.written) line("The format had started: the drive has no usable filesystem now. Format it again.", "warn");
      if (s.op === "write" && s.written) line("The drive was being written, so it holds part of the image: don't put it in a machine.", "warn");
    }
    return c;
  }
  function machineRow() {
    const row = el("div", "btnrow");
    row.style.alignItems = "center";
    const cur = K.machine ? K.machineName : ((S.st && (S.st.machine_name || S.st.machine)) || null);
    const other = el("button", null, "OTHER MACHINE");
    other.addEventListener("click", async () => {
      const m = await pickRosterMachine("Which machine is this drive from?", K.machine || (S.st && S.st.machine), true);
      if (m) { K.machine = m.slug; K.machineName = m.name; renderDisk(); }
    });
    add(row, el("b", null, "FOR"), el("span", "chip", cur || "NOT ARCADE"), other);
    if (K.machine !== "unassigned" && (K.machine || (S.st && S.st.machine))) {   // one tap for a drive that is no machine's
      const misc = el("button", null, "NOT ARCADE");
      misc.addEventListener("click", () => { K.machine = NOT_ARCADE.slug; K.machineName = NOT_ARCADE.name; renderDisk(); });
      row.appendChild(misc);
    }
    if (K.machine) {
      const back = el("button", null, "CURRENT");
      back.addEventListener("click", () => { K.machine = K.machineName = null; renderDisk(); });
      row.appendChild(back);
    }
    return row;
  }
  // Note §1 row 10: a swap means switching the cabinet off, which would cut a Pi that runs from the cabinet's 12 V buck
  const powerNote = () => el("div", "warn dk-power",
    "Run the Pi from its wall supply for this, not the 12 V buck off the cabinet: the cabinet gets switched off to pull the drive.");
  function diskReadPanel(B, st) {
    const p = el("div", "card"), ds = st.disks || [];
    p.appendChild(powerNote());
    const src = K.src && ds.find(d => d.name === K.src.name && d.role === "ok" && sameDrive(d.identity, K.src.identity));
    if (K.src && !src) K.src = null;                 // taken off, or another drive in its place: pick it again
    add(p, el("h2", null, "1 · SOURCE"),
        driveTiles(st, d => { K.src = {name: d.name, identity: d.identity}; renderDisk(); }, src, 0), driveInfoBlock(st));
    add(p, el("h2", null, "2 · WHAT IT IS"));
    const seg = el("div", "seg");
    for (const [k, t] of DISK_MEDIA) {
      const b = el("button", K.media === k ? "on" : null, t);
      b.addEventListener("click", () => { K.media = k; renderDisk(); });
      seg.appendChild(b);
    }
    add(p, seg, el("div", "mut", "The dock can't tell a disk from a card: say which it is."));
    if (K.media === "cf") p.appendChild(cfWarning(false));
    p.appendChild(machineRow());
    const lb = el("button", null, K.label ? "LABEL: " + K.label : "TYPE A LABEL");
    lb.addEventListener("click", async () => {
      const v = await keypad({title: "A label for the image (e.g. WW-HDD, BOOT-CF)", max: 40, value: K.label || ""});
      if (v == null) return;
      const t = v.replace(/ /g, "-");
      if (t && !DISK_LABEL.test(t)) return toast("A label is letters, digits, '.', '_' and '-': it becomes the file name", "warn", 6000);
      K.label = t || null; renderDisk();
    });
    p.appendChild(lb);
    add(p, el("h2", null, "3 · READ"));
    const go = el("button", "primary dk-go", "READ");
    go.disabled = !(src && K.media && K.label && st.store.mounted && st.spool && !st.busy);
    go.addEventListener("click", () => {
      const body = Object.assign({device: src.name, identity: src.identity, label: K.label, media: K.media},
                                 K.machine ? {machine: K.machine} : {});
      api("POST", "/api/disk/read", body).then(() => toast(`READ queued: ${src.name} as ${K.label}`)).catch(e => { fail(e); loadDisk(); });
    });
    const why = !st.store.mounted ? "waits for the image store" : st.busy ? "a disk job is running" : !src ? "pick the source"
              : !K.media ? "say what it is" : !K.label ? "type a label"
              : K.media === "hdd" ? "one pass with no retries: on bad areas it stops, and RETRY is your call"
              : "reads it, then again past the cache: the two must match";
    add(p, go, el("span", "mut", "  " + why));
    B.appendChild(p);
  }
  async function pickDiskImage() {
    const imgs = K.images || [];
    const pick = await pickFrom("Which image goes onto the drive?", imgs.map(x => ({
      key: x.image, title: x.label || base(x.image), find: [x.image.toLowerCase(), (x.label || "").toLowerCase(), x.machine || ""],
      sub: `${x.machine} · ${GB(x.bytes)} · ${(x.media || "").toUpperCase()} · ${stamp(x.started)}${x.source ? " · from " + x.source : ""}`})),
      K.image && K.image.image);
    if (!pick) return;
    K.image = imgs.find(x => x.image === pick); renderDisk();
  }
  function diskWrite(ack, verifyOnly) {
    const body = {image: K.image.image, device: K.target.name};
    if (verifyOnly) body.verify_only = true;
    if (ack) body.ack = true;
    return api("POST", "/api/disk/write", body)
      .then(() => toast(verifyOnly ? `VERIFY queued: ${K.target.name}` : `WRITE armed: ${K.image.label} → ${K.target.name}`))
      .catch(e => { fail(e); renderDisk(); });       // refused: a fresh hold button replaces the spent one
  }
  function diskWritePanel(B, st) {
    const p = el("div", "card"), ds = st.disks || [], s = st.status || {}, imgs = K.images || [];
    p.appendChild(powerNote());
    if (K.image && !imgs.some(i => i.image === K.image.image)) K.image = null;
    const tgt = K.target && ds.find(d => d.name === K.target.name && d.role === "ok" && sameDrive(d.identity, K.target.identity));
    if (K.target && !tgt) K.target = null;
    add(p, el("h2", null, "1 · IMAGE"));
    const ir = el("div", "btnrow");
    ir.style.alignItems = "center";
    if (K.image) add(ir, el("span", "chip", K.image.label || base(K.image.image)),
                     el("span", "mut", `${K.image.machine} · ${GB(K.image.bytes)} · ${stamp(K.image.started)} · SHA-1 ${(K.image.sha1 || "").slice(0, 8)}`));
    const pick = el("button", null, K.image ? "OTHER IMAGE" : "PICK AN IMAGE");
    pick.disabled = !imgs.length;
    pick.addEventListener("click", pickDiskImage);
    ir.appendChild(pick);
    p.appendChild(ir);
    if (K.image) p.appendChild(checkLine(K.image) || el("span"));
    if (!imgs.length) p.appendChild(el("div", "mut", st.store.mounted ? "No images in the store yet: READ a drive first."
                                                                    : "The images are on the image store: plug it in."));
    add(p, el("h2", null, "2 · TARGET"),
        driveTiles(st, d => { K.target = {name: d.name, identity: d.identity}; renderDisk(); }, tgt, K.image ? K.image.bytes : 0),
        driveInfoBlock(st));
    if (tgt && !tgt.rotational) p.appendChild(cfWarning(true));
    add(p, el("h2", null, "3 · TARGET CHECK"));
    // RESTORE CHECK is the owner's deliberate way to put an image back on the drive it came from (2026-11-16): the same check,
    // with the one refusal ("this is the drive the image came from") lifted and the overwrite always acknowledged.
    const askCheck = restore => api("POST", "/api/disk/check", Object.assign({image: K.image.image, device: tgt.name, identity: tgt.identity},
                                                                           restore ? {restore: true} : {}))
      .then(() => toast(`${restore ? "RESTORE" : "TARGET"} CHECK queued: ${tgt.name}`)).catch(fail);
    const chk = el("button", null, "TARGET CHECK"), rst = el("button", null, "RESTORE CHECK"), cr = el("div", "btnrow");
    chk.disabled = rst.disabled = !(K.image && tgt && st.store.mounted && st.spool && !st.busy);
    chk.addEventListener("click", () => askCheck(false));
    rst.addEventListener("click", () => askCheck(true));
    add(cr, chk, rst);
    add(p, cr, el("div", "mut", "TARGET CHECK reads the drive's identity, its size and what's on it now: nothing is written. "
                                + "RESTORE CHECK is the same for the drive this image came from, to put the image back on it."));
    add(p, el("h2", null, "4 · WRITE"));
    const now = (Date.now() + S.offset) / 1000;
    const ready = K.image && tgt && !st.busy && s.op === "check" && s.state === "done" && s.target_ok === true
                  && String(s.image || "").endsWith("/" + K.image.image) && s.device === tgt.name && now - (s.at || 0) < 300;
    clearTimeout(K.expT);
    if (!ready) {
      p.appendChild(el("div", "mut", "After a TARGET CHECK of this image and drive that passed (good for 5 minutes)."));
    } else {
      K.expT = setTimeout(renderDisk, Math.max(0, 300 - (now - s.at)) * 1000 + 500);   // the check runs out
      if (s.already_written) {
        p.appendChild(el("div", "cy", `${tgt.name} already holds this image.`));
        const v = el("button", "primary", "VERIFY ONLY");
        v.addEventListener("click", () => diskWrite(false, true));
        add(p, v, el("span", "mut", "  reads it back twice: nothing is written"));
      } else {
        const acked = K.ackFor === s.job;
        if (s.needs_ack) {
          p.appendChild(el("div", "warn dk-over", s.restore
            ? `RESTORE. ${tgt.name} is the drive this image came from. Writing puts the image from ${stamp(K.image.started)} back and replaces `
              + `everything on it now: ${contentsText(s.contents)}.`
            : `NOT BLANK. On ${tgt.name} now: ${contentsText(s.contents)}. Writing replaces all of it.`));
          const ack = el("button", "dk-ack" + (acked ? " on" : ""), (acked ? "✓ " : "") + (s.restore ? "OVERWRITE THE ORIGINAL: I'M SURE" : "OVERWRITE IT: I'M SURE"));
          ack.addEventListener("click", () => { K.ackFor = acked ? null : s.job; renderDisk(); });
          p.appendChild(ack);
        }
        if (!s.needs_ack || acked) {
          const label = s.restore ? `HOLD 3 S TO RESTORE ${K.image.label} → ${tgt.name}`
                      : s.needs_ack ? `HOLD 3 S TO OVERWRITE ${tgt.name} WITH ${K.image.label}` : `HOLD 3 S TO WRITE ${K.image.label} → ${tgt.name}`;
          add(p, holdButton(label, 3000, () => diskWrite(!!s.needs_ack && acked, false), K, renderDisk),
              el("div", "mut", "The hold arms it for 30 s. The drive is written, then read back twice."));
        }
      }
    }
    B.appendChild(p);
  }
  // --- FORMAT (docs/plans/2026-11-16-restore-and-format.md) ---------------------------------------------------------
  // A quick format of a drive: a disk write (hard rule 6), so it goes the way WRITE goes: pick, a check that reads and writes nothing, the
  // acknowledgement when the drive isn't blank, a hold on this screen. What is made comes from the check the job ran, not from this page.
  // K.fmt is made on first use (not in K's literal): {drive, fs, label}.
  const FORMAT_FS = [["fat32", "FAT32", "Reads everywhere. No file over 4 GB, no drive over 2 TB."],
                     ["exfat", "exFAT", "Big files and big drives. Windows, macOS, cameras; older gear may not read it."],
                     ["ext4", "ext4", "Linux only."]];
  async function loadFormats() {
    try { K.formats = (await api("GET", "/api/disk/formats")).formats; } catch (e) { K.formats = []; }
    if (S.view === "disk" && K.mode === "format") renderDisk();
  }
  function diskFormat(ack) {
    const body = {device: K.fmt.drive.name};
    if (ack) body.ack = true;
    return api("POST", "/api/disk/format", body).then(() => toast(`FORMAT armed: ${K.fmt.drive.name}`)).catch(e => { fail(e); renderDisk(); });
  }
  function diskFormatPanel(B, st) {
    const f = K.fmt = K.fmt || {drive: null, fs: null, label: ""};
    const p = el("div", "card"), ds = st.disks || [], s = st.status || {};
    const drv = f.drive && ds.find(d => d.name === f.drive.name && d.role === "ok" && sameDrive(d.identity, f.drive.identity));
    if (f.drive && !drv) f.drive = null;
    if (s.op === "format" && s.job && K.fmtSeen !== s.job && s.state !== "running") { K.fmtSeen = s.job; loadFormats(); }   // a format just ended: the list below is stale
    p.appendChild(el("div", "mut", "A quick format: a new partition table and one empty filesystem. It takes seconds, and what was on the drive is no longer reachable."));
    add(p, el("h2", null, "1 · DRIVE"), driveTiles(st, d => { f.drive = {name: d.name, identity: d.identity}; renderDisk(); }, drv, 0), driveInfoBlock(st));
    add(p, el("h2", null, "2 · FILESYSTEM"));
    const seg = el("div", "seg");
    for (const [k, t] of FORMAT_FS) {
      const b = el("button", f.fs === k ? "on" : null, t);
      b.addEventListener("click", () => { f.fs = k; renderDisk(); });
      seg.appendChild(b);
    }
    const note = FORMAT_FS.find(x => x[0] === f.fs);
    add(p, seg, el("div", "mut", note ? note[2] : "Pick one."));
    const lb = el("button", null, f.label ? "LABEL: " + f.label : "LABEL: NONE (TAP TO TYPE ONE)");
    lb.addEventListener("click", async () => {
      const v = await keypad({title: "A name for the drive, up to 11 (A-Z, 0-9, _ and -), or nothing", max: 11, value: f.label || ""});
      if (v == null) return;
      const t = v.trim().toUpperCase().replace(/ /g, "_");
      if (t && !/^[A-Z0-9][A-Z0-9_-]{0,10}$/.test(t)) return toast("A drive's name here is up to 11 of A-Z, 0-9, _ and -", "warn", 6000);
      f.label = t; renderDisk();
    });
    p.appendChild(lb);
    add(p, el("h2", null, "3 · FORMAT CHECK"));
    const chk = el("button", null, "FORMAT CHECK");
    chk.disabled = !(drv && f.fs && st.store.mounted && st.spool && !st.busy);
    chk.addEventListener("click", () => api("POST", "/api/disk/format-check", {device: drv.name, identity: drv.identity, fs: f.fs, label: f.label})
      .then(() => toast(`FORMAT CHECK queued: ${drv.name}`)).catch(fail));
    add(p, chk, el("div", "mut", !st.store.mounted ? "Waits for the image store: every format is logged there, and it is where the check looks for an image of the drive."
                                : "Reads what is on the drive now and looks in the store for an image of it: nothing is written."));
    add(p, el("h2", null, "4 · FORMAT"));
    const now = (Date.now() + S.offset) / 1000, lay = s.layout || {};
    const ready = drv && !st.busy && s.op === "format_check" && s.state === "done" && s.target_ok === true && s.device === drv.name
                  && lay.fs === f.fs && (s.label || "") === (f.label || "") && now - (s.at || 0) < 300;
    clearTimeout(K.expT);
    if (!ready) {
      p.appendChild(el("div", "mut", "After a FORMAT CHECK of this drive, filesystem and label that passed (good for 5 minutes)."));
    } else {
      K.expT = setTimeout(renderDisk, Math.max(0, 300 - (now - s.at)) * 1000 + 500);
      const want = FORMAT_FS.find(x => x[0] === f.fs)[1];
      p.appendChild(el("div", null, `${drv.name} becomes ${lay.table === "gpt" ? "GPT" : "MBR"} with one ${lay.made} partition${s.label ? " '" + s.label + "'" : ""}, ${GB(lay.bytes)}.`));
      if (lay.made !== want) p.appendChild(el("div", "warn", `This card is too small for ${want}: it gets ${lay.made}.`));
      const acked = K.ackFor === s.job;
      if (s.contents && s.contents.blank) p.appendChild(el("div", "mut", "It's blank: there is nothing on it to lose."));
      else {
        const from = (s.stored || []).filter(e => e.from_this_drive), same = (s.stored || []).filter(e => e.head_same);
        if (s.warn_no_image) {
          const box = el("div", "warn dk-over");
          add(box, el("b", null, "THE STORE HAS NO IMAGE OF WHAT IS ON THIS DRIVE NOW."),
              el("div", null, `On ${drv.name}: ${contentsText(s.contents)}. A format makes all of it unreachable.`),
              from.length ? el("div", null, `An image was read from this drive (${from[0].label}, ${String(from[0].date || "").slice(0, 10)}), but the drive has changed since then.`) : null);
          const first = el("button", "primary", "IMAGE IT FIRST");
          first.addEventListener("click", () => { K.src = {name: drv.name, identity: drv.identity}; K.mode = "read"; renderDisk(); });
          add(box, add(el("div", "btnrow"), first), el("div", null, "That takes you to READ with this drive picked. Or carry on below."));
          p.appendChild(box);
        } else {
          p.appendChild(el("div", "warn dk-over", `NOT BLANK. On ${drv.name} now: ${contentsText(s.contents)}. A format makes all of it unreachable.`));
          p.appendChild(el("div", "mut", `The store has it: ${same.map(e => e.label).join(", ")}. This drive still starts with the same bytes as that image (the first 64 MB are compared, not the whole drive).`));
        }
        const ack = el("button", "dk-ack" + (acked ? " on" : ""), (acked ? "✓ " : "") + (s.warn_no_image ? "ERASE IT WITH NO IMAGE: I'M SURE" : "ERASE IT: I'M SURE"));
        ack.addEventListener("click", () => { K.ackFor = acked ? null : s.job; renderDisk(); });
        p.appendChild(ack);
      }
      if (!s.needs_ack || acked)
        add(p, holdButton(`HOLD 3 S TO FORMAT ${drv.name} AS ${lay.made}`, 3000, () => diskFormat(!!s.needs_ack && acked), K, renderDisk),
            el("div", "mut", "The hold arms it for 30 s. The filesystem is made and checked in the store first, then written and read back twice."));
    }
    B.appendChild(p);
    const log = el("div", "card"), rows = K.formats || [];
    log.appendChild(el("h2", null, "Latest formats"));
    if (!rows.length) log.appendChild(el("div", "mut", st.store.mounted ? "None yet. Each format is logged on the image store." : "The log is on the image store: plug it in."));
    for (const r of rows)
      log.appendChild(add(el("div", "dk-fmtrow"),
        el("b", null, `${String(r.date || "").slice(0, 16).replace("T", " ")} · ${r.device}${r.target ? " · " + r.target : ""}`),
        el("div", r.state === "verified" ? "ok" : "bad", r.state === "verified"
          ? `${r.table === "gpt" ? "GPT" : "MBR"}, ${r.fs}${r.label ? " '" + r.label + "'" : ""}: verified`
          : `stopped: ${r.error || "no reason recorded"}${r.written ? " (the format had started)" : " (nothing was written)"}`)));
    B.appendChild(log);
  }
  async function importFile(f) {
    const m = await pickRosterMachine(`Which machine is ${f.name} from?`, null, true);
    if (!m) return;
    const media = await choose(`${f.name}: what is it an image of?`, "It is filed like a READ of that kind of drive.",
                               DISK_MEDIA.map(([k, t], i) => [k, t, i === 0]));
    if (!media) return;
    const label = await keypad({title: "Its label (it becomes the file's name)", max: 40, value: f.label});
    if (!label) return;
    if (!DISK_LABEL.test(label)) return toast("A label is letters, digits, '.', '_' and '-' (up to 40)", "warn", 6000);
    api("POST", "/api/disk/import", {file: f.name, machine: m.slug, label, media})
      .then(() => toast(`IMPORT queued: ${f.name} → ${machineWord(m.slug)}/${label}`)).catch(fail);
  }
  // The MAME CHD check (Task 3): what the sidecar's "mame" says, as a tag on the image and as the verdict's big word.
  const MAME_WORD = {match: ["MAME DISK: MATCH", "ok"], written: ["MAME DISK, WRITTEN TO", "cy"], other: ["NOT MAME'S DISK", "warn"],
                     shorter: ["SHORTER THAN MAME'S DISK", "warn"], no_reference: ["NO REFERENCE CHD", "mut"], no_disk: ["NO MAME DISK", "mut"]};
  const loadChds = () => api("GET", "/api/disk/chd").then(r => { K.chds = r; renderDisk(); }).catch(() => {});

  // --- the integrity sweep and REFERENCES (docs/plans/2026-12-08-sweep-and-fixtures.md) --------------------------------------
  // gatbox-disk-sweep re-hashes each stored image once a week and verifies the CHDs; gatbox-web only reads what it found. A
  // reference is an image marked as known good, or a CHD in _chd/: a drive is checked against them by reading it, never writing.
  const CHECK_WORD = {mismatch: "MISMATCH", unstable: "READS DIFFER", unreadable: "READ ERROR", size: "WRONG SIZE", gone: "IMAGE GONE",
                      no_record: "NO RECORD", bad: "CHD FAILED"};
  const day = t => stamp(t).slice(0, 10);
  const daysAgo = t => {
    const d = Math.floor(((Date.now() + S.offset) / 1000 - t) / 86400);
    return d <= 0 ? "today" : d === 1 ? "yesterday" : `${d} days ago`;
  };
  function checkTag(c) {                             // one image's or CHD's last check, as a tag; nothing before the sweep's first run
    if (!c || !c.state) return K.sweep && K.sweep.ran ? el("span", "tag mut", "NOT CHECKED YET") : null;
    if (c.level === "ok") return el("span", "tag ok", "CHECKED " + daysAgo(c.at).toUpperCase());
    return el("span", "tag " + (c.level === "info" ? "mut" : c.level), CHECK_WORD[c.state] || c.state.toUpperCase());
  }
  function checkLine(x) {                            // a failed check in words, with the archive's copy beside it
    const c = x.check;
    if (!c || (c.level !== "bad" && c.level !== "warn")) return null;
    if (c.level === "warn") return el("div", "warn", `Its last check: ${c.words}.`);
    const ac = x.archive_check;
    return el("div", "bad", `${CHECK_WORD[c.state] || c.state.toUpperCase()}, ${day(c.at)}: ${c.words}`
              + (x.started ? ` (read ${day(x.started)})` : "") + ". Don't write it."
              + (ac && ac.state === "match" ? ` The archive's copy (checked ${day(ac.at)}) matches.`
                 : x.archive === "uploaded" ? " The archive has a copy." : ""));
  }
  function integrityText(sw, imgs) {                 // [text, class] for the store line; null when the sweep isn't installed
    if (!sw || !sw.installed) return null;
    const n = sw.counts || {}, run = sw.run || {}, cur = sw.current;
    if (sw.running && cur) return [`INTEGRITY: checking ${base(cur.image || cur.key || "")}`
                                   + (cur.bytes ? ` (${Math.floor(100 * (cur.done || 0) / cur.bytes)} %)` : ""), "cy"];
    if (!sw.ran) return [`INTEGRITY: not checked yet${sw.asked ? " · SWEEP NOW asked" : " (the sweep runs every 4 hours)"}`, "mut"];
    const what = `${sw.images} image${sw.images === 1 ? "" : "s"} and ${sw.chds} CHD${sw.chds === 1 ? "" : "s"}`;
    const state = n.bad ? `${n.bad} FAILED` : n.warn ? `${n.warn} read error${n.warn === 1 ? "" : "s"}, tried again next run` : "all match";
    const arc = (imgs || []).filter(x => x.archive_check && x.archive_check.at), held = (imgs || []).filter(x => x.archive === "held");
    const arcBad = arc.filter(x => x.archive_check.state !== "match").length;
    return [`INTEGRITY: ${what}, ${state} · last check ${stamp(run.ended || run.started)}`
            + (arc.length ? ` · the archive's copies: ${arc.length} checked, ${arcBad ? arcBad + " with a problem" : "all match"}` : "")
            + (held.length ? ` · ${held.length} damaged there, held` : ""),
            n.bad ? "bad" : n.warn || arcBad || held.length ? "warn" : "mut"];
  }
  const loadRefs = () => api("GET", "/api/disk/references").then(r => { K.refs = r; renderDisk(); }).catch(() => {});
  function refcheckFor() {                           // the FOR machine; NOT ARCADE (unassigned): every reference
    return K.machine || (S.st && S.st.machine) || "unassigned";
  }
  async function markReference() {
    const imgs = (K.images || []).filter(x => !x.reference && x.sha256);
    const pick = await pickFrom("Which image is known good?", imgs.map(x => ({
      key: x.image, title: x.label || base(x.image), find: [x.image.toLowerCase(), (x.label || "").toLowerCase(), x.machine || ""],
      sub: `${machineWord(x.machine)} · ${GB(x.bytes)} · ${(x.media || "").toUpperCase()} · ${stamp(x.started)}`})));
    if (!pick) return;
    const note = await keypad({title: "Where it's known good (e.g. RAN IN THE CABINET): optional", max: 120, keep: true});
    if (note === null) return;
    api("POST", "/api/disk/reference", {image: pick, mark: true, note})
      .then(() => toast(`MARK queued: ${base(pick)}`)).catch(fail);
  }
  function referencesCard(st) {
    const c = el("div", "card dk-refs"), ctl = S.local, R = K.refs;
    add(c, el("h2", null, "References"),
        el("div", "mut", "Known-good copies a drive is checked against: images marked here, and MAME's own disks in the store's _chd folder."));
    if (!st.store.mounted) { c.appendChild(el("div", "mut", "Plug in the image store to see them.")); return c; }
    if (R === undefined) { K.refs = null; loadRefs(); }
    if (!R) { c.appendChild(el("div", "mut", "Reading the references…")); return c; }
    if (ctl) {                                       // CHECK A DRIVE: reads it, writes nothing
      add(c, el("h3", null, "Check a drive"));
      const ds = st.disks || [];
      const src = K.rsrc && ds.find(d => d.name === K.rsrc.name && d.role === "ok" && sameDrive(d.identity, K.rsrc.identity));
      if (K.rsrc && !src) K.rsrc = null;
      add(c, driveTiles(st, d => { K.rsrc = {name: d.name, identity: d.identity}; renderDisk(); }, src, 0), machineRow());
      const go = el("button", "primary", "CHECK AGAINST THE REFERENCES");
      go.disabled = !(src && st.spool && !st.busy);
      go.addEventListener("click", () => api("POST", "/api/disk/refcheck", {device: src.name, identity: src.identity, machine: refcheckFor()})
        .then(() => toast(`CHECK queued: ${src.name}`)).catch(e => { fail(e); loadDisk(); }));
      const m = refcheckFor();
      add(c, add(el("div", "btnrow"), go), el("div", "mut", (m === "unassigned" ? "Against every reference (NOT ARCADE)." : `Against ${machineWord(m)}'s references.`)
                                              + " It reads the drive once and writes nothing to it."));
    } else c.appendChild(el("div", "mut", "CHECK, MARK and WRITE IT are on the Pi's own screen."));
    const refs = R.references || [], chds = R.chds || [];
    add(c, el("h3", null, `Marked images (${refs.length})`));
    if (!refs.length) c.appendChild(el("div", "mut", "None yet. Mark an image you know works, such as a card that ran the game."));
    for (const r of refs) {
      const row = el("div", "dk-img");
      add(row, el("b", null, (r.label || base(r.key)) + " "),
          r.media ? el("span", "tag cy", r.media.toUpperCase()) : null,
          MAME_WORD[r.mame] ? el("span", "tag " + MAME_WORD[r.mame][1], MAME_WORD[r.mame][0]) : null,
          checkTag(r.check),
          el("div", "mut", `${machineWord(r.machine)} · ${GB(r.bytes)} · SHA-256 ${(r.sha256 || "").slice(0, 8)}${r.at ? " · marked " + day(r.at) : ""}`),
          r.note ? el("div", null, "note: " + r.note) : null,
          r.distrust ? el("div", "warn", `Left out of every check: ${r.distrust}.`) : null);
      if (ctl) {
        const img = (K.images || []).find(x => x.image === r.key);
        const w = el("button", null, "WRITE IT"), nb = el("button", null, "NOTE"), ub = el("button", null, "UNMARK");
        w.disabled = !img || !!r.distrust;
        w.addEventListener("click", () => { K.image = img; K.mode = "write"; renderDisk(); });
        nb.disabled = ub.disabled = st.busy;
        nb.addEventListener("click", async () => {
          const note = await keypad({title: "Where it's known good", max: 120, value: r.note || "", keep: true});
          if (note === null) return;
          api("POST", "/api/disk/reference", {image: r.key, mark: true, note}).then(() => toast("NOTE queued")).catch(fail);
        });
        ub.addEventListener("click", async () => {
          if (!await confirmBox(`UNMARK ${r.label || base(r.key)}?`, "Drives are no longer checked against it. The image stays in the store.", "UNMARK")) return;
          api("POST", "/api/disk/reference", {image: r.key, mark: false}).then(() => toast(`UNMARK queued: ${r.label || base(r.key)}`)).catch(fail);
        });
        row.appendChild(add(el("div", "btnrow"), w, nb, ub));
      }
      c.appendChild(row);
    }
    if (ctl) {
      const mk = el("button", null, "MARK AN IMAGE AS A REFERENCE");
      mk.disabled = st.busy || !(K.images || []).some(x => !x.reference && x.sha256);
      mk.addEventListener("click", markReference);
      c.appendChild(add(el("div", "btnrow"), mk));
    }
    add(c, el("h3", null, `MAME's disks in _chd (${chds.length})`));
    if (!chds.length) c.appendChild(el("div", "mut", "None. Copy MAME's CHD for a game into the store's _chd folder."));
    for (const r of chds) {
      add(c, add(el("div", "dk-img"), el("b", null, r.label + " "), checkTag(r.check),
                 el("div", "mut", (r.set ? `MAME ${r.set}${r.desc ? " · " + r.desc : ""}${r.disk ? " · disk " + r.disk : ""}` : "not a MAME disk this Pi knows")
                                  + (r.bytes ? " · " + GB(r.bytes) : "")),
                 r.distrust ? el("div", "warn", `Left out of every check: ${r.distrust}.`) : null));
    }
    return c;
  }
  function diskImagesCard(st) {
    const c = el("div", "card"), imgs = K.images;
    c.appendChild(el("h2", null, "Images in the store"));
    if (!st.store.mounted) { c.appendChild(el("div", "mut", "Plug in the image store to see its images.")); return c; }
    if (!imgs) { c.appendChild(el("div", "mut", "Reading the store's list…")); return c; }
    // IMPORT: image files copied into the store's _incoming folder from a laptop (the owner, 2026-11-17)
    const inc = (K.incoming && K.incoming.files) || [];
    if (inc.length) {
      const box = el("div", "dk-incoming");
      box.appendChild(el("h3", null, `Waiting to import (${inc.length})`));
      for (const f of inc) {
        const r = el("div", "dk-img");
        add(r, el("b", null, f.name + " "), el("span", "mut", GB(f.bytes)),
            f.settled ? null : el("span", "tag warn", "STILL ARRIVING"));
        if (S.local && f.settled) {
          const b = el("button", "mini primary", "IMPORT");
          b.disabled = st.busy;
          b.addEventListener("click", () => importFile(f));
          r.appendChild(b);
        }
        box.appendChild(r);
      }
      c.appendChild(box);
    }
    if (!imgs.length) { c.appendChild(el("div", "mut", inc.length ? "None in the store yet." : "None yet: READ a drive and its image lands here.")); return c; }
    for (const x of imgs.slice(0, 20)) {
      const sp = x.sending || {}, pct = sp.parts ? Math.floor(100 * (sp.have || 0) / sp.parts) : 0;
      const r = el("div", "dk-img"), arch = {pending: ["ARCHIVE PENDING", "mut"], uploaded: ["ARCHIVED", "ok"], none: ["NOT QUEUED (FILE UNDER queues it)", "mut"],
                                             sending: [sp.checking ? "ARCHIVE CHECKING IT" : `SENDING ${pct} %`, "cy"],
                                             held: ["ARCHIVE COPY DAMAGED, HELD", "warn"]}[x.archive];
      const ac = x.archive_check;
      add(r, el("b", null, (x.label || base(x.image)) + " "),
          x.media ? el("span", "tag cy", x.media.toUpperCase()) : null,
          x.imported ? el("span", "tag cy", "IMPORTED") : el("span", "tag " + (x.reads === 2 ? "ok" : "mut"), x.reads === 2 ? "READ TWICE, MATCH" : "READ ONCE"),
          arch ? el("span", "tag " + arch[1], arch[0]) : null,
          MAME_WORD[x.mame] ? el("span", "tag " + MAME_WORD[x.mame][1], MAME_WORD[x.mame][0]) : null,
          x.reference ? el("span", "tag cy", "REFERENCE") : null,
          checkTag(x.check),
          el("div", "mut", `${machineWord(x.machine)} · ${GB(x.bytes)}${takes(x)} · ${stamp(x.started)} · SHA-1 ${(x.sha1 || "").slice(0, 8)}`
                           + (x.source ? " · from " + x.source : "")
                           + (x.fingerprint != null ? " · fingerprint " + x.fingerprint.toLocaleString("en-US") : "")
                           + (x.also_read ? ` · read again ${x.also_read} time${x.also_read > 1 ? "s" : ""}` : "")
                           + (ac && ac.at ? ` · the archive's copy checked ${day(ac.at)}: ${ac.state === "match" ? "matches" : CHECK_WORD[ac.state] || ac.state}` : "")),
          checkLine(x),
          x.archive === "held" && x.archive_why ? el("div", "warn", x.archive_why) : null);
      if (S.local && x.machine && x.machine !== "unassigned") {
        const mb = el("button", "mini", x.mame && x.mame !== "not run" ? "MAME CHECK AGAIN" : "MAME CHECK");
        mb.disabled = st.busy;
        mb.addEventListener("click", () => api("POST", "/api/disk/mame", {image: x.image}).then(() => toast(`MAME CHECK queued: ${x.label || base(x.image)}`)).catch(fail));
        r.appendChild(mb);
      }
      if (S.local) {                                 // which machine it is for, or NOT ARCADE: only its record changes
        const fb = el("button", "mini", "FILE UNDER");
        fb.disabled = st.busy;
        fb.addEventListener("click", async () => {
          const m = await pickRosterMachine(`File ${x.label || base(x.image)} under`, x.machine, true);
          if (!m || m.slug === x.machine) return;
          api("POST", "/api/disk/file", {image: x.image, machine: m.slug})
            .then(() => toast(`FILE UNDER ${machineWord(m.slug)} queued: ${x.label || base(x.image)}`)).catch(fail);
        });
        r.appendChild(fb);
      }
      c.appendChild(r);
    }
    if (imgs.length > 20) c.appendChild(el("div", "mut", `and ${imgs.length - 20} older ones`));
    // the drain to the archive (gatbox-disk-send, the home network only): what its last run did, and why nothing is moving
    const sd = K.send;
    c.appendChild(el("div", "mut dk-send", !sd ? "To the archive: not run yet (it sends over the home network only, every 15 minutes)."
      : `To the archive: ${sd.sent} image${sd.sent === 1 ? "" : "s"} there · ${sd.why || sd.result}${sd.at ? " · " + stamp(sd.at) : ""}`));
    if (K.chds === undefined) { K.chds = null; loadChds(); }
    const cs = (K.chds && K.chds.chds) || [], named = cs.filter(x => x.mame).length;
    c.appendChild(el("div", "mut dk-chds", !K.chds ? "Reading the reference CHDs…"
      : `Reference CHDs for the MAME check: ${cs.length} in the store's _chd folder${cs.length ? `, ${named} of them MAME disks this Pi knows` : ": copy MAME's CHDs for your games there"}.`));
    return c;
  }
  // --- DRIVE INFO ---------------------------------------------------------------------------------------------------
  // What the drive told udev about itself when it was plugged in (its own IDENTIFY), and what the kernel knows. Nothing is
  // sent to the drive from here: the dock hangs on SMART and native-max commands and has to be reset (the Pi, 2026-11-14),
  // so health and the HPA's real size are not read. What udev did not keep is "not reported", never a guess.
  const SATA_GBPS = {1: "1.5", 2: "3.0", 3: "6.0"};
  function driveInfoRows(d) {
    const i = d.identity, n = d.info || {}, rows = [], sw = swappedName(i);
    const feat = (n.features || []).map(f => f.name + (f.enabled === null ? "" : f.enabled ? " (on)" : " (off)")).join(", ");
    if (sw) rows.push(["Reported as", `${sw.raw}: the dock hands over each pair of bytes swapped, so the name above is that, turned back`]);
    rows.push(["Serial", i.serial ? pv(i.serial) : "none the drive reported"], ["Firmware", n.firmware || "not reported"],
              ["Size", `${exact(i.bytes)} (${(n.sectors || 0).toLocaleString("en-US")} × 512)`],
              ["Sector size", `${i.logical} logical, ${n.physical ? n.physical + " physical" : "physical not reported"}`],
              ["Spin", n.rpm > 0 ? `${n.rpm.toLocaleString("en-US")} rpm` : n.rpm === 0 ? "not a spinning disk"
                       : n.rotational ? "spins (the kernel's word)" : "doesn't spin (the kernel's word)"]);
    if (n.identify) {
      rows.push(["SATA", n.sata_gen ? `signalling up to ${SATA_GBPS[n.sata_gen]} Gb/s` : "not reported"],
                ["Write cache", n.write_cache === true ? "on" : n.write_cache === false ? "off" : "not reported"],
                ["Feature sets", feat || "none reported"]);
    }
    rows.push(["Behind", i.bridge ? `${i.bridge} · USB ${i.usb}${i.driver ? " · " + i.driver : ""}` : `USB ${i.usb}${i.driver ? " · " + i.driver : ""}`]);
    return rows;
  }
  function driveInfoBlock(st) {
    const ds = (st.disks || []).filter(d => d.role !== "empty"), wrap = el("div", "dk-infobox");
    if (!ds.length) return wrap;
    const b = el("button", null, K.info ? "HIDE DRIVE INFO" : "DRIVE INFO");
    b.addEventListener("click", () => { K.info = !K.info; renderDisk(); });
    wrap.appendChild(b);
    if (!K.info) return wrap;
    for (const d of ds) {
      const c = el("div", "dk-infocard"), list = el("dl", "dk-info"), role = DISK_ROLE[d.role];
      add(c, el("b", null, `${d.name} · ${driveName(d.identity)}`), role ? el("span", "badge " + role[1], role[0]) : null);
      for (const [k, v] of driveInfoRows(d)) add(list, el("dt", null, k), v instanceof Node ? add(el("dd"), v) : el("dd", null, v));
      c.appendChild(list);
      c.appendChild(el("div", "dk-note", (d.info || {}).identify
        ? "From the drive's own IDENTIFY, which udev read when it was plugged in."
        : "This one passed no IDENTIFY through the bridge, so this is only what the kernel knows."));
      if (((d.info || {}).features || []).some(f => f.name === "Host Protected Area"))
        c.appendChild(el("div", "dk-note", "Host Protected Area: the drive has the feature set. Whether any area is hidden can't be read through this dock."));
      wrap.appendChild(c);
    }
    wrap.appendChild(el("div", "dk-note", "Nothing is sent to a drive from here. SMART health and the native size aren't read: this dock hangs on those commands and has to be reset."));
    return wrap;
  }

  // --- the CF adapter's power (bench procedure §2) ------------------------------------------------------------------
  function cfWarning(maybe) {
    const c = el("div", "dk-cf");
    add(c, el("h3", null, maybe ? "A CF card in a CF-to-IDE adapter? +5 V ONLY" : "CF ADAPTER: +5 V ONLY"),
        el("div", null, "The adapter's 4-pin header takes +5 V only: red is +5 V, black is ground. The yellow +12 V wire must never reach the card. "
                        + "Molex and floppy plugs run in opposite order, so wire by colour. Meter the plug before the card goes in: about 5.0 V. "
                        + "These adapters don't take a card hot, so the dock is off while it goes in. "
                        + "Power it from the dock's own Molex (live with the barrel plug in) and nothing else: "
                        + "with a separate +5 V feed beside the dock's power, 5 of 6 power-ups went wrong."));
    return c;
  }

  // --- the swap, step by step (bench procedure A7 and B5, ground rule 7) ---------------------------------------------------
  // The steps tick themselves from the live drive list: the original leaving it is "dock off", a drive showing up is "new one
  // seated". Nothing here touches a drive. K.swap lives in this page only (no storage), so a reload starts it over.
  function swapSteps(sw, ds, img) {
    const seen = ds.filter(d => d.identity.bytes > 0 && (d.role === "ok" || d.role === "mounted"));
    if (!ds.some(d => d.identity.bytes > 0 && sameDrive(d.identity, sw.orig))) sw.gone = true;
    const fresh = seen.find(d => !(sw.before || []).some(b => sameDrive(b, d.identity)));      // not on the list when the swap began
    const now = sw.gone ? fresh || seen.find(d => sameDrive(d.identity, sw.orig)) || null : null;
    const same = !!now && sameDrive(now.identity, sw.orig), mounted = !!now && now.role === "mounted";
    const fits = !!now && !same && !mounted && (!img || now.identity.bytes >= img.bytes) && now.identity.logical === 512;
    return {now, same, steps: [
      {text: "Power the dock off: USB and its PSU. IDE is not hot-swap.", state: sw.gone ? "done" : "now",
       detail: sw.gone ? "the original left the list" : "waiting for the original to leave the list"},
      {text: "Pull the original. Label it ORIGINAL, DO NOT WRITE, and set it aside.", tick: "pulled",
       state: sw.pulled ? "done" : sw.gone ? "now" : "todo", detail: sw.pulled ? "" : "tap when it's done"},
      {text: "Seat the new one, switch the dock's PSU on, plug the USB in. Wait about 10 s.",
       state: now ? "done" : sw.gone ? "now" : "todo",
       detail: now ? `${now.name} · ${driveName(now.identity)}` : sw.gone ? "waiting for a drive to appear" : ""},
      {text: "It is not the original.", state: !now ? "todo" : same && sw.orig.serial ? "bad" : same ? "warn" : "done",
       detail: !now ? "" : same && sw.orig.serial ? "Same model and serial: the swap didn't take. Dock off, reseat, dock on."
             : same ? "Same make and size and no serial to tell them apart: TARGET CHECK compares the first 64 MiB as well."
             : `${driveName(now.identity)} is a different drive`},
      {text: "Big enough, 512-byte sectors, nothing mounted.",
       state: !now ? "todo" : mounted || (img && now.identity.bytes < img.bytes) || now.identity.logical !== 512 ? "bad" : "done",
       detail: !now ? "" : mounted ? "Something on it is mounted: eject it first."
             : now.identity.logical !== 512 ? `${now.identity.logical}-byte sectors: the procedure wants 512.`
             : img && now.identity.bytes < img.bytes ? `${exact(now.identity.bytes)}: smaller than the image (${exact(img.bytes)}).`
             : `${exact(now.identity.bytes)}, 512-byte sectors${img ? ", fits the image" : ". Pick an image on WRITE to check it fits."}`},
      {text: "Prove the swap: TARGET CHECK.", state: fits ? "now" : "todo", check: true,
       detail: fits ? "Compares the first 64 MiB with the original's." : "after the new drive checks out"}]};
  }
  const STEP_WORD = {done: ["DONE", "ok"], now: ["NOW", "cy"], bad: ["STOP", "bad"], warn: ["CHECK", "warn"], todo: ["LATER", "mut"]};
  function swapCard(st) {
    const c = el("div", "card"), ds = st.disks || [], sw = K.swap;
    c.appendChild(el("h2", null, "Swap a drive or card"));
    c.appendChild(powerNote());
    c.appendChild(el("div", "warn dk-over", "IDE is not hot-swap. Power the dock off, USB and PSU, for every change, then wait for the new drive to appear."));
    if (!sw) {
      add(c, el("h3", null, "Which drive is being replaced?"),
          driveTiles(st, d => {
            // `before`: every drive on the list now, so a drive that was already there (another slot, a reader) is never taken for the new one
            K.swap = {orig: d.identity, name: d.name, flash: !d.rotational, gone: false, pulled: false,
                      before: (st.disks || []).filter(x => x.identity.bytes > 0).map(x => x.identity)};
            renderDisk();
          }, null, 0));
      c.appendChild(el("div", "mut", "Pick it now, while it's still on the dock: the steps below watch for it to leave and for the new one to arrive."));
      return c;
    }
    const seg = el("div", "seg");
    for (const [k, t] of DISK_MEDIA) {
      const b = el("button", K.media === k ? "on" : null, t);
      b.addEventListener("click", () => { K.media = k; renderDisk(); });
      seg.appendChild(b);
    }
    add(c, el("h3", null, `Replacing ${sw.name} · ${driveName(sw.orig)}`), el("div", "mut", "What it is, so the right warnings show:"), seg);
    if (K.media === "cf" || (!K.media && sw.flash)) c.appendChild(cfWarning(!K.media));
    const r = swapSteps(sw, ds, K.image);
    r.steps.forEach((s, n) => {
      const word = STEP_WORD[s.state], row = el(s.tick || s.check ? "button" : "div", "dk-step " + s.state);
      add(row, el("span", "dk-box", s.state === "done" ? "✓" : s.state === "bad" ? "✕" : String(n + 1)),
          add(el("span", "dk-t"), el("span", null, s.text), s.detail ? el("div", "mut", s.detail) : null),
          el("span", "badge " + word[1], word[0]));
      if (s.tick) row.addEventListener("click", () => { sw.pulled = !sw.pulled; renderDisk(); });
      if (s.check) {
        row.disabled = !r.now || s.state === "todo";
        row.addEventListener("click", () => {
          K.target = {name: r.now.name, identity: r.now.identity}; K.mode = "write";
          renderDisk();
          if (!K.image) toast("Pick the image to write, then TARGET CHECK", "warn", 6000);
        });
      }
      c.appendChild(row);
    });
    const again = el("button", null, "START OVER");
    again.addEventListener("click", () => { K.swap = null; renderDisk(); });
    c.appendChild(add(el("div", "btnrow"), again));
    return c;
  }

  // --- RECORDS and WRITES (docs/plans/2026-12-08-write-log-and-records.md) ------------------------------------------------
  // A record is sections of rows from what the deck wrote down. A row it doesn't know is blank: write it in (printed as a line).
  // DISK's job record, SESSIONS, DUMP and WRITES all draw one here. On a phone, PRINT saves it as a PDF; the 7" has no printer,
  // so it has no button.
  function recordInto(c, rec, title) {
    c.classList.add("dk-rec");
    c.appendChild(el("h2", null, title));
    for (const sec of rec.sections) {
      c.appendChild(el("h3", null, sec.title));
      const t = el("table", "dk-rt");
      for (const r of sec.rows) {
        const v = el("td", r.ok === false ? "bad" : r.ok === true ? "ok" : null);
        if (r.value == null) v.appendChild(el("span", "dk-blank", "not recorded"));
        else v.appendChild(r.label === "Tech" ? pv(r.value) : txt(r.value));
        if (r.at) v.appendChild(el("div", "mut", stamp(r.at)));
        add(t, add(el("tr"), el("th", null, r.label), v));
      }
      c.appendChild(t);
    }
    return c;
  }
  // CLS marks the body while the browser prints: dk-printing prints DISK's card in its tab, rec-printing the card in a sheet.
  function printButton(cls) {
    const pr = el("button", null, "PRINT OR SAVE AS PDF");
    pr.addEventListener("click", () => {
      document.body.classList.add(cls);
      window.addEventListener("afterprint", () => document.body.classList.remove(cls), {once: true});
      window.print();
    });
    return pr;
  }
  // One record in a sheet. KIND and ID as /api/record takes them, or kind "image" for a stored image's own job record
  // (/api/disk/record). BACK, when given, goes back to the list the record was opened from.
  function openRecord(kind, id, back) {
    sheet("RECORD", pane => {
      const body = add(el("div", "rec-scroll"), el("div", "mut", "Reading the record…"));
      pane.appendChild(body);
      const url = kind === "image" ? "/api/disk/record?image=" + encodeURIComponent(id)
        : `/api/record?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`;
      api("GET", url).then(rec => {
        const c = recordInto(el("div", "card rec-card"), rec, rec.title || `JOB RECORD · ${rec.label || base(rec.image)}`);
        const row = el("div", "btnrow dk-noprint");
        if (back) { const b = el("button", null, "BACK"); b.addEventListener("click", back); row.appendChild(b); }
        if (rec.image && kind !== "image") {           // a WRITE or RESTORE: the record of the image it put on the drive
          const b = el("button", null, "THE IMAGE'S RECORD");
          b.addEventListener("click", () => openRecord("image", rec.image, () => openRecord(kind, id, back)));
          row.appendChild(b);
        }
        if (!S.local) row.appendChild(printButton("rec-printing"));
        if (row.childNodes.length) c.appendChild(row);
        add(clear(body), c);
      }).catch(e => add(clear(body), el("div", "bad", String(e.message || e))));
    });
  }
  // A RECORD button for a list row: full size on the 7", the row's small size on a phone.
  function recordButton(kind, id) {
    const b = el("button", BOX ? null : "mini", "RECORD");
    b.addEventListener("click", () => openRecord(kind, id));
    return b;
  }
  // WRITES: every hardware write the deck logged, newest first (gatbox-dump's burns; gatbox-disk's writes, restores, formats
  // and HOLES passes, on the image store). Each row opens its record. Read-only, on the 7" and a phone alike.
  const WR_KINDS = [["", "ALL"], ["burn", "BURN"], ["write", "WRITE"], ["restore", "RESTORE"], ["format", "FORMAT"], ["holes", "HOLES"]];
  function openWrites(kind) {
    kind = kind || "";
    sheet("WRITES", pane => {
      const bar = el("div", "seg wr-kinds");
      for (const [k, t] of WR_KINDS) {
        const b = el("button", k === kind ? "on" : null, t);
        b.setAttribute("aria-pressed", String(k === kind));
        b.addEventListener("click", () => openWrites(k));
        bar.appendChild(b);
      }
      const list = add(el("div", "rec-scroll"), el("div", "mut", "Reading the logs…"));
      add(pane, bar, list);
      api("GET", "/api/writes?limit=200" + (kind ? "&kind=" + kind : "")).then(r => {
        clear(list);
        if (!r.store) list.appendChild(el("div", "warn", "The image store isn't plugged in. Its disk writes, restores, formats and HOLES "
                                                         + "passes are logged on it, so only the burns are listed."));
        if (r.total > r.writes.length) list.appendChild(el("div", "mut", `The newest ${r.writes.length} of ${r.total}.`));
        if (!r.writes.length) {
          list.appendChild(el("div", "mut", kind ? `No ${kind.toUpperCase()} logged yet.` : "Nothing logged yet: a burn or a disk write adds a line here."));
          return;
        }
        for (const w of r.writes) {
          const row = el("button", "row wr-row");
          add(row, add(el("div", "wr-top"), el("span", "tag cy", w.kind.toUpperCase()),
                       el("span", "tag " + (w.ok ? "ok" : "bad"), w.ok ? (w.kind === "holes" ? "DONE" : "VERIFIED") : "STOPPED"),
                       el("b", null, w.what)),
              el("div", "mut", [stamp(w.epoch), w.machine, w.armed].filter(Boolean).join(" · ")),
              w.ok ? null : el("div", "bad", w.result));
          Object.assign(row.dataset, {kind: w.kind, id: w.id});
          row.addEventListener("click", () => openRecord(w.kind, w.id, () => openWrites(kind)));
          list.appendChild(row);
        }
      }).catch(e => add(clear(list), el("div", "bad", String(e.message || e))));
    });
  }

  // --- the job record (the bench procedure's Appendix B) ---------------------------------------------------------------
  // One image's record, filled in from what the deck wrote down, drawn by recordInto() above.
  function loadRecord(rel) {
    api("GET", "/api/disk/record?image=" + encodeURIComponent(rel)).then(r => { K.rec = r; renderDisk(); }).catch(fail);
  }
  function recordCard() {
    const c = el("div", "card"), imgs = K.images, rec = K.rec;
    if (rec) {
      recordInto(c, rec, `JOB RECORD · ${rec.label || base(rec.image)}`);
      const row = el("div", "btnrow dk-noprint"), back = el("button", null, "ALL RECORDS");
      back.addEventListener("click", () => { K.rec = null; renderDisk(); });
      row.appendChild(back);
      if (!S.local) row.appendChild(printButton("dk-printing"));
      c.appendChild(row);
      return c;
    }
    c.appendChild(el("h2", null, "Job records"));
    if (!K.st || !K.st.store.mounted) { c.appendChild(el("div", "mut", "The records are kept with the images: plug in the image store.")); return c; }
    if (!imgs) { c.appendChild(el("div", "mut", "Reading the store's list…")); return c; }
    if (!imgs.length) { c.appendChild(el("div", "mut", "None yet: READ a drive and its record starts.")); return c; }
    c.appendChild(el("div", "mut", "One page per image: what was read, what was written to it, and the cab checks. Tap one."));
    for (const x of imgs.slice(0, 30)) {
      const row = el("button", "row dk-recrow");
      add(row, el("b", null, x.label || base(x.image)),
          el("div", "mut", `${machineWord(x.machine)} · ${GB(x.bytes)} · ${stamp(x.started)}${x.source ? " · from " + x.source : ""}`));
      row.addEventListener("click", () => loadRecord(x.image));
      c.appendChild(row);
    }
    return c;
  }

  // --- FILES: look inside a stored image (docs/plans/2026-11-15-drive-browser.md) --------------------------------------------
  // Read-only, and for this screen only: gatbox-web refuses it to a phone. gatbox-browse reads the image with sleuthkit; nothing
  // is mounted. A folder is named by its inode and every row carries its own, so this walks down by inode and never builds a path.
  // What comes out of an image is slow (a spinning drive): every step says what it is waiting for, and BACK always works.
  const FB = K.fb;
  // A thumbnail's <img> outlives a redraw of the tab. renderDisk() clears the body, and a fresh <img> is blank for a frame (a lazy one,
  // until the browser chooses to fetch it), so a grid redrawn by a poll, the copy strip or a count showed its pictures for a frame and
  // then empty boxes (the owner's card, 2026-11-16). The same element is moved into the new grid instead, still loaded. One that failed
  // (a photo that cannot be drawn, or a disk job) is left out, so its cell is just the name.
  const FB_THUMBS = new Map();
  // A thumbnail that is refused (gatbox-browse makes none while a disk job runs: imaging has priority) or cannot be drawn leaves a
  // placeholder of the same size, and says so, instead of vanishing: a picture box that appeared and then collapsed read as a flash (the
  // owner, 2026-11-16, with a READ running). `note` is the grid's line about the disk job; it is shown only when a refusal happens
  // while one is running.
  function fbThumb(url, note) {
    let img = FB_THUMBS.get(url);
    if (img && img.dataset.failed) { FB_THUMBS.delete(url); img = null; }              // the failure may have been a disk job: ask again on the next draw
    if (!img) {
      img = el("img");
      img.loading = "lazy";
      img.alt = "";
      img.addEventListener("error", () => {
        img.dataset.failed = "1";
        const busy = !!(K.st && K.st.busy);
        img.replaceWith(el("div", "dk-ph", busy ? "DISK JOB RUNNING" : "NO PICTURE"));
        if (busy && img._note) img._note.classList.remove("hide");
      });
      img.src = url;
      FB_THUMBS.set(url, img);
      if (FB_THUMBS.size > 400) FB_THUMBS.delete(FB_THUMBS.keys().next().value);       // the oldest go: a 4 TB drive has more photos than that
    }
    img._note = note;
    return img;
  }
  const fbQ = o => Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== "")
                         .map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  const fbDir = () => FB.path.length ? FB.path[FB.path.length - 1].inode : null;
  const FB_TAG = {folder: ["FOLDER", "cy"], photo: ["PHOTO", "ok"], document: ["DOCUMENT", "warn"], link: ["LINK", "mut"]};
  // A deleted entry is read from space the drive has marked free: its name may be all that is true. Said wherever one is shown.
  const FB_GONE = "DELETED. Read from space the drive has marked free: it may be incomplete, damaged, or another file's data.";
  const FB_REUSED = "Deleted, and its space now holds another file: only the name is left.";
  const FB_EMPTY = "Nothing to read back: this deleted file was empty, or the drive cleared it when it was deleted.";
  const fbInGone = () => FB.path.some(p => p.deleted);
  const num = n => (n || 0).toLocaleString("en-US");
  const fbDur = s => s < 90 ? `${Math.max(1, Math.round(s))} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
  async function fbGo(promise, what) {
    FB.busy = what; FB.err = null; renderDisk();
    try { return await promise; }
    catch (e) { FB.err = String(e.message || e); return null; }
    finally { FB.busy = null; renderDisk(); }
  }
  function fbImages() { clearTimeout(FB.poll); Object.assign(FB, {view: "images", err: null, from: null, hit: null, ask: null}); fbIndexLoad(); fbExpLoad(); renderDisk(); }
  async function fbOpenImage(x) {
    Object.assign(FB, {view: "volumes", img: x.image, label: x.label || base(x.image), vols: null, vol: null, path: [], ls: null,
                       file: null, info: null, text: null, stats: {}, from: null, hit: null});
    const r = await fbGo(api("GET", "/api/browse/volumes?" + fbQ({image: x.image})), "reading the partitions…");
    if (r) FB.vols = r;
    renderDisk();
  }
  async function fbOpenVolume(v) {
    clearTimeout(FB.poll);
    Object.assign(FB, {view: "folder", vol: v.start, path: [], sort: "name", order: "asc", kind: "all", deleted: false, page: 0, ls: null, file: null,
                       from: null, hit: null, volName: v.fs ? v.fs.type + (v.fs.label ? ` '${v.fs.label}'` : "") : v.desc});
    await fbLoad();
  }
  async function fbLoad() {
    const at = FB.at;                                                // SHOW IN FOLDER: the page that holds this entry
    FB.at = null;
    const seq = FB.lseq = (FB.lseq || 0) + 1;
    const r = await fbGo(api("GET", "/api/browse/ls?" + fbQ({image: FB.img, vol: FB.vol, dir: fbDir(), sort: FB.sort, order: FB.order,
                                                            kind: FB.kind, page: FB.page, at, deleted: FB.deleted ? 1 : ""})), "reading the folder…");
    if (seq !== FB.lseq) return;                                     // a newer look at a folder was asked for while this one was away
    if (r) { FB.ls = r; FB.page = r.page; }
    FB.hit = at && r && r.at ? r.at : null;
    renderDisk();
  }
  // --- the name index and search (F2) ---------------------------------------------------------------------------------------
  async function fbIndexLoad() {
    clearTimeout(FB.ixPoll);
    try { FB.index = await api("GET", "/api/browse/index"); } catch (e) { FB.index = {images: {}, error: String(e.message || e)}; }
    renderDisk();
    const busy = Object.values(FB.index.images || {}).some(i => ["queued", "indexing", "waiting"].includes(i.state)
                                                                  || (i.text && ["queued", "reading", "waiting"].includes(i.text.state)));
    if (busy && S.view === "disk" && K.mode === "files" && (FB.view === "images" || FB.view === "search")) FB.ixPoll = setTimeout(fbIndexLoad, 3000);
  }
  async function fbIndexDo(action, image) {
    try { FB.index = await api("POST", "/api/browse/index", {action, image}); } catch (e) { return fail(e); }
    fbIndexLoad();
  }
  // --- COPY TO THE STORE (F4d): a file or a folder out of an image into the store's _exports folder -----------------------------
  // The one thing in FILES that writes, and only there. gatbox-browse does it (a new folder per copy, every file read back and its SHA-1
  // written down); the screen asks first, shows how far it is, and says where it ended up.
  const FB_LIVE = ["queued", "planning", "copying", "waiting"];
  async function fbExpLoad() {
    clearTimeout(FB.expPoll);
    try { FB.exp = await api("GET", "/api/browse/export"); } catch (e) { FB.exp = {state: "idle"}; }
    renderDisk();
    if (FB_LIVE.includes(FB.exp.state) && S.view === "disk" && K.mode === "files") FB.expPoll = setTimeout(fbExpLoad, 1500);
  }
  async function fbExpDo(action) {
    try { FB.exp = await api("POST", "/api/browse/export", {action}); } catch (e) { return fail(e); }
    fbExpLoad();
  }
  // the thing to copy: a list entry (a file), or the folder being looked at
  const fbCopyFile = e => ({kind: "file", name: e.name, inode: e.inode, size: e.size, deleted: !!e.deleted});
  function fbCopyFolder() {
    const last = FB.path[FB.path.length - 1];
    return {kind: "folder", name: last ? last.name : FB.volName, inode: fbDir(), size: 0, deleted: !!(last && last.deleted)};
  }
  function fbCopyAsk(item) {
    FB.ask = {item, image: FB.img, vol: FB.vol, label: FB.label};
    renderDisk();
  }
  async function fbCopyGo() {
    const a = FB.ask;
    FB.ask = null;
    try { FB.exp = await api("POST", "/api/browse/export", {action: "start", image: a.image, vol: a.vol, kind: a.item.kind, inode: a.item.inode,
                                                              name: a.item.name, size: a.item.size, deleted: a.item.deleted}); }
    catch (e) { renderDisk(); return fail(e); }
    fbExpLoad();
  }
  function fbAskCard(c) {
    const a = FB.ask;
    if (!a) return;
    const it = a.item, card = el("div", "dk-ask"), row = el("div", "btnrow"), go = el("button", "primary", "COPY"), no = el("button", null, "CANCEL");
    go.addEventListener("click", fbCopyGo);
    no.addEventListener("click", () => { FB.ask = null; renderDisk(); });
    add(row, go, no);
    add(card, add(el("b"), txt(it.kind === "folder" ? "Copy the folder \"" : "Copy \""), pv(it.name), txt("\" to the store?")),
        el("div", "mut", `From ${a.label}, into the store's _exports folder, as a new folder: nothing already there is overwritten. `
                         + (it.kind === "folder" ? "Every live file in it is copied, with its sub-folders. " : "")
                         + "Each file is read back from the store and its SHA-1 is written down beside it."));
    if (it.deleted) card.appendChild(el("div", "warn", FB_GONE + " The copy is marked as a recovery."));
    card.appendChild(row);
    c.appendChild(card);
  }
  function fbExpStrip(c) {
    const x = FB.exp;
    if (!x || x.state === "idle") return;
    const live = FB_LIVE.includes(x.state), box = el("div", "dk-exp");
    if (x.state === "queued" || x.state === "planning") box.appendChild(add(el("div", "cy"), txt("Getting ready to copy \""), pv(x.name), txt("\"…")));
    else if (live) {
      box.appendChild(x.state === "waiting"
        ? add(el("div", "warn"), txt("The copy of \""), pv(x.name), txt("\" is standing still: a disk job is running. It carries on when that is over."))
        : add(el("div", "cy"), txt("COPYING \""), pv(x.name),
              txt(`": ${num(x.files_done)} of ${num(x.files_total)} file${x.files_total === 1 ? "" : "s"} · ${GB(x.bytes_done)} of ${GB(x.bytes_total)}`)));
      const bar = el("div", "dk-bar"), fill = el("div");
      fill.style.width = (x.bytes_total ? Math.min(100, 100 * x.bytes_done / x.bytes_total) : 0) + "%";
      add(bar, fill);
      add(box, bar, x.current ? el("div", "mut dk-path", x.current) : null);
    } else if (x.state === "done") {
      add(box, add(el("div", "ok"), txt("COPIED \""), pv(x.name), txt(`": ${num(x.files_done)} file${x.files_done === 1 ? "" : "s"}, ${GB(x.bytes_done)}, each read back from the store and checked.`)),
          el("div", "mut dk-path", `In the store's _exports folder, as ${x.dest}. The SHA-1 of every file is in its _export.json.`),
          x.failed ? el("div", "warn", `${num(x.failed)} file${x.failed === 1 ? "" : "s"} could not be read out of the image and ${x.failed === 1 ? "is" : "are"} listed as failed.`) : null,
          x.deleted ? el("div", "warn", "A copy of a deleted file: marked as a recovery. It may be incomplete, damaged or another file's data.") : null);
    } else box.appendChild(el("div", "bad", x.error || "The copy did not finish."));
    const row = el("div", "btnrow"), b = el("button", null, live ? "STOP" : "OK");
    b.addEventListener("click", () => fbExpDo(live ? "stop" : "dismiss"));
    c.appendChild(add(box, add(row, b)));
  }
  // EARLIER COPIES: what is already in the store's _exports folder, newest first (the `recent` the copy's status carries: the latest eight).
  // Read only: nothing here deletes a copy or opens one. A ".partial" folder is a copy that was stopped or cut off.
  // FB.earlier (the list is open) is not in FB's literal on purpose: it starts undefined, which reads as closed.
  function fbEarlier(c) {
    const r = (FB.exp || {}).recent || [];
    if (!r.length) return;
    const box = el("div", "dk-earlier"), row = el("div", "btnrow");
    const b = el("button", null, FB.earlier ? "HIDE EARLIER COPIES" : `EARLIER COPIES (${r.length})`);
    b.addEventListener("click", () => { FB.earlier = !FB.earlier; renderDisk(); });
    add(box, add(row, b));
    if (FB.earlier) {
      const list = el("div", "dk-eplist");
      for (const e of r) {
        const when = e.finished ? stamp(e.finished) : "";
        const line = el("div", "dk-ep" + (e.incomplete ? " part" : ""));
        if (e.incomplete) {
          add(line, el("b", null, "UNFINISHED COPY"), el("div", "mut dk-path", `${e.dir}${when ? " · last written " + when : ""}`),
              el("div", "warn", "A copy that was stopped or cut off. What is in it is partial."));
        } else {
          add(line, add(el("b"), pv(e.name || e.dir)), el("div", "mut", `${when ? when + " · " : ""}${num(e.files)} file${e.files === 1 ? "" : "s"} · ${GB(e.bytes)}`),
              el("div", "mut dk-path", `_exports/${e.dir}`),
              e.failed ? el("div", "warn", `${num(e.failed)} file${e.failed === 1 ? "" : "s"} could not be read out of the image.`) : null);
        }
        list.appendChild(line);
      }
      add(box, list, el("div", "mut", "The latest eight. They are on the store: take the drive to another computer to use them. Each folder's _export.json has every file's SHA-1."));
    }
    c.appendChild(box);
  }
  function fbSearchOpen() {
    Object.assign(FB, {view: "search", err: null, from: null});
    fbIndexLoad();
    if (!FB.q) fbSearchType(); else fbSearch();                       // the index may have changed since the last look: ask again
  }
  async function fbSearchType() {
    renderDisk();
    const v = await keypad({title: "Words from the file's path (e.g. beach 2019, manual pdf)", max: 80, value: FB.q});
    if (v == null) return;
    Object.assign(FB, {q: v.trim(), spage: 0, syear: null});
    fbSearch();
  }
  async function fbSearch() {
    if (!FB.q) { FB.sres = null; renderDisk(); return; }
    const seq = FB.sseq = (FB.sseq || 0) + 1;
    const r = await fbGo(api("GET", "/api/browse/search?" + fbQ({q: FB.q, kind: FB.scope === "text" ? "all" : FB.skind, year: FB.syear, page: FB.spage,
                                                                 in: FB.scope === "text" ? "text" : ""})), "searching…");
    if (seq !== FB.sseq) return;                                       // a newer search was asked for while this one was away: that one answers
    if (r) { FB.sres = r; FB.spage = r.page; }
    renderDisk();
  }
  // COMPARE (a follow-up to possible duplicates): one group's files are read out of their images, in full, and hashed, so the screen can say
  // which really are the same file. gatbox-browse does the reading (browsehash.py) and writes nothing; this only asks and shows. One at a time.
  const HASH_CAP = 2048 * 1048576;                                     // what the service reads for one tap (browsehash.HASH_CAP)
  const HASH_LIVE = ["queued", "hashing", "waiting"];
  const hashKey = g => `${g.name}|${g.size}`;
  async function fbHashLoad() {
    clearTimeout(FB.hPoll);
    let st;
    try { st = await api("GET", "/api/browse/hash"); } catch (e) { st = {state: "error", error: String(e.message || e)}; }
    // this is only asked while a comparison is running, so "idle" means the service restarted and lost it
    if (st.state === "idle") st = {state: "error", error: "The comparison was lost: the drive browser restarted. Tap COMPARE to start it again.", files: []};
    FB.hres = st;
    renderDisk();
    if (HASH_LIVE.includes(st.state) && S.view === "disk" && K.mode === "files" && FB.view === "dups") FB.hPoll = setTimeout(fbHashLoad, 1500);
  }
  async function fbHashStart(g) {
    const members = g.members.map(m => ({id: m.id, image: m.image, vol: m.vol, inode: m.inode, size: m.size}));
    try { FB.hres = await api("POST", "/api/browse/hash", {action: "start", name: g.name, members}); } catch (e) { return fail(e); }
    FB.hgroup = hashKey(g);
    fbHashLoad();
  }
  async function fbHashDo(action) {
    try { await api("POST", "/api/browse/hash", {action}); } catch (e) { return fail(e); }
    if (action === "dismiss") { FB.hres = null; FB.hgroup = null; renderDisk(); } else fbHashLoad();
  }
  // the sets a finished comparison found, in the order they first appear: [[sha1, [ids]], ...]
  const hashSets = h => {
    const sets = [];
    for (const f of (h.files || [])) {
      if (!f.sha1) continue;
      const hit = sets.find(x => x[0] === f.sha1);
      if (hit) hit[1].push(f.id); else sets.push([f.sha1, [f.id]]);
    }
    return sets;
  };
  // under a group's header: the COMPARE button, or how the comparison is going, or what it found (with OK to put it away)
  function fbHashStrip(c, g, h) {
    const other = FB.hres && HASH_LIVE.includes(FB.hres.state);
    if (!h) {
      const big = g.size * g.members.length > HASH_CAP, b = el("button", "dk-cmp", "COMPARE");
      b.disabled = big || other;
      b.addEventListener("click", () => fbHashStart(g));
      c.appendChild(add(el("div", "btnrow dk-cmprow"), b,
        el("span", "mut", big ? "Too big to compare here (over 2 GB in all)." : other ? "One comparison at a time." : "Reads every copy in full and checks its SHA-1.")));
      return;
    }
    const live = HASH_LIVE.includes(h.state), box = el("div", "dk-cmpbox"), sets = hashSets(h), n = (h.files || []).length;
    const unread = (h.files || []).filter(f => !f.sha1).length, partial = g.more ? ` (the ${n} listed of ${num(g.count)})` : "";
    if (live) {
      add(box, el("div", h.state === "waiting" ? "warn" : "cy", h.state === "waiting"
        ? "The comparison is standing still: a disk job is running. It carries on when that is over."
        : `COMPARING: copy ${num((h.current || 0) + 1)} of ${n} · ${GB(h.bytes_done)} of ${GB(h.bytes_total)}`));
      const bar = el("div", "dk-bar"), fill = el("div");
      fill.style.width = (h.bytes_total ? Math.min(100, 100 * h.bytes_done / h.bytes_total) : 0) + "%";
      add(bar, fill);
      box.appendChild(bar);
    } else if (h.state === "done" && h.verdict === "same") {
      box.appendChild(el("div", "ok", `THE SAME FILE: all ${n} copies${partial} have the same SHA-1, ${sets[0][0].slice(0, 8)}… Only the places differ.`));
    } else if (h.state === "done" && h.verdict === "different") {
      box.appendChild(el("div", "warn", `NOT THE SAME: ${sets.length} different files share this name and size${partial}. Each row says which set it belongs to.`));
    } else if (h.state === "done" && h.verdict === "partly") {
      box.appendChild(el("div", "warn", `The ${n - unread} cop${n - unread === 1 ? "y" : "ies"} that could be read ${n - unread === 1 ? "has" : "have"} one SHA-1, but ${unread} could not be read, so nothing is proven for ${unread === 1 ? "it" : "them"}.`));
    } else if (h.state === "done") {
      box.appendChild(el("div", "bad", "Nothing could be read out of the images."));
    } else if (h.state === "stopped") {
      box.appendChild(el("div", "warn", "Stopped before every copy was read: that is not an answer."));
    } else box.appendChild(el("div", "bad", h.error || "The comparison did not finish."));
    const row = el("div", "btnrow"), b = el("button", null, live ? "STOP" : "OK");
    b.addEventListener("click", () => fbHashDo(live ? "stop" : "dismiss"));
    c.appendChild(add(box, add(row, b)));
  }
  // one member's line under its path: what the comparison found for it
  function fbHashMember(h, m) {
    const f = (h.files || []).find(x => x.id === m.id);
    if (!f || f.state === "pending") return null;
    if (f.state === "hashing") return el("div", "cy", "reading…");
    if (f.state === "failed") return el("div", "warn", f.note || "could not be read out of the image");
    const sets = hashSets(h), at = sets.findIndex(x => x[0] === f.sha1);
    return el("div", h.verdict === "different" ? "warn" : "mut", `SHA-1 ${f.sha1.slice(0, 8)}…${h.verdict === "different" ? " · SET " + String.fromCharCode(65 + at) : ""}${f.note ? " · " + f.note : ""}`);
  }
  // POSSIBLE DUPLICATES (F4c): the same name and exactly the same size, from the name index alone. Nothing is read from an image.
  async function fbDups() {
    Object.assign(FB, {view: "dups", err: null, from: null});
    const seq = FB.dseq = (FB.dseq || 0) + 1;
    const r = await fbGo(api("GET", "/api/browse/duplicates?" + fbQ({min: FB.dmin, kind: FB.dkind, page: FB.dpage})), "comparing the names and sizes…");
    if (seq !== FB.dseq) return;                                       // a newer look was asked for while this one was away: that one answers
    if (r) { FB.dres = r; FB.dpage = r.page; }
    renderDisk();
    if (FB.hres && HASH_LIVE.includes(FB.hres.state)) fbHashLoad();       // a comparison started before this look is still going
  }
  // a result: its file opens as it does from a folder; a folder result opens that folder
  function fbOpenHit(h) {
    if (h.kind === "folder") return fbShow(h, true);
    Object.assign(FB, {img: h.image, vol: h.vol, label: h.label, volName: h.volume, from: "search", hitRow: h});
    fbOpenFile({name: h.name, inode: h.inode, size: h.size, mtime: h.mtime});
  }
  // SHOW IN FOLDER: the folder the result is in, on the page that holds it, with the row marked (into: the folder itself)
  async function fbShow(h, into) {
    const L = await fbGo(api("GET", "/api/browse/locate?" + fbQ({id: h.id})), "finding it…");
    if (!L) return renderDisk();
    const path = L.dirs.slice();
    if (into) path.push({name: L.name, inode: L.inode});
    Object.assign(FB, {view: "folder", img: L.image, label: L.label, vol: L.vol, volName: L.volume, path, sort: "name", order: "asc",
                       kind: "all", page: 0, ls: null, file: null, from: null, at: into ? null : L.inode});
    await fbLoad();
  }
  async function fbStats(vol, begin) {
    try { FB.stats[vol] = await api("GET", "/api/browse/stats?" + fbQ({image: FB.img, vol, begin: begin ? 1 : 0})); }
    catch (e) { FB.stats[vol] = {state: "error", error: String(e.message || e)}; }
    renderDisk();
    clearTimeout(FB.poll);
    const s = FB.stats[vol];
    if (FB.view === "volumes" && S.view === "disk" && K.mode === "files" && s && (s.state === "computing" || s.state === "waiting"))
      FB.poll = setTimeout(() => fbStats(vol, false), 2000);
  }
  async function fbOpenFile(e) {
    const q = {image: FB.img, vol: FB.vol, inode: e.inode, size: e.size};
    Object.assign(FB, {view: "file", file: e, info: null, text: null, err: null});
    const back = FB.from === "search" ? "search" : "folder";
    const info = await fbGo(api("GET", "/api/browse/info?" + fbQ(q)), "reading the file out of the image…");
    if (!info) return;                                               // the error is on screen, with BACK
    FB.info = info;
    if (info.kind === "text") {
      const t = await fbGo(api("GET", "/api/browse/text?" + fbQ(q)), "reading the text…");
      if (t) FB.text = t;
    } else if (info.kind === "photo" || info.kind === "pdf") {
      FB.view = back; FB.file = null;                                // closing the viewer lands on the folder (or the results)
      // a photo in a folder: PREV and NEXT step through the folder's photos (this page of it), and the title follows
      const set = info.kind === "photo" && back === "folder" && FB.ls ? FB.ls.entries.filter(x => x.kind === "photo" && !x.reused) : [];
      const at = set.findIndex(x => x.inode === e.inode), img = FB.img, vol = FB.vol;
      if (set.length > 1 && at >= 0)
        openFileViewer(e.name, set.length, (page, w) => "/api/browse/preview?" + fbQ({image: img, vol, inode: set[page - 1].inode, size: set[page - 1].size, w}),
                       {titles: set.map(x => x.name), notes: set.map(x => x.deleted ? FB_GONE : ""), start: at + 1, copy: page => fbCopyFile(set[page - 1])});
      else openFileViewer(e.name, info.pages || 1, (page, w) => "/api/browse/preview?" + fbQ(Object.assign({page, w}, q)), {notes: [e.deleted ? FB_GONE : ""], copy: () => fbCopyFile(e)});
    }
    renderDisk();
  }
  const fbBack = (label, fn) => { const b = el("button", null, label); b.addEventListener("click", fn); return b; };
  function filesCard(st) {
    const c = el("div", "card dk-files");
    if (!st.store.mounted) {
      add(c, el("h2", null, "Inside an image"), el("div", "mut", "The images are on the image store: plug it in."));
      return c;
    }
    if (FB.busy) c.appendChild(el("div", "dk-busy cy", FB.busy));
    if (FB.exp === null) { FB.exp = {state: "idle"}; fbExpLoad(); }                // first look: what is the copy doing?
    fbExpStrip(c);
    fbEarlier(c);
    fbAskCard(c);
    if (FB.err) {
      if (FB.view === "file" && FB.file) c.appendChild(el("h2", "pv", FB.file.name));           // which file the refusal is about
      c.appendChild(el("div", "bad dk-err", FB.err));
      const row = el("div", "btnrow");
      const inFile = FB.view === "file", fromSearch = FB.from === "search";
      row.appendChild(fbBack(inFile ? (fromSearch ? "BACK TO THE RESULTS" : "BACK TO THE FOLDER") : "ALL IMAGES",
                             () => { FB.err = null; FB.view = inFile ? (fromSearch ? "search" : "folder") : "images"; renderDisk(); }));
      c.appendChild(row);
      return c;
    }
    if (FB.view === "volumes") fbVolumes(c);
    else if (FB.view === "folder") fbFolder(c);
    else if (FB.view === "file") fbFileView(c);
    else if (FB.view === "search") fbSearchView(c);
    else if (FB.view === "dups") fbDupsView(c);
    else fbImageList(c);
    return c;
  }
  // one image's index state as a button: what it is, and what a tap does
  function fbIdxCell(x) {
    const ix = FB.index && FB.index.images && FB.index.images[x.sha1], st = ix ? ix.state : "none";
    const [head, hint, act] = {none: ["NOT INDEXED", "tap to index", "start"], queued: ["QUEUED", "tap to cancel", "stop"],
      indexing: [`INDEXING ${num(ix && ix.entries)}`, "tap to stop", "stop"], waiting: ["WAITING", "for the disk job · tap to stop", "stop"],
      done: [`INDEXED ${num(ix && ix.files)} files`, "tap to remove", "remove"], error: ["NOT INDEXED", (ix && ix.error) || "failed · tap to try again", "start"],
      partial: ["PARTLY INDEXED", "a volume failed · tap to try again", "start"]}[st];
    const b = el("button", "dk-idx");
    add(b, el("b", st === "done" ? "ok" : st === "error" || st === "partial" ? "bad" : st === "none" ? null : "cy", head), el("div", "mut", hint));
    b.addEventListener("click", () => fbIndexDo(act, x.image));
    return b;
  }
  // the second half of an image's index: its documents' text. What it is, and what a tap does.
  function fbTextCell(x) {
    const ix = FB.index && FB.index.images && FB.index.images[x.sha1], t = ix && ix.text;
    const b = el("button", "dk-idx dk-txt");
    if (!ix || ix.state !== "done" || !t) { b.disabled = true; add(b, el("b", "mut", "TEXT"), el("div", "mut", "index the names first")); return b; }
    const [head, hint, act, cls] = {
      nodocs: ["NO DOCUMENTS", "nothing to read here", null, "mut"],
      none: ["TEXT NOT READ", `${num(t.eligible)} documents · ${GB(t.bytes)} · about ${fbDur(t.estimate_s)} (tap to read)`, "text", null],
      queued: ["TEXT QUEUED", "tap to cancel", "text_stop", "cy"],
      reading: [`TEXT ${num(t.read)} of ${num(t.eligible)}`, (t.seconds_left != null ? `about ${fbDur(t.seconds_left)} left · ` : "") + "tap to stop", "text_stop", "cy"],
      waiting: ["TEXT WAITING", "for the disk job · tap to stop", "text_stop", "cy"],
      partial: [`TEXT ${num(t.read)} of ${num(t.eligible)}`, "stopped · tap to go on", "text", "warn"],
      done: [`TEXT READ ${num(t.read)} of ${num(t.eligible)}`, (t.skipped ? `${num(t.skipped)} could not be read · ` : "") + "tap to remove", "text_remove", "ok"],
    }[t.state];
    add(b, el("b", cls, head), el("div", "mut", hint));
    if (act) b.addEventListener("click", () => fbIndexDo(act, x.image)); else b.disabled = true;
    return b;
  }
  function fbImageList(c) {
    const imgs = K.images;
    c.appendChild(el("h2", null, "Inside an image"));
    if (!imgs) { c.appendChild(el("div", "mut", "Reading the store's list…")); return; }
    if (!imgs.length) { c.appendChild(el("div", "mut", "No images yet: READ a drive and it appears here.")); return; }
    const ix = (FB.index && FB.index.images) || {}, states = imgs.map(x => (ix[x.sha1] || {}).state || "none");
    const bar = el("div", "btnrow"), sb = el("button", "primary", "SEARCH");
    sb.addEventListener("click", fbSearchOpen);
    bar.appendChild(sb);
    const db = el("button", null, "DUPLICATES");
    db.addEventListener("click", () => { FB.dpage = 0; fbDups(); });
    bar.appendChild(db);
    if (states.some(s => s === "none" || s === "error" || s === "partial")) {
      const b = el("button", null, "INDEX ALL");
      b.addEventListener("click", () => fbIndexDo("all"));
      bar.appendChild(b);
    }
    const reading = imgs.some(x => ["queued", "reading", "waiting"].includes(((ix[x.sha1] || {}).text || {}).state));
    if (reading || states.some(s => s === "queued" || s === "indexing" || s === "waiting")) {
      const b = el("button", null, "STOP INDEXING");
      b.addEventListener("click", async () => { await fbIndexDo("stop_all"); await fbIndexDo("text_stop_all"); });
      bar.appendChild(b);
    }
    c.appendChild(bar);
    if (FB.index && FB.index.reason) c.appendChild(el("div", "warn", `Indexing is standing still: ${FB.index.reason}.`));
    c.appendChild(el("div", "mut", "Nothing is mounted and nothing is changed. Tap an image to look inside it, or index it so SEARCH can find its files "
                                   + "(its list of files is read once). TEXT then reads what is inside its documents. Both go on in the background and wait for a disk job."));
    for (const x of imgs.slice(0, 40)) {
      const row = el("div", "dk-imgrow"), r = el("button", "row dk-recrow");
      add(r, el("b", null, x.label || base(x.image)),
          el("div", "mut", `${machineWord(x.machine)} · ${GB(x.bytes)} · ${stamp(x.started)}${x.source ? " · from " + x.source : ""}`));
      r.addEventListener("click", () => fbOpenImage(x));
      add(row, r, fbIdxCell(x), fbTextCell(x));
      c.appendChild(row);
    }
  }
  function fbDupsView(c) {
    c.appendChild(add(el("div", "btnrow"), fbBack("ALL IMAGES", fbImages)));
    c.appendChild(el("h2", null, "Possible duplicates"));
    c.appendChild(el("div", "mut", "Listed by name and exact size, in every image that has been indexed. Nothing is read to list them, so these are only "
                                   + "possible duplicates: two different files can match, and a copy under another name is not found. COMPARE reads one group's copies "
                                   + "and checks them. Nothing here can delete anything."));
    const sizes = el("div", "seg"), kinds = el("div", "seg");
    for (const [n, t] of [[4096, "4 KB UP"], [1048576, "1 MB UP"], [10485760, "10 MB UP"]]) {
      const b = el("button", FB.dmin === n ? "on" : null, t);
      b.addEventListener("click", () => { FB.dmin = n; FB.dpage = 0; fbDups(); });
      sizes.appendChild(b);
    }
    for (const [k, t] of [["all", "ALL"], ["photos", "PHOTOS"], ["documents", "DOCS"], ["other", "OTHER"]]) {
      const b = el("button", FB.dkind === k ? "on" : null, t);
      b.addEventListener("click", () => { FB.dkind = k; FB.dpage = 0; fbDups(); });
      kinds.appendChild(b);
    }
    c.appendChild(sizes);
    c.appendChild(kinds);
    const R = FB.dres;
    if (!R) return;
    const cv = R.coverage;
    c.appendChild(el("div", cv.indexed < cv.images ? "warn" : "mut",
      `${R.total ? num(R.total) + (R.capped ? "+" : "") : "No"} group${R.total === 1 ? "" : "s"}` + (R.total ? ` · about ${GB(R.waste)} in extra copies` : "")
      + (R.pages > 1 ? ` · page ${R.page + 1} of ${R.pages}` : "")
      + ` · compared ${cv.indexed} of ${cv.images} image${cv.images === 1 ? "" : "s"}`
      + (cv.indexed < cv.images ? ". One that is not indexed is not compared: INDEX it on ALL IMAGES." : ".")));
    for (const g of R.groups) {
      const tag = FB_TAG[(g.members[0] || {}).kind];
      c.appendChild(add(el("div", "dk-gh"), add(el("div", "dk-fn"), el("b", null, g.name), tag ? el("span", "tag " + tag[1], tag[0]) : null),
                        el("div", "mut", `${g.count} copies · ${GB(g.size)} each · ${GB(g.waste)} extra`)));
      const mine = FB.hgroup === hashKey(g) ? FB.hres : null;
      if (g.members.length > 1 && g.members.every(m => m.image)) fbHashStrip(c, g, mine);
      for (const m of g.members) {
        const r = el("button", "row dk-frow dk-mem");
        add(r, el("div", "dk-path", m.path), add(el("div", "mut"), txt(m.label + " · "), pv(m.volume), txt(m.mtime ? " · " + stamp(m.mtime) : "")), mine ? fbHashMember(mine, m) : null);
        if (m.image) r.addEventListener("click", () => fbShow(m));
        else { r.disabled = true; r.appendChild(el("div", "warn", "this image is not in the store any more")); }
        c.appendChild(r);
      }
      if (g.more) c.appendChild(el("div", "mut dk-mem", `and ${num(g.more)} more not listed`));
    }
    if (R.pages > 1) {
      const row = el("div", "btnrow"), prev = el("button", null, "◀ PREV"), next = el("button", null, "NEXT ▶");
      prev.disabled = R.page <= 0; next.disabled = R.page >= R.pages - 1;
      prev.addEventListener("click", () => { FB.dpage = R.page - 1; fbDups(); });
      next.addEventListener("click", () => { FB.dpage = R.page + 1; fbDups(); });
      add(row, prev, next);
      c.appendChild(row);
    }
  }
  // a snippet from the text search: the match is between \u0001 and \u0002; it is text, never markup
  function fbSnippet(t) {
    const d = el("div", "dk-snip");
    for (const part of t.split(/(\u0001[^\u0002]*\u0002)/)) {
      if (part.startsWith("\u0001")) d.appendChild(el("b", "hl", part.slice(1, -1)));
      else if (part) d.appendChild(document.createTextNode(part));
    }
    return d;
  }
  function fbSearchView(c) {
    const qb = FB.q ? add(el("button", "dk-q"), txt("FIND: "), pv(FB.q)) : el("button", "dk-q", "TYPE WHAT TO FIND");
    qb.addEventListener("click", fbSearchType);
    c.appendChild(add(el("div", "btnrow dk-find"), fbBack("ALL IMAGES", fbImages), qb));
    const scope = el("div", "seg");
    for (const [k, t] of [["names", "NAMES"], ["text", "INSIDE DOCUMENTS"]]) {
      const b = el("button", FB.scope === k ? "on" : null, t);
      b.addEventListener("click", () => { FB.scope = k; FB.spage = 0; FB.syear = null; fbSearch(); });
      scope.appendChild(b);
    }
    c.appendChild(scope);
    if (FB.scope !== "text") {
      const kinds = el("div", "seg");
      for (const [k, t] of [["all", "ALL"], ["photos", "PHOTOS"], ["documents", "DOCS"], ["other", "OTHER"]]) {
        const b = el("button", FB.skind === k ? "on" : null, t);
        b.addEventListener("click", () => { FB.skind = k; FB.spage = 0; FB.syear = null; fbSearch(); });
        kinds.appendChild(b);
      }
      c.appendChild(kinds);
    }
    const R = FB.sres;
    if (!R) {
      c.appendChild(el("div", "mut", FB.scope === "text"
        ? "INSIDE DOCUMENTS looks at the words in the text of documents that have been read (TEXT on ALL IMAGES). Each word can be the start of a word."
        : "NAMES looks at the names of the files and folders, in every image that has been indexed. Each word can be the start of a word in the path."));
      return;
    }
    if (R.years && R.years.length) {
      const yr = el("div", "btnrow dk-years");
      for (const [y, n] of R.years.slice(0, 6)) {
        const b = el("button", FB.syear === y ? "on" : null, `${y} · ${num(n)}`);
        b.addEventListener("click", () => { FB.syear = FB.syear === y ? null : y; FB.spage = 0; fbSearch(); });
        yr.appendChild(b);
      }
      c.appendChild(yr);
    }
    const cv = R.coverage, count = `${R.total ? num(R.total) + (R.capped ? "+" : "") : "No"} result${R.total === 1 ? "" : "s"}`
                                    + (R.pages > 1 ? ` · page ${R.page + 1} of ${R.pages}` : "");
    if (FB.scope === "text") {
      const tx = cv.text, left = tx.documents - tx.read - tx.skipped, why = Object.entries(tx.codes).map(([k, n]) => `${num(n)} ${k}`).join(", ");
      c.appendChild(el("div", left > 0 || tx.reading ? "warn" : "mut",
        `${count} · read ${num(tx.read)} of ${num(tx.documents)} documents in ${tx.images} image${tx.images === 1 ? "" : "s"}`
        + (tx.skipped ? `; ${num(tx.skipped)} could not be read (${why})` : "")
        + (tx.reading ? "; reading goes on" : "")
        + (left > 0 ? `. ${num(left)} are not read yet, so they are not searched: TEXT on ALL IMAGES reads them.` : ".")));
    } else {
      c.appendChild(el("div", cv.indexed < cv.images ? "warn" : "mut",
        `${count} · searched ${cv.indexed} of ${cv.images} image${cv.images === 1 ? "" : "s"}` + (cv.indexing ? `, ${cv.indexing} being indexed now` : "")
        + (cv.indexed < cv.images ? ". One that is not indexed is not searched: INDEX it on ALL IMAGES." : ".")));
    }
    for (const h of R.results) {
      const row = el("div", "dk-hit"), main = el("button", "row dk-frow"), tag = FB_TAG[h.kind];
      add(main, add(el("div", "dk-fn"), el("b", null, h.name), tag ? el("span", "tag " + tag[1], tag[0]) : null),
          h.snippet ? fbSnippet(h.snippet) : null,
          el("div", "mut dk-path", h.folder ? h.folder + "/" : "top of the volume"),
          add(el("div", "mut"), txt(`${h.kind === "folder" ? "folder" : GB(h.size)}${h.mtime ? " · " + stamp(h.mtime) : ""} · ${h.label} · `), pv(h.volume)));
      const where = el("button", "dk-where", "SHOW IN FOLDER");
      if (h.image) { main.addEventListener("click", () => fbOpenHit(h)); where.addEventListener("click", () => fbShow(h)); }
      else { main.disabled = where.disabled = true; main.appendChild(el("div", "warn", "this image is not in the store any more")); }
      add(row, main, where);
      c.appendChild(row);
    }
    if (R.pages > 1) {
      const row = el("div", "btnrow"), prev = el("button", null, "◀ PREV"), next = el("button", null, "NEXT ▶");
      prev.disabled = R.page <= 0; next.disabled = R.page >= R.pages - 1;
      prev.addEventListener("click", () => { FB.spage = R.page - 1; fbSearch(); });
      next.addEventListener("click", () => { FB.spage = R.page + 1; fbSearch(); });
      add(row, prev, next);
      c.appendChild(row);
    }
  }
  function fbVolumes(c) {
    c.appendChild(add(el("div", "btnrow"), fbBack("ALL IMAGES", fbImages)));
    c.appendChild(el("h2", null, FB.label));
    const v0 = FB.vols;
    if (!v0) return;
    c.appendChild(el("div", "mut", `${exact(v0.bytes)} · ${v0.table || "no partition table"}`));
    for (const v of v0.volumes) {
      const d = el("div", "dk-vol" + (v.fs ? "" : " dk-no")), fs = v.fs;
      add(d, el("b", null, `${v.slot} · ${v.desc}`), v.length ? el("span", "mut", ` ${GB(v.length * 512)}`) : null);
      if (fs) {
        const pct = fs.size_bytes && fs.used_bytes != null ? Math.round(100 * fs.used_bytes / fs.size_bytes) : null;
        add(d, add(el("div"), txt(fs.type + (fs.label ? " · '" : "")), fs.label ? pv(fs.label) : null,
                   txt(`${fs.label ? "'" : ""} · ${fs.size_bytes ? GB(fs.size_bytes) : "size not reported"}`
                       + (pct != null ? ` · ${GB(fs.used_bytes)} used, ${GB(fs.free_bytes)} free (${pct}%)` : ""))));
        const s = FB.stats[v.start];
        if (!s || s.state === "none") {
          const b = el("button", null, "COUNT WHAT'S ON IT");
          b.addEventListener("click", () => fbStats(v.start, true));
          d.appendChild(b);
          d.appendChild(el("div", "mut", "Reads the whole listing once, in the background. Takes a minute or more on a big drive."));
        } else if (s.state === "computing" || s.state === "waiting") {
          d.appendChild(el("div", "cy", s.state === "waiting" ? "waiting for the disk job to finish…" : `counting… ${num(s.entries)} entries so far`));
        } else if (s.state === "error") {
          d.appendChild(el("div", "bad", s.error));
          const b = el("button", null, "TRY AGAIN");
          b.addEventListener("click", () => fbStats(v.start, true));
          d.appendChild(b);
        } else {
          const kinds = [["photos", "photos"], ["documents", "documents"], ["other", "other"]];
          d.appendChild(el("div", null, `${num(s.files)} files · ${num(s.folders)} folders · ${num(s.links)} links`
                                         + (s.deleted ? ` · ${num(s.deleted)} deleted entries not counted` : "")));
          for (const [k, t] of kinds) d.appendChild(el("div", "mut", `${t}: ${num(s[k].files)} files, ${GB(s[k].bytes)}`));
          if (s.oldest) d.appendChild(el("div", "mut", `files modified ${stamp(s.oldest).slice(0, 10)} to ${stamp(s.newest).slice(0, 10)}`));
          if ((s.extensions || []).length) d.appendChild(el("div", "mut", "commonest: " + s.extensions.map(([e, n]) => `.${e} ${num(n)}`).join(", ")));
        }
        const open = el("button", "primary", "OPEN");
        open.addEventListener("click", () => fbOpenVolume(v));
        d.appendChild(open);
      } else {
        d.appendChild(el("div", v.encrypted ? "warn" : "mut", v.note || "no filesystem recognized"));
        if (v.peek) d.appendChild(el("div", "mut dk-hex", "first bytes: " + v.peek));
      }
      c.appendChild(d);
    }
  }
  function fbCrumbs() {
    const row = el("div", "btnrow dk-crumbs");
    const mk = (t, fn) => row.appendChild(fbBack(t, fn));
    mk("ALL IMAGES", fbImages);
    mk(FB.label, () => { if (FB.vols && FB.vols.image === FB.img) { FB.view = "volumes"; renderDisk(); } else fbOpenImage({image: FB.img, label: FB.label}); });
    mk(FB.volName, () => { FB.path = []; FB.page = 0; fbLoad(); });
    FB.path.forEach((p, i) => mk(p.name, () => { FB.path = FB.path.slice(0, i + 1); FB.page = 0; fbLoad(); }));
    return row;
  }
  function fbFolder(c) {
    c.appendChild(fbCrumbs());
    const s1 = el("div", "seg"), s2 = el("div", "seg");
    for (const [k, t] of [["name", "NAME"], ["date", "DATE"], ["size", "SIZE"]]) {
      const on = FB.sort === k, b = el("button", on ? "on" : null, t + (on ? (FB.order === "asc" ? " ↑" : " ↓") : ""));
      b.addEventListener("click", () => {
        if (FB.sort === k) FB.order = FB.order === "asc" ? "desc" : "asc"; else { FB.sort = k; FB.order = k === "name" ? "asc" : "desc"; }
        FB.page = 0; fbLoad();
      });
      s1.appendChild(b);
    }
    for (const [k, t] of [["all", "ALL"], ["photos", "PHOTOS"], ["documents", "DOCS"]]) {
      const b = el("button", FB.kind === k ? "on" : null, t);
      b.addEventListener("click", () => { FB.kind = k; FB.page = 0; fbLoad(); });
      s2.appendChild(b);
    }
    c.appendChild(add(el("div", "dk-sortkind"), s1, s2));                  // sort and kind side by side: a row of the 600 px is worth keeping
    const L = FB.ls;
    if (!L) return;
    // the count, and the DELETED toggle beside it
    const gb = el("button", FB.deleted ? "on" : null, "DELETED");
    gb.setAttribute("aria-pressed", FB.deleted ? "true" : "false");
    gb.addEventListener("click", () => { FB.deleted = !FB.deleted; FB.page = 0; fbLoad(); });
    const cp = el("button", null, "COPY FOLDER");                                   // this folder and its live files, to the store (asks first)
    cp.addEventListener("click", () => fbCopyAsk(fbCopyFolder()));
    c.appendChild(add(el("div", "dk-count"),
      el("span", "mut", `${num(L.total)} item${L.total === 1 ? "" : "s"}` + (L.pages > 1 ? ` · page ${L.page + 1} of ${L.pages}` : "")
                        + (L.deleted_hidden ? ` · ${num(L.deleted_hidden)} deleted not shown`
                           : FB.deleted ? (L.deleted_total ? ` · ${num(L.deleted_total)} deleted, dashed` : " · nothing deleted in this folder") : "")), gb, cp));
    if (fbInGone()) c.appendChild(el("div", "warn dk-gonenote", "This folder was deleted. " + FB_GONE.replace(/^DELETED\. /, "")));
    if (L.capped) c.appendChild(el("div", "warn", "Only the first 100,000 entries of this folder are listed."));
    if (!L.entries.length) c.appendChild(el("div", "mut dk-none", "Nothing here."));
    // with the PHOTOS filter on, the photos are a grid of thumbnails (made once, kept on the store) and the folders stay rows above it
    const grid = FB.kind === "photos" ? L.entries.filter(x => x.kind === "photo") : [];
    for (const e of L.entries) {
      if (grid.length && e.kind === "photo") continue;
      const r = el("button", "row dk-frow" + (FB.hit && e.inode === FB.hit ? " hit" : "") + (e.deleted ? " gone" : "")), tag = FB_TAG[e.kind];
      if (FB.hit && e.inode === FB.hit) requestAnimationFrame(() => r.scrollIntoView({block: "center"}));
      const meta = e.reused ? "its space now holds another file: only the name is left"
                 : e.name_cut ? "FAT keeps no first letter for a deleted short name: the _ stands for it"
                 : e.kind === "folder" ? (e.mtime ? stamp(e.mtime) : "folder") : e.kind === "link" ? `points to ${e.target || "?"}`
                 : `${GB(e.size)}${e.mtime ? " · " + stamp(e.mtime) : ""}`;
      add(r, add(el("div", "dk-fn"), el("b", null, e.name), tag ? el("span", "tag " + tag[1], tag[0]) : null,
                 e.deleted ? el("span", "tag bad", e.reused ? "DELETED, NAME ONLY" : "DELETED") : null), el("div", "mut", meta));
      r.addEventListener("click", () => {
        if (e.reused) toast(FB_REUSED, "warn", 6000);
        else if (e.kind === "folder") {
          FB.path.push({name: e.name, inode: e.inode, deleted: !!e.deleted});
          if (e.deleted) FB.deleted = true;                              // what is inside a deleted folder is deleted too: show it
          FB.page = 0; fbLoad();
        }
        else if (e.kind === "link") toast(`A link: it points to ${e.target || "somewhere else"}`, "warn", 5000);
        else fbOpenFile(e);
      });
      c.appendChild(r);
    }
    if (grid.length) {
      const waiting = el("div", "mut hide", "A disk job is running, so thumbnails wait for it. They come when it ends.");
      c.appendChild(waiting);
      const g = el("div", "dk-grid");
      for (const e of grid) {
        const cell = el("button", "dk-cell" + (FB.hit && e.inode === FB.hit ? " hit" : "") + (e.deleted ? " gone" : ""));
        // a reused inode would draw another file's picture: no thumbnail is asked for
        const img = e.reused ? null : fbThumb("/api/browse/thumb?" + fbQ({image: FB.img, vol: FB.vol, inode: e.inode, size: e.size}), waiting);
        add(cell, img && !img.dataset.failed ? img : null, el("div", "dk-cn", e.name), e.deleted ? el("span", "tag bad", e.reused ? "NAME ONLY" : "DELETED") : null);
        cell.addEventListener("click", () => e.reused ? toast(FB_REUSED, "warn", 6000) : fbOpenFile(e));
        if (FB.hit && e.inode === FB.hit) requestAnimationFrame(() => cell.scrollIntoView({block: "center"}));
        g.appendChild(cell);
      }
      c.appendChild(g);
    }
    if (L.pages > 1) {
      const row = el("div", "btnrow"), prev = el("button", null, "◀ PREV"), next = el("button", null, "NEXT ▶");
      prev.disabled = L.page <= 0; next.disabled = L.page >= L.pages - 1;
      prev.addEventListener("click", () => { FB.page = L.page - 1; fbLoad(); });
      next.addEventListener("click", () => { FB.page = L.page + 1; fbLoad(); });
      add(row, prev, next);
      c.appendChild(row);
    }
  }
  function fbFileView(c) {
    const e = FB.file || {}, fromSearch = FB.from === "search";
    const top = el("div", "btnrow");
    top.appendChild(fbBack(fromSearch ? "BACK TO THE RESULTS" : "BACK TO THE FOLDER", () => { FB.view = fromSearch ? "search" : "folder"; FB.file = null; renderDisk(); }));
    if (fromSearch && FB.hitRow) top.appendChild(fbBack("SHOW IN FOLDER", () => fbShow(FB.hitRow)));
    if (!e.reused) top.appendChild(fbBack("COPY TO THE STORE", () => fbCopyAsk(fbCopyFile(e))));
    c.appendChild(top);
    add(c, el("h2", e.name ? "pv" : null, e.name || "file"), el("div", "mut", `${GB(e.size)}${e.mtime ? " · modified " + stamp(e.mtime) : ""}`));
    if (e.deleted) c.appendChild(el("div", "warn dk-gonenote", FB_GONE));
    const i = FB.info;
    if (!i) return;
    if (i.kind === "text" && FB.text) {
      c.appendChild(el("pre", "dk-text", FB.text.text));
      c.appendChild(el("div", "mut", `${FB.text.encoding}${FB.text.cut ? " · only the start is shown (the first 64 KB)" : ""}`));
    } else if (i.kind === "text") {
      c.appendChild(el("div", "mut", "Reading the text…"));
    } else {
      c.appendChild(el("div", "mut", e.deleted && !e.size ? FB_EMPTY : i.message || "no preview for this kind of file"));
    }
  }

  // The swap checklist (note §4.4): it blocks nothing, and each tick keeps its time. One per write; one can be
  // started on its own (a drive written elsewhere, an original put back).
  function readingLine(L) {
    const row = el("div", "dk-reading"), k = K.cap, cur = (S.st && S.st.machine) || null;
    const slug = L.machine && L.machine !== "unassigned" ? L.machine : null;
    add(row, el("span", k ? null : "mut", k ? `Last saved on this machine: ${k.label} ${savedText(k)} · ${stamp(parseFloat(k.epoch))}`
                                            : "No reading saved on this machine yet."));
    if (slug === cur) {                              // SAVE READING saves to the machine the logger has set
      const b = el("button", "mini", "SAVE READING");
      b.addEventListener("click", () => {
        const cap = $("#b-capture");
        if (cap.disabled) return toast("No live reading to save: the meter is off, or logging has stopped", "warn", 6000);
        cap.click();
      });
      row.appendChild(b);
    } else row.appendChild(el("span", "mut", "Pick this machine on MACHINE to save a reading to it."));
    return row;
  }
  function checklistCard() {
    const c = el("div", "card"), L = K.list;
    c.appendChild(el("h2", null, "Swap checklist"));
    if (!L) { c.appendChild(el("div", "mut", "Reading the checklist…")); return c; }
    c.appendChild(el("div", "mut", !L.write ? "None yet: each WRITE starts one. NEW CHECKLIST starts one on its own."
                                   : L.image ? `${base(L.image)} → ${L.device}${L.target ? " (" + L.target + ")" : ""} · ${stamp(L.at)}`
                                   : `on its own · started ${stamp(L.at)}`));
    const live = !!L.write;
    for (const [when, title] of [["before", "Before the swap"], ["after", "After"]]) {
      c.appendChild(el("h3", null, title));
      for (const it of L.items.filter(i => i.when === when)) {
        const row = el(live ? "button" : "div", "row dk-tick" + (it.done ? " done" : ""));
        add(row, el("span", "dk-box", it.done ? "✓" : ""), el("span", "dk-t", it.text),
            it.done && it.at ? el("span", "mut", hms(it.at)) : null);
        if (live) row.addEventListener("click", () => api("POST", "/api/disk/checklist", {write: L.write, item: it.item, done: !it.done})
          .then(r => { K.list = r; renderDisk(); }).catch(fail));
        c.appendChild(row);
        if (it.item === "five_volts") c.appendChild(readingLine(L));
      }
    }
    {
      const row = el("div", "btnrow"), nw = el("button", null, "NEW CHECKLIST"), other = el("button", null, "OTHER CHECKLIST");
      row.style.marginTop = "8px";
      nw.addEventListener("click", () => api("POST", "/api/disk/checklist/new", {})
        .then(r => { K.list = r; K.listFor = r.write; renderDisk(); }).catch(fail));
      other.addEventListener("click", async () => {
        let r;
        try { r = await api("GET", "/api/disk/checklists"); } catch (e) { return fail(e); }
        if (!r.checklists.length) return toast("No checklists yet: each WRITE starts one", "warn");
        const pick = await pickFrom("Which checklist?", r.checklists.map(x => ({
          key: x.write, title: x.image ? `${base(x.image)} → ${x.device}` : "On its own", find: [(x.image || "").toLowerCase()],
          sub: `${stamp(x.at)} · ${x.done} of ${x.of} ticked`})), L.write);
        if (pick) loadChecklist(pick);
      });
      add(row, nw, other);
      c.appendChild(row);
    }
    return c;
  }

  // --- start ----------------------------------------------------------------------------------
  pvSet(PV.on);                     // PRIVACY: gatbox-web sent the page with html.priv when it is on
  $("#sy-priv-on").addEventListener("click", () => api("POST", "/api/privacy", {on: true}).then(p => pvSet(p.on)).catch(fail));
  $("#sy-priv-off").addEventListener("click", () => api("POST", "/api/privacy", {on: false}).then(p => pvSet(p.on)).catch(fail));
  tick();
  loadProfiles().then(() => { renderMeter(); }).catch(fail);
  loadSystem(); loadDevices();
  setInterval(loadSystem, 10000);
  setInterval(() => { if (S.view === "system") loadSystem(); }, 5000);
  setInterval(loadDevices, 15000);
  loadDisk();
  setInterval(() => { if (S.view === "disk") loadDisk(); }, 5000);     // a drive put on the dock shows up
  setInterval(() => { if (S.view === "logic" && LG) LG.refresh(); }, 5000);  // the analyzer plugged in or out
  setInterval(() => { if (S.view !== "disk") loadDisk(); }, 15000);    // the nav's line
  setInterval(() => { if (S.view === "disk" && K.send && K.send.current) loadImages(); }, 30000);   // SENDING n % while an image goes up
  setInterval(() => { if (S.view === "sessions") loadSessions(); }, 30000);
  connect();
  window.GDashRunning = true;       // index.html's load check: this script ran to the end
})();

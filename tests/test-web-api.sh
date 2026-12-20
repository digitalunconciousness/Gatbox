#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# gatbox-web's JSON API (M4d) against a real gatbox-raillog driven by tools/gatbox-replay, plus every URL from
# before the API. Covers: the SSE stream (hello, backlog, samples as the replay produces them, session rollovers,
# the spike / alarm rule, heartbeats), /api/meter, profile / alarm switch / machine changes (and the new files they
# start), marks (live and pending -> mark-before-start), captures, NEW, sessions + report, system, devices, roster,
# and the validation rules. A synthetic roster (two entries) stands in for the real one, which is workplace data.
# Temp dirs and spare ports only: the real logger, port, logs and state are never touched.
#   bash tests/test-web-api.sh
set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
REPLAY="$REPO/tools/gatbox-replay"; LOGGER="$REPO/backend/gatbox-raillog"
T=$(mktemp -d); PORT=8095; B="http://127.0.0.1:$PORT"
cleanup() { for p in "$T"/*.pid; do [ -f "$p" ] && kill -TERM -- -"$(cat "$p")" 2>/dev/null; done
            if [ -n "${TEST_KEEP:-}" ]; then echo "kept $T"; else rm -rf "$T"; fi; }
trap cleanup EXIT
pass=0; fail=0
check() { if eval "$2"; then pass=$((pass + 1)); echo "  ok    $1"; else fail=$((fail + 1)); echo "  FAIL  $1"; fi; }
waitfor() { for _ in $(seq "${2:-100}"); do eval "$1" && return 0; sleep 0.1; done; return 1; }
mkdir -p "$T"/{log,run,ctrl,cache,data,led}; echo '[mmc0] none' > "$T/led/trigger"; : > "$T/led/brightness"; : > "$T/port"
cp "$REPO/data/profiles.json" "$REPO/data/gatbox-machine-specs.json" "$T/data/"
cat > "$T/data/gatbox-barcade-roster.json" <<'EOF'
{"meta": {"platforms": {"test_hdd": {"desc": "Test platform with a hard drive", "faults": ["drive failure"],
                                     "parts": ["CF adapter"], "pm": "image the drive"}},
          "risk_legend": {"hdd": "aging drive"},
          "critical_actions": {"image_drive_now": {"note": "Image the drive.", "ide_to_cf_ssd": ["Gauntlet Legends"]},
                               "control_wear_hotspots": {"four_player_harness": ["Gauntlet"]}}},
 "video_games": [{"slug": "gauntlet-legends", "name": "Gauntlet Legends", "platform": "test_hdd", "mfr": "Atari/Midway",
                  "risk": ["hdd"], "faults": [], "parts": [], "notes": "test entry"},
                 {"slug": "gauntlet", "name": "Gauntlet", "platform": "test_hdd", "mfr": "Atari", "risk": [],
                  "faults": [], "parts": [], "notes": ""}],
 "pinball": [], "retired": []}
EOF
export GATBOX_DATA="$T/data"
# sigrok writes OHM SIGN (U+2126); the display uses Greek omega (U+03A9, gatboxlib.modes). Spelled as UTF-8 bytes: bash's
# $'\u2126' is only the character in a UTF-8 locale, and is the literal text "\u2126" in the C locale.
OHM=$(printf '\xe2\x84\xa6'); OMEGA=$(printf '\xce\xa9')

# replay sources: 2026-09-21 timestamps; the logger stamps its own
mkcsv() { local out=$1; shift
          { echo "iso_time,epoch,value,unit,flags,uptime_s"; echo "# clock=ntp"; e=1790000000
            for r in "$@"; do echo "2026-09-21T00:00:00,$e.5,$r,$((e - 1789999000)).00"; e=$((e + 1)); done; } > "$out"; }
rep() { local n=$1 r=$2 i; for ((i = 0; i < n; i++)); do echo "$r"; done; }
logger_start() {   # <csv> <lines/s>: the logger over a replay; HOLD keeps the "port" open when the file is done
    env GATBOX_SIGROK="$REPLAY" GATBOX_REPLAY_FILE="$1" GATBOX_REPLAY_RATE="$2" GATBOX_REPLAY_HOLD=1 \
        GATBOX_DMM_PORT="$T/port" GATBOX_LOGDIR="$T/log" RUNTIME_DIRECTORY="$T/run" GATBOX_CTRL="$T/ctrl" \
        GATBOX_LED="$T/led" GATBOX_CLOCK_WAIT=0 GATBOX_NTP_SYNCED=yes GATBOX_META="$REPO/backend/gatbox-meta" \
        setsid bash "$LOGGER" >> "$T/journal" 2>&1 &
    echo $! > "$T/logger.pid"
}
logger_stop() { kill -TERM -- -"$(cat "$T/logger.pid")" 2>/dev/null; wait "$(cat "$T/logger.pid")" 2>/dev/null; rm -f "$T/logger.pid"; }
nfiles() { find "$T/log" -name 'rail_*.csv' | wc -l; }
newest() { ls -1 "$T/log" | LC_ALL=C sort | tail -1; }   # C order: _2 after the plain name
# api <METHOD> <path> [json]: prints the HTTP code; the body lands in $T/body
api() { curl -s -o "$T/body" -w '%{http_code}' -X "$1" -H 'Content-Type: application/json' ${3:+--data "$3"} "$B$2"; }
js() { python3 -c "import json,sys; d=json.load(open('$T/body')); print($1)"; }
js2() { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print($2)" "$1"; }

# an old-format session (no profile lines) and a copy of the 09-25 fixture, if this Pi has it
mkcsv "$T/log/rail_20260921_000000.csv" "5.01,V,DC AUTO" "5.02,V,DC AUTO" "5.03,V,DC AUTO" "4.99,V,DC AUTO"
mkdir -p "$T/wifi" "$T/sync"
FX=/var/log/gatbox/rail_20260925_021402.csv
[ -r "$FX" ] && cp "$FX" "$T/log/"

GATBOX_WEB_PORT=$PORT STATE_DIRECTORY="$T/ctrl" CACHE_DIRECTORY="$T/cache" GATBOX_LOGDIR="$T/log" GATBOX_RUNDIR="$T/run" \
GATBOX_REPORT="$REPO/tools/gatbox-rail-report" GATBOX_WEB_HEARTBEAT=1 MPLCONFIGDIR="$T/cache/mpl" \
GATBOX_WIFI_SPOOL="$T/wifi" GATBOX_SYNC_STATE="$T/sync" GATBOX_INSTALLED="$T/installed.json" \
    setsid python3 "$REPO/backend/gatbox-web" > "$T/web.log" 2>&1 &
echo $! > "$T/web.pid"
waitfor 'curl -fs -o /dev/null "$B/kiosk/state"' 50 || { echo "gatbox-web didn't start"; cat "$T/web.log"; exit 1; }

echo "old URLs:"
O=rail_20260921_000000.csv
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
check "/ lists the old session"              'curl -fs "$B/" | grep -q "2026-09-21 00:00:00"'
check "/ tags each session with the report's verdict" 'curl -fs "$B/" | grep -q "held the window"'
check "/s/ 200, /png/ 200, /csv/ 200"        '[ "$(code "$B/s/$O") $(code "$B/png/$O") $(code "$B/csv/$O")" = "200 200 200" ]'
check "/s/ with lo/hi still works"           'curl -fs "$B/s/$O?lo=5.0&hi=5.02" | grep -q "EXCURSIONS (1)"'
check "/pdf/ is a PDF"                       'curl -fs "$B/pdf/$O" | head -c 5 | grep -q "%PDF-"'
check "/pdf/ with from/to"                   '[ "$(code "$B/pdf/$O?from=2026-09-21T00:00&to=2026-09-21T00:01")" = 200 ]'
check "/csv/ is the file itself"             'cmp -s <(curl -fs "$B/csv/$O") "$T/log/$O"'
f=$([ -d /usr/local/share/gatbox-web/fonts ] && echo 200 || echo 404)
check "/font/ (installed: $f), unknown: 404"  '[ "$(code "$B/font/ShareTechMono-Regular.ttf") $(code "$B/font/x.ttf")" = "$f 404" ]'
check "/kiosk/state"                         '[ "$(curl -fs "$B/kiosk/state")" = "{\"exit_at\": 0, \"shutdown_at\": 0}" ]'
check "POST /control stop -> 303, flag"      '[ "$(code -X POST -d action=stop "$B/control")" = 303 ] && [ -e "$T/ctrl/stopped" ]'
check "POST /control start -> 303, flags"    '[ "$(code -X POST -d action=start "$B/control")" = 303 ] && [ ! -e "$T/ctrl/stopped" ] && [ -e "$T/ctrl/start-request" ]'
check "POST /control junk -> 400"            '[ "$(code -X POST -d action=boom "$B/control")" = 400 ]'
check "unknown session -> 404"               '[ "$(code "$B/s/rail_20990101_000000.csv") $(code "$B/csv/../etc/passwd")" = "404 404" ]'
if [ -r "$FX" ]; then
    check "09-25 fixture: page + 3 suspect OV" 'curl -fs "$B/s/rail_20260925_021402.csv" | grep -q "OVER-VOLTAGE (3): above 5.775 V; 3 suspect"'
    check "09-25 fixture: verdict + tiles + tags, text collapsed" 'p=$(curl -fs "$B/s/rail_20260925_021402.csv"); grep -q "HELD THE WINDOW" <<<"$p" && [ "$(grep -o "tag warn\">suspect" <<<"$p" | wc -l)" = 3 ] && grep -q "<details><summary>Full text report" <<<"$p" && ! grep -q "left the window" <<<"$p"'
fi

echo "SSE + the alarm rule (replay at 20/s):"
rows=(); mapfile -t rows < <(rep 10 "5.01,V,DC AUTO"; echo "6.20,V,DC AUTO"; rep 5 "5.02,V,DC AUTO"
    echo "6.10,V,DC AUTO"; echo "6.25,V,DC AUTO"; echo "6.15,V,DC AUTO"; rep 5 "5.01,V,DC AUTO"
    echo "inf,TV,DC AUTO"; rep 3 "5.01,V,DC AUTO"; rep 6 "1.20,k$OHM,AUTO")
mkcsv "$T/a.csv" "${rows[@]}"
curl -sN "$B/api/rail/live?backlog=5" > "$T/sse" & echo $! > "$T/sse.pid"
waitfor 'grep -q "^event: hello" "$T/sse"' 30
logger_start "$T/a.csv" 20
waitfor 'grep -q "^event: session" "$T/sse" && grep -c "^event: sample" "$T/sse" | grep -q "^3[0-9]$"' 100
sleep 0.5
api GET /api/meter >/dev/null
check "GET /api/meter while logging: OHM, 1.20 kΩ" '[ "$(js "d[\"logging\"], d[\"mode\"], d[\"display\"], d[\"dial_ok\"]")" = "True OHM 1.20 k$OMEGA False" ]'
waitfor 'grep -q "\"file\": null" "$T/sse"' 120                 # 5 s of silence ends the session
logger_stop
sleep 1.2; kill "$(cat "$T/sse.pid")"; rm -f "$T/sse.pid"
ev() { python3 - "$T/sse" "$1" <<'EOF'
import json, sys
evs, cur = [], {}
for line in open(sys.argv[1], encoding="utf-8"):
    line = line.rstrip("\n")
    if not line:
        if "event" in cur: evs.append(cur)
        cur = {}
        continue
    k, _, v = line.partition(": ")
    cur[k] = v
r = eval(sys.argv[2], {"evs": evs, "json": json, "D": lambda e: json.loads(e["data"])})
print(*r) if isinstance(r, tuple) else print(r)
EOF
}
check "hello first, with the meter snapshot"  '[ "$(ev "evs[0][\"event\"], \"profile\" in D(evs[0])")" = "hello True" ]'
check "backlog event (empty at connect)"      '[ "$(ev "[D(e)[\"rows\"] for e in evs if e[\"event\"] == \"backlog\"]")" = "[[]]" ]'
check "one sample event per reading (33)"     '[ "$(ev "sum(e[\"event\"] == \"sample\" for e in evs)")" = 33 ]'   # 34 sent; a dial turn's first reading is '# settling='
check "samples in replay order, base units"   '[ "$(ev "[D(e)[\"raw\"] for e in evs if e[\"event\"] == \"sample\"][9:12]")" = "['"'"'5.01'"'"', '"'"'6.20'"'"', '"'"'5.02'"'"']" ]'
check "OL: v null, ol true, display OL"       '[ "$(ev "[(D(e)[\"v\"], D(e)[\"ol\"], D(e)[\"display\"]) for e in evs if e[\"event\"] == \"sample\" and D(e)[\"ol\"]]")" = "[(None, True, '"'"'OL'"'"')]" ]'
check "per-sample alarm: spike, then alarm x2" '[ "$(ev "[D(e)[\"alarm\"] for e in evs if e[\"event\"] == \"sample\" and D(e)[\"alarm\"] not in (\"ok\", None)]")" = "['"'"'spike'"'"', '"'"'spike'"'"', '"'"'alarm'"'"', '"'"'alarm'"'"']" ]'
check "alarm events: spike, closed, spike, alarm, closed" '[ "$(ev "[(D(e)[\"kind\"], D(e)[\"open\"]) for e in evs if e[\"event\"] == \"alarm\"]")" = "[('"'"'spike'"'"', True), ('"'"'spike'"'"', False), ('"'"'spike'"'"', True), ('"'"'alarm'"'"', True), ('"'"'alarm'"'"', False)]" ]'
check "the alarm's peak + count"              '[ "$(ev "[(D(e)[\"peak\"], D(e)[\"n\"]) for e in evs if e[\"event\"] == \"alarm\"][-1]")" = "6.25 3" ]'
check "OL is not over-voltage"                '[ "$(ev "[D(e)[\"alarm\"] for e in evs if e[\"event\"] == \"sample\" and D(e)[\"ol\"]]")" = "['"'"'ok'"'"']" ]'
check "dial turn: a session event, new file"  '[ "$(ev "[bool(D(e)[\"file\"]) for e in evs if e[\"event\"] == \"session\"]")" = "[True, True, False]" ]'
check "OHM file: no alarm evaluation"         '[ "$(ev "{D(e)[\"alarm\"] for e in evs if e[\"event\"] == \"sample\" and D(e)[\"mode\"] == \"OHM\"}")" = "{None}" ]'
check "heartbeats"                            '[ "$(ev "sum(e[\"event\"] == \"heartbeat\" for e in evs) >= 2")" = True ]'
check "event ids increase"                    '[ "$(ev "(lambda i: i == sorted(i) and len(set(i)) == len(i))([int(e[\"id\"]) for e in evs if \"id\" in e])")" = True ]'
A1=$(ls -1 "$T/log" | LC_ALL=C sort | grep -v "^$O$\|20260925" | head -1)

echo "wi-fi (the Pi's own screen only):"
# The loopback refusals live in tests/test-scan.py, beside /api/scan's: that is where the
# LAN-address machinery already is, and a second copy of it here would be a second thing to
# keep right.
check "GET works from the Pi"                 '[ "$(api GET /api/wifi)" = 200 ]'
check "GET offers saved, in range, and the last outcome"       '[ "$(js "sorted(k for k in d if k in (\"saved\", \"in_range\", \"last\"))")" = "['"'"'in_range'"'"', '"'"'last'"'"', '"'"'saved'"'"']" ]'
# Saved networks are SSIDs. There is no endpoint, at any access level, that reads a key back.
# By value, with a real outcome on disk. The previous form grepped for field *names* at a
# point in the run where `last` was null -- it would have passed against a response that
# contained the key under any name at all.
printf '{"at":1,"action":"join","ssid":"BenchNet","ok":false,"state":"on-other-network","where":"OtherNetwork","detail":"bad key hunter2-not-real here"}' > "$T/wifi/status.json"
check "GET never returns a key, by value"     '! curl -fsS "$B/api/wifi" | grep -qF "hunter2-not-real"'
check "and it does return the outcome"        '[ "$(api GET /api/wifi)" = 200 ] && [ "$(js "d[\"last\"][\"state\"]")" = on-other-network ]'
# The one thing someone standing at a box whose rejoin failed actually needs: which network
# it is on now. A named field, unlike `detail`, which is nmcli's text and stays out.
check "and which network it ended up on"      '[ "$(js "d[\"last\"][\"where\"]")" = OtherNetwork ]'
rm -f "$T/wifi/status.json"
WSPOOL="$T/wifi"
check "POST writes a join request"            '[ "$(api POST /api/wifi "{\"ssid\":\"BenchNet\",\"psk\":\"hunter2-not-real\"}")" = 202 ] && [ -f "$WSPOOL/request.json" ]'
check "the request is 0600, not group-readable" '[ "$(stat -c %a "$WSPOOL/request.json")" = 600 ]'
check "it carries the ssid and the key"       '[ "$(js2 "$WSPOOL/request.json" "d[\"action\"], d[\"ssid\"], d[\"psk\"]")" = "join BenchNet hunter2-not-real" ]'
rm -f "$WSPOOL/request.json"
check "POST with no ssid is 400"              '[ "$(api POST /api/wifi "{\"psk\":\"x\"}")" = 400 ]'
check "POST with a 33-byte ssid is 400"       '[ "$(api POST /api/wifi "{\"ssid\":\"'"$(printf 'x%.0s' {1..33})"'\"}")" = 400 ]'
check "DELETE writes a forget request"        '[ "$(api DELETE /api/wifi/OldArcade)" = 202 ] && [ "$(js2 "$WSPOOL/request.json" "d[\"action\"], d[\"ssid\"]")" = "forget OldArcade" ]'
rm -f "$WSPOOL/request.json"
check "a refresh asks the helper to scan"     '[ "$(api POST /api/wifi "{\"action\":\"scan\"}")" = 202 ] && [ "$(js2 "$WSPOOL/request.json" "d[\"action\"]")" = scan ]'
rm -f "$WSPOOL/request.json"

echo "one slot, so a request is identified and not quietly overwritten:"
# The spool holds one request. A second one used to overwrite the first, which was then lost
# with nothing said -- and the card, polling the single status file, could show the previous
# join's outcome as the answer to the button just pressed.
check "POST answers 202 with an id"           '[ "$(api POST /api/wifi "{\"ssid\":\"BenchNet\",\"psk\":\"hunter2-not-real\"}")" = 202 ]'
RID=$(js 'd["id"]')
check "the id is not empty"                   '[ -n "$RID" ]'
check "the request on disk carries that id"   '[ "$(js2 "$WSPOOL/request.json" "d[\"id\"]")" = "$RID" ]'
check "a second request is refused"           '[ "$(api POST /api/wifi "{\"ssid\":\"Other\",\"psk\":\"x\"}")" = 409 ]'
check "and the first is still waiting"        '[ "$(js2 "$WSPOOL/request.json" "d[\"ssid\"]")" = BenchNet ]'
check "GET says a join is waiting"            '[ "$(api GET /api/wifi)" = 200 ] && [ "$(js "d[\"pending\"][\"action\"]")" = join ]'
check "waiting, not stale"                    '[ "$(js "d[\"pending\"][\"stale\"]")" = False ]'
check "and pending never carries the key"     '! curl -fsS "$B/api/wifi" | grep -qF "hunter2-not-real"'
# An abandoned request is a plaintext key sitting on disk: gatbox-wifi only runs because
# gatbox-wifi.path saw the file appear, so where that unit is not enabled nothing would ever
# take it. This endpoint is polled from the Pi's own screen, which is where a stuck request
# gets noticed, so it is what sweeps one.
python3 -c "import os, sys, time; os.utime(sys.argv[1], (0, time.time() - 600))" "$WSPOOL/request.json"
check "an abandoned request reads as stale"   '[ "$(api GET /api/wifi)" = 200 ] && [ "$(js "d[\"pending\"][\"stale\"]")" = True ]'
check "and is swept off disk with its key"    '[ ! -e "$WSPOOL/request.json" ]'
check "so the next request is accepted"       '[ "$(api POST /api/wifi "{\"ssid\":\"BenchNet\",\"psk\":\"hunter2-not-real\"}")" = 202 ]'
rm -f "$WSPOOL/request.json"
check "nothing waiting reads as nothing"      '[ "$(api GET /api/wifi)" = 200 ] && [ "$(js "d[\"pending\"]")" = None ]'
check "DELETE answers with an id too"         '[ "$(api DELETE /api/wifi/OldArcade)" = 202 ] && [ -n "$(js "d[\"id\"]")" ]'
rm -f "$WSPOOL/request.json"
check "a scan answers with one as well"       '[ "$(api POST /api/wifi "{\"action\":\"scan\"}")" = 202 ] && [ -n "$(js "d[\"id\"]")" ]'
rm -f "$WSPOOL/request.json"

echo "sessions + report:"
api GET /api/rail/sessions >/dev/null
check "sessions: newest first, both new files" '[ "$(js "len(d[\"sessions\"]) >= 3 and d[\"sessions\"][0][\"file\"] > d[\"sessions\"][-1][\"file\"]")" = True ]'
check "the VDC file: 2 OV, profile rail-5v"   '[ "$(js "[(s[\"ov\"], s[\"profile\"][\"id\"], s[\"mode\"], s[\"window\"][\"lo\"]) for s in d[\"sessions\"] if s[\"file\"] == \"$A1\"]")" = "[(2, '"'"'rail-5v'"'"', '"'"'VDC'"'"', 4.75)]" ]'
check "old file: default window, clock ntp"   '[ "$(js "[(s[\"window\"][\"source\"][:7], s[\"clock\"][\"source\"]) for s in d[\"sessions\"] if s[\"file\"] == \"$O\"]")" = "[('"'"'default'"'"', '"'"'ntp'"'"')]" ]'
check "sessions: the verdict travels, decided once"  '[ "$(js "[(s[\"verdict\"][\"state\"], s[\"verdict\"][\"css\"]) for s in d[\"sessions\"] if s[\"file\"] == \"$A1\"]")" = "[('"'"'over'"'"', '"'"'bad'"'"')]" ]'
api GET "/api/rail/report/$A1" >/dev/null
check "report: carries the verdict too"       '[ "$(js "d[\"verdict\"][\"state\"], d[\"verdict\"][\"title\"]")" = "over OVER-VOLTAGE" ]'
check "report: text, OV sections, links"      '[ "$(js "\"OVER-VOLTAGE (2)\" in d[\"text\"], len(d[\"over_voltage\"]), d[\"png\"].startswith(\"/png/\"), d[\"csv\"]")" = "True 2 True /csv/$A1" ]'
check "report PNG link works"                 '[ "$(code "$B$(js "d[\"png\"]")")" = 200 ]'
check "report with lo/hi + range"             '[ "$(api GET "/api/rail/report/$A1?lo=5.0&hi=5.3&from=2000-01-01T00:00")" = 200 ] && [ "$(js "d[\"window\"][\"lo\"], d[\"range\"][\"from\"]")" = "5.0 2000-01-01T00:00:00" ]'
check "report: unknown / traversal -> 404"    '[ "$(api GET /api/rail/report/nope.csv) $(api GET /api/rail/report/..%2F..%2Fetc%2Fpasswd)" = "404 404" ]'
check "samples: lone = spike, a run of 3 = alarm x3" '[ "$(api GET "/api/rail/samples/$A1")" = 200 ] && [ "$(js "[r[6] for r in d[\"rows\"] if r[6] in (\"spike\", \"alarm\")], d[\"n\"], d[\"alarm_hi\"]")" = "['"'"'spike'"'"', '"'"'alarm'"'"', '"'"'alarm'"'"', '"'"'alarm'"'"'] 28 5.775" ]'
if [ -r "$FX" ]; then
    check "samples: 09-25 fixture squeezed to 200 points keeps its 3 spikes" '[ "$(api GET "/api/rail/samples/rail_20260925_021402.csv?max=200")" = 200 ] && [ "$(js "d[\"downsampled\"], len(d[\"rows\"]) <= 210, sum(r[6] == \"spike\" for r in d[\"rows\"]), d[\"n\"]")" = "True True 3 10251" ]'
fi
check "samples: unknown -> 404"               '[ "$(api GET /api/rail/samples/nope.csv)" = 404 ]'
check "/dash/: page, files; nothing else"     '[ "$(code "$B/dash/") $(code "$B/dash/dash.js") $(code "$B/dash/chart.js") $(code "$B/dash/dash.css")" = "200 200 200 200" ] && [ "$(code "$B/dash/x.py") $(code "$B/dash/..%2F..%2Fbackend%2Fgatbox-web") $(code "$B/dash/nope.js")" = "404 404 404" ] && [ "$(code "$B/dash")" = 301 ]'
check "phone view links the dashboard"        'curl -fs "$B/" | grep -q "href=\"/dash/\""'

echo "profile, alarm switch, machine, NEW, marks, captures (live session):"
mapfile -t rows < <(rep 1200 "5.01,V,DC AUTO"); mkcsv "$T/b.csv" "${rows[@]}"
logger_start "$T/b.csv" 20
n0=$(nfiles); waitfor '[ "$(nfiles)" -gt $n0 ] && api GET /api/meter >/dev/null && [ "$(js "d[\"logging\"]")" = True ]'
check "meter: VDC, dial ok, +5V profile"      '[ "$(js "d[\"mode\"], d[\"dial_ok\"], d[\"profile\"][\"id\"], d[\"leads_reversed\"]")" = "VDC True rail-5v False" ]'
check "PUT without JSON type -> 415"          '[ "$(curl -s -o /dev/null -w "%{http_code}" -X PUT --data "{\"id\":\"ripple\"}" "$B/api/meter/profile")" = 415 ]'
check "PUT unknown profile -> 400"            '[ "$(api PUT /api/meter/profile "{\"id\":\"nope\"}")" = 400 ]'
check "PUT bad JSON -> 400"                   '[ "$(api PUT /api/meter/profile "{nope")" = 400 ]'
check "PUT NaN ceiling -> 400"                '[ "$(api PUT /api/meter/profile "{\"id\":\"ripple\",\"ceiling\":NaN}")" = 400 ]'
check "PUT window on a no-window profile -> 400" '[ "$(api PUT /api/meter/profile "{\"id\":\"diode\",\"window\":[0,1]}")" = 400 ]'
check "PUT lo >= hi -> 400"                   '[ "$(api PUT /api/meter/profile "{\"id\":\"current\",\"window\":[2,1]}")" = 400 ]'
check "PUT body over 4 KB -> 413"             '[ "$(api PUT /api/meter/profile "{\"id\":\"$(head -c 5000 /dev/zero | tr "\0" x)\"}")" = 413 ]'
check "DELETE /api/meter -> 405"              '[ "$(api DELETE /api/meter)" = 405 ]'
n0=$(nfiles)
check "PUT ripple ceiling 0.15 -> new file"   '[ "$(api PUT /api/meter/profile "{\"id\":\"ripple\",\"ceiling\":0.15}")" = 200 ] && [ "$(js "d[\"new_file\"], d[\"profile\"][\"window\"], d[\"profile\"][\"source\"]")" = "True [0.0, 0.15] user" ]'
# the logger makes the file, then gatbox-meta's lines land a moment later: wait for them, not just the file
waitfor '[ "$(nfiles)" -gt $n0 ] && grep -q "^# alarm_hi=" "$T/log/$(newest)"'; F=$T/log/$(newest)
check "new file's header: ripple, user window, no alarm" 'grep -qx "# profile=ripple" "$F" && grep -qx "# window=0..0.15 source=user" "$F" && grep -qx "# alarm_hi=none" "$F"'
waitfor 'api GET /api/meter >/dev/null && [ "$(js "d[\"file\"]")" = "$(basename "$F")" ]'
check "meter: dial VDC vs ripple (VAC): dial_ok false" '[ "$(js "d[\"dial_ok\"], [e[\"key\"] for e in d[\"expected\"]]")" = "False ['"'"'VAC'"'"']" ]'
check "ripple's ceiling remembered"           '[ "$(api PUT /api/meter/profile "{\"id\":\"rail-5v\"}")" = 200 ] && [ "$(api PUT /api/meter/profile "{\"id\":\"ripple\"}")" = 200 ] && [ "$(js "d[\"profile\"][\"window\"]")" = "[0.0, 0.15]" ]'
api PUT /api/meter/profile '{"id":"rail-5v"}' >/dev/null
check "ALARM OFF"                             '[ "$(api PUT /api/meter/alarm "{\"on\":false}")" = 200 ] && [ "$(js "d[\"alarm\"][\"on\"]")" = False ] && [ -e "$T/ctrl/alarm.json" ]'
check "alarm switch: bad body -> 400"         '[ "$(api PUT /api/meter/alarm "{\"on\":\"no\"}")" = 400 ]'
check "another profile turns it back on"      '[ "$(api PUT /api/meter/profile "{\"id\":\"rail-12v\"}")" = 200 ] && [ "$(js "d[\"alarm\"][\"on\"]")" = True ]'
api PUT /api/meter/profile '{"id":"rail-5v"}' >/dev/null
check "machine: unknown slug -> 404"          '[ "$(api PUT /api/machine "{\"slug\":\"../../etc\"}")" = 404 ]'
# settle after the profile changes above: the logger is on the rail-5v file and no new-file request is pending (a PUT
# landing in the gap between files rightly says new_file=false: the next file gets the machine anyway)
waitfor 'api GET /api/meter >/dev/null && [ "$(js "d[\"logging\"]")" = True ] && [ "$(js "d[\"file\"]")" = "$(newest)" ] && grep -qx "# profile=rail-5v" "$T/log/$(newest)" && ! [ "$T/ctrl/start-request" -nt "$T/run/session-ref" ]' 150
n0=$(nfiles)
check "PUT machine -> changed, new file"      '[ "$(api PUT /api/machine "{\"slug\":\"gauntlet-legends\"}")" = 200 ] && [ "$(js "d[\"changed\"], d[\"new_file\"], d[\"entry\"][\"name\"]")" = "True True Gauntlet Legends" ]'
waitfor '[ "$(nfiles)" -gt $n0 ] && grep -q "^# machine=" "$T/log/$(newest)"'; F=$T/log/$(newest)
check "header: machine + its spec window"     'grep -qx "# machine=gauntlet-legends" "$F" && grep -qx "# window=4.9..5.1 source=machine:gauntlet-legends" "$F" && grep -qx "# alarm_hi=5.61" "$F"'
waitfor 'api GET /api/meter >/dev/null && [ "$(js "d[\"file\"]")" = "$(basename "$F")" ]'
n0=$(nfiles)
check "same machine again: nothing"           '[ "$(api PUT /api/machine "{\"slug\":\"gauntlet-legends\"}")" = 200 ] && [ "$(js "d[\"changed\"], d[\"new_file\"]")" = "False False" ]'
sleep 0.5
check "... and no new file"                   '[ "$(nfiles)" = $n0 ]'
check "GET /api/machine: the merged entry"    '[ "$(api GET /api/machine)" = 200 ] && [ "$(js "d[\"slug\"], d[\"entry\"][\"platform_info\"][\"desc\"], d[\"entry\"][\"spec\"][\"rails\"][\"+5V\"]")" = "gauntlet-legends Test platform with a hard drive [4.9, 5.1]" ]'
check "roster: critical actions by name, longest wins" '[ "$(api GET /api/roster/gauntlet-legends)" = 200 ] && [ "$(js "[c[\"path\"] for c in d[\"critical_actions\"]]")" = "['"'"'image_drive_now/ide_to_cf_ssd'"'"']" ] && [ "$(api GET /api/roster/gauntlet)" = 200 ] && [ "$(js "[c[\"path\"] for c in d[\"critical_actions\"]]")" = "['"'"'control_wear_hotspots/four_player_harness'"'"']" ]'
check "roster: listing, unknown -> 404"       '[ "$(api GET /api/roster)" = 200 ] && [ "$(js "len(d[\"machines\"])")" = 2 ] && [ "$(api GET /api/roster/nope)" = 404 ]'
check "mark: bad source / long / tab -> 400"  '[ "$(api POST /api/mark "{\"source\":\"x\"}") $(api POST /api/mark "{\"source\":\"phone\",\"label\":\"$(printf %041d 0)\"}") $(api POST /api/mark "{\"source\":\"phone\",\"label\":\"a\\tb\"}")" = "400 400 400" ]'
check "mark while live -> 201, not pending"   '[ "$(api POST /api/mark "{\"source\":\"dashboard\",\"label\":\"it just crashed\"}")" = 201 ] && [ "$(js "d[\"pending\"]")" = False ]'
waitfor 'grep -q "^# mark=.*,dashboard,it just crashed$" "$F"'
check "... in the live file at the next sample" 'grep -q "^# mark=.*,dashboard,it just crashed$" "$F"'
check "capture: label required -> 400"        '[ "$(api POST /api/captures "{}")" = 400 ]'
check "capture the live reading -> 201"       '[ "$(api POST /api/captures "{\"label\":\"U12 pin 3\"}")" = 201 ] && [ "$(js "d[\"value\"], d[\"unit\"], d[\"machine\"], d[\"mode\"]")" = "5.01 V gauntlet-legends VDC" ]'
check "GET captures for the machine"          '[ "$(api GET /api/captures)" = 200 ] && [ "$(js "d[\"machine\"], [(c[\"label\"], c[\"value\"], c[\"profile\"]) for c in d[\"captures\"]]")" = "gauntlet-legends [('"'"'U12 pin 3'"'"', '"'"'5.01'"'"', '"'"'rail-5v'"'"')]" ]'
check "captures: unknown machine -> 404"      '[ "$(api GET "/api/captures?machine=..%2Fprofile")" = 404 ]'
n0=$(nfiles)
check "DELETE machine -> new file"            '[ "$(api DELETE /api/machine)" = 200 ] && [ "$(js "d[\"changed\"], d[\"new_file\"]")" = "True True" ]'
waitfor '[ "$(nfiles)" -gt $n0 ] && grep -q "^# alarm_hi=" "$T/log/$(newest)"'
check "... without a machine line"            '! grep -q "^# machine=" "$T/log/$(newest)"'
waitfor 'api GET /api/meter >/dev/null && [ "$(js "d[\"file\"]")" = "$(newest)" ]'
n0=$(nfiles)
check "POST /api/session/new -> 202, new file" '[ "$(api POST /api/session/new)" = 202 ] && waitfor "[ \"\$(nfiles)\" -gt $n0 ]"'
logger_stop

echo "no live session:"
waitfor 'api GET /api/meter >/dev/null && [ "$(js "d[\"logging\"]")" = False ]' 150
check "meter: not logging, no value"          '[ "$(js "d[\"logging\"], d[\"value\"], d[\"display\"]")" = "False None None" ]'
check "capture without a live reading -> 409" '[ "$(api POST /api/captures "{\"label\":\"x\"}")" = 409 ]'
check "mark with no session -> pending"       '[ "$(api POST /api/mark "{\"source\":\"phone\",\"label\":\"before power-on\"}")" = 201 ] && [ "$(js "d[\"pending\"]")" = True ]'
check "... listed in /api/meter"              'api GET /api/meter >/dev/null && [ "$(js "[m[\"label\"] for m in d[\"marks_pending\"]]")" = "['"'"'before power-on'"'"']" ]'
mapfile -t rows < <(rep 100 "5.01,V,DC AUTO"); mkcsv "$T/c.csv" "${rows[@]}"
n0=$(nfiles); logger_start "$T/c.csv" 20; waitfor '[ "$(nfiles)" -gt $n0 ] && grep -q "^# mark-before-start=" "$T/log/$(newest)"'
check "... lands in the next file as mark-before-start" 'grep -q "^# mark-before-start=.*,phone,before power-on$" "$T/log/$(newest)"'
waitfor 'api GET /api/meter >/dev/null && [ "$(js "len(d[\"marks_pending\"]), len(d[\"session\"][\"marks\"])")" = "0 1" ]'   # the follower reads it ≤0.25 s later
check "... and is no longer pending"          '[ "$(js "len(d[\"marks_pending\"]), [m[\"label\"] for m in d[\"session\"][\"marks\"]]")" = "0 ['"'"'before power-on'"'"']" ]'
logger_stop

check "POST /api/session/stop -> 202, stopped" '[ "$(api POST /api/session/stop)" = 202 ] && [ -e "$T/ctrl/stopped" ] && [ "$(api POST /api/session/new)" = 202 ] && [ ! -e "$T/ctrl/stopped" ]'

echo "system + devices:"
check "/api/system: the panel's fields"       '[ "$(api GET /api/system)" = 200 ] && [ "$(js "all(k in d for k in (\"temp_c\", \"throttled\", \"ext5v_v\", \"disk\", \"network\", \"clock\", \"kiosk\", \"versions\", \"logger\", \"hub\"))")" = True ]'
check "/api/system: installed is null before the bootstrap has recorded one"  '[ "$(js "d[\"installed\"] is None")" = True ]'
check "/api/system: hub is null until sync runs"  '[ "$(js "d[\"hub\"] is None")" = True ]'
check "/api/system: clock source + disk"      '[ "$(js "d[\"clock\"][\"source\"] in (\"ntp\", \"rtc\", \"unverified\"), d[\"disk\"][\"system\"][\"total\"] > 0")" = "True True" ]'
check "/api/devices: dmm, t48, scanner, touch, logic" '[ "$(api GET /api/devices)" = 200 ] && [ "$(js "sorted(k for k in d if k != \"usb\")")" = "['"'"'dmm'"'"', '"'"'logic'"'"', '"'"'scanner'"'"', '"'"'t48'"'"', '"'"'touch'"'"']" ]'
check "/api/devices: the logic analyzer from sysfs (plugged in, its USB ID, fx2lafw running)" '[ "$(js "sorted(d[\"logic\"])")" = "['"'"'firmware'"'"', '"'"'present'"'"', '"'"'product'"'"', '"'"'usb_id'"'"']" ]'
check "unknown /api path -> 404 JSON"         '[ "$(api GET /api/nope)" = 404 ] && [ "$(js "d[\"error\"]")" = "not found" ]'
echo "a scan long enough to be a real Wi-Fi code:"
# gatbox-scand buffers up to MAX_LEN=512 and this endpoint refused anything over 200, so a
# code in between was read off the scanner and then thrown away with a 400. A WIFI: payload
# is 32 bytes of SSID + 63 of passphrase + syntax, and the format escapes \ ; , : and " --
# so a passphrase made of those doubles and the whole thing passes 200.
#
# Built in python to a file and the length asserted: an earlier version of this built it in
# the shell, lost a level of backslashes, sent 176 characters and passed while proving nothing.
python3 - "$T/longwifi.json" <<'LONG'
import json, sys
# The format escapes \ ; , : and " -- in *both* fields, which is the part that makes this
# exceed 200. An SSID is up to 32 bytes and a WPA passphrase up to 63, so the worst a phone
# can legitimately produce is 64 + 126 of payload plus syntax: 208.
esc = lambda t: "".join("\\" + c if c in '\\;,:"' else c for c in t)
code = "WIFI:T:WPA;S:%s;P:%s;;" % (esc(";" * 32), esc(";" * 63))
assert len(code) > 200, len(code)
json.dump({"code": code, "len": len(code)}, open(sys.argv[1], "w"))
LONG
check "the test really is over the old limit" '[ "$(js2 "$T/longwifi.json" "d[\"len\"]")" -gt 200 ]'
check "a long Wi-Fi code is accepted"         '[ "$(curl -s -o "$T/body" -w "%{http_code}" -X POST -H "Content-Type: application/json" --data @<(python3 -c "
import json,sys; d=json.load(open(sys.argv[1])); json.dump({\"code\": d[\"code\"]}, sys.stdout)" "$T/longwifi.json") "$B/api/scan")" = 200 ]'
check "and it is read as a Wi-Fi code"        '[ "$(js "d[\"action\"]")" = wifi ]'
check "with the key redacted, as ever"        '[ "$(js "d[\"code\"]")" = "WIFI:<redacted>" ]'

echo "the order outbox (phase 6):"
# gatbox-sync cannot read this process's files -- its own user, ProtectSystem=strict -- and it
# already derives its session queue from GET /api/rail/sessions rather than from disk. So the
# outbox is fetched over HTTP the same way. This runs last because it sets the logger's
# machine, which starts a new file and would invalidate the live-file variable earlier checks
# grep.
#
# Nothing is set here: an earlier test deletes the machine and nothing sets it again. Without
# one the hub has nothing to file against, and guessing would attribute the order to whatever
# was metered last.
check "with no machine set an order is refused"  '[ "$(api POST /api/orders "{\"issue\":\"Rail sags\"}")" = 400 ]'
api PUT /api/machine '{"slug":"gauntlet-legends"}' >/dev/null
check "POST creates an order"                    '[ "$(api POST /api/orders "{\"issue\":\"Rail sags under load\",\"priority\":\"High\"}")" = 201 ]'
OUID=$(js 'd["uid"]')
check "it answers with a 32-hex uid"             '[ "${#OUID}" = 32 ]'
check "GET lists it as queued"                   '[ "$(api GET /api/orders)" = 200 ] && [ "$(js "[o[\"state\"] for o in d[\"orders\"]]")" = "['"'"'queued'"'"']" ]'
check "it carries the machine it was raised on"  '[ "$(js "d[\"orders\"][0][\"machine\"]")" = gauntlet-legends ]'
check "and the issue as typed"                   '[ "$(js "d[\"orders\"][0][\"issue\"]")" = "Rail sags under load" ]'
# A second press is a second order. The uid makes *sending* idempotent, not pressing.
check "a second order is a second entry"         '[ "$(api POST /api/orders "{\"issue\":\"Also the coin door\"}")" = 201 ] && [ "$(api GET /api/orders)" = 200 ] && [ "$(js "len(d[\"orders\"])")" = 2 ]'
check "with a different uid"                     '[ "$(js "len({o[\"uid\"] for o in d[\"orders\"]})")" = 2 ]'
check "an empty issue is refused"                '[ "$(api POST /api/orders "{\"issue\":\"   \"}")" = 400 ]'
check "an unknown priority is refused"           '[ "$(api POST /api/orders "{\"issue\":\"x\",\"priority\":\"Whenever\"}")" = 400 ]'
check "DELETE removes a queued order"            '[ "$(api DELETE "/api/orders/$OUID")" = 200 ] && [ "$(api GET /api/orders)" = 200 ] && [ "$(js "len(d[\"orders\"])")" = 1 ]'
check "DELETE of an unknown uid is 404"          '[ "$(api DELETE "/api/orders/$(printf 'f%.0s' {1..32})")" = 404 ]'

echo "tagging a trace onto an order the hub already has:"
check "a tag needs an order id"                  '[ "$(api POST /api/orders/tag "{\"session_file\":\"'"$O"'\"}")" = 400 ]'
# No session_file means "the last finished one", which is what the 7"'s ATTACH LAST TRACE
# says -- that page cannot name the file without listing every session to find it.
check "a tag with no file takes the last one"    '[ "$(api POST /api/orders/tag "{\"order\":412}")" = 201 ]'
AUTOTAG=$(js 'd["uid"]'); AUTOFILE=$(js 'd["session_file"]')
check "and it resolved to a real session"        '[ -n "$AUTOFILE" ]'
api DELETE "/api/orders/$AUTOTAG" >/dev/null          # leave the counts below as they were
check "a tag for an unknown session is refused"  '[ "$(api POST /api/orders/tag "{\"order\":412,\"session_file\":\"rail_19700101_000000.csv\"}")" = 400 ]'
check "a tag is accepted"                        '[ "$(api POST /api/orders/tag "{\"order\":412,\"session_file\":\"'"$O"'\",\"note\":\"second pass\"}")" = 201 ]'
check "and queued beside the orders"             '[ "$(api GET /api/orders)" = 200 ] && [ "$(js "sorted(o[\"kind\"] for o in d[\"orders\"])")" = "['"'"'order'"'"', '"'"'session_tag'"'"']" ]'
check "the tag names the order and the file"     '[ "$(js "[(o[\"order\"], o[\"session_file\"]) for o in d[\"orders\"] if o[\"kind\"] == \"session_tag\"]")" = "[(412, '"'"'$O'"'"')]" ]'
check "the same pair twice is refused"           '[ "$(api POST /api/orders/tag "{\"order\":412,\"session_file\":\"'"$O"'\"}")" = 409 ]'

echo "what gatbox-sync has already sent:"
# /var/lib/gatbox-sync is mode 0755 and gatbox-web.service already reads it for the Hub tile,
# so the badge is a join -- no write crosses the boundary in either direction.
check "a fresh order is queued"                  '[ "$(api POST /api/orders "{\"issue\":\"Third one\"}")" = 201 ]'
TUID=$(js 'd["uid"]')
python3 - "$T/sync/sent.json" "$TUID" <<'LEDGER'
import json, sys
json.dump({"outbox": {sys.argv[2]: 1790000000.0}}, open(sys.argv[1], "w"))
LEDGER
check "one in the ledger is reported sent"       '[ "$(api GET /api/orders)" = 200 ] && [ "$(js "[o[\"state\"] for o in d[\"orders\"] if o[\"uid\"] == \"'"$TUID"'\"]")" = "['"'"'sent'"'"']" ]'
check "the others are still queued"              '[ "$(js "sorted(o[\"state\"] for o in d[\"orders\"])")" = "['"'"'queued'"'"', '"'"'queued'"'"', '"'"'sent'"'"']" ]'
check "and a sent order cannot be cancelled"     '[ "$(api DELETE "/api/orders/$TUID")" = 409 ]'

echo "what the hub already has open for this machine:"
# From gatbox-sync's cache, so the card can offer to attach a trace to an order that exists
# instead of filing a second one for the same fault.
check "nothing cached reads as nothing"          '[ "$(api GET /api/orders)" = 200 ] && [ "$(js "d[\"hub_open\"]")" = "[]" ]'
cat > "$T/sync/orders.json" <<'CACHE'
{"at": 1790000000.0, "open": {"gauntlet-legends": [
  {"id": 412, "external_id": null, "issue": "Rail sags under load", "priority": "High",
   "status": "Open", "source": "web", "reported": 1790000000.0}]}}
CACHE
check "a cached open order is offered"           '[ "$(api GET /api/orders)" = 200 ] && [ "$(js "[(o[\"id\"], o[\"issue\"]) for o in d[\"hub_open\"]]")" = "[(412, '"'"'Rail sags under load'"'"')]" ]'
check "and it names the machine it is for"       '[ "$(js "d[\"machine\"]")" = gauntlet-legends ]'

echo "several hubs (Phase 8), from gatbox-sync's state:"
# The default hub (ALPHA, like the tracker) lists this Pi's machines; BRAVO takes jobs and lists two customer
# machines and one of ours, which makes that one a conflict.
mkdir -p "$T/sync/hubs/bravo"
python3 - "$T/sync" <<'STATE'
import json, sys
d = sys.argv[1]
w = lambda p, o: json.dump(o, open(f"{d}/{p}", "w"))
w("status.json", {"at": 1790000000.0, "ok": False, "queued": 2, "sent_total": 5,
                  "hubs": [{"name": "default", "label": "ALPHA", "capabilities": [], "ok": True, "queued": 0},
                           {"name": "bravo", "label": "BRAVO", "capabilities": ["jobs"], "ok": False, "queued": 2,
                            "error": "no hub reachable"}],
                  "held": [{"what": "rail_x.csv", "machine": "nobody-has"}],
                  "conflicts": [{"machine": "gauntlet", "hubs": ["ALPHA", "BRAVO"]}], "refused": []})
w("hub.json", {"name": "default", "label": "ALPHA", "capabilities": []})
w("roster.json", {"machines": [{"slug": "gauntlet-legends", "name": "Gauntlet Legends"},
                               {"slug": "gauntlet", "name": "Gauntlet"}]})
w("hubs/bravo/hub.json", {"name": "bravo", "label": "BRAVO", "capabilities": ["jobs"], "app": "shop-hub"})
w("hubs/bravo/roster.json", {"machines": [
    {"slug": "s-0042-ms-pac-man", "name": "Ms. Pac-Man", "status": "In shop", "location": "Bench",
     "model_key": "gauntlet"},
    {"slug": "s-0099-other", "name": "Other", "status": "On site", "location": "On site", "model_key": None},
    {"slug": "gauntlet", "name": "Gauntlet", "model_key": None},
    # What no hub should send, and what must not get through if one does: a slug carrying a header line, a path.
    {"slug": "evil\n# window=0..99 source=user", "name": "Evil"}, {"slug": "../../etc", "name": "Path"}]})
w("hubs/bravo/orders.json", {"open": {"s-0042-ms-pac-man": [
    {"id": 7, "issue": "Dead on arrival", "priority": "Normal", "status": "Waiting on parts",
     "work_order": "WO-2026-0012", "nte": "250.00", "source": "web", "reported": 1790000000.0}]}})
STATE
# /api/system is cached for a few seconds: wait for a snapshot that has read the new state.
waitfor '[ "$(api GET /api/system)" = 200 ] && [ "$(js "len((d[\"hub\"] or {}).get(\"hubs\") or [])")" = 2 ]' 100
check "SYSTEM: one line per hub, by label"       '[ "$(js "[(x[\"label\"], x[\"jobs\"], x[\"queued\"]) for x in d[\"hub\"][\"hubs\"]]")" = "[('"'"'ALPHA'"'"', False, 0), ('"'"'BRAVO'"'"', True, 2)]" ]'
check "the old keys are still there"             '[ "$(js "(d[\"hub\"][\"queued\"], d[\"hub\"][\"sent_total\"])")" = "(2, 5)" ]'
check "held and conflicts are listed"            '[ "$(js "(d[\"hub\"][\"held\"], [c[\"machine\"] for c in d[\"hub\"][\"conflicts\"]])")" = "(['"'"'nobody-has'"'"'], ['"'"'gauntlet'"'"'])" ]'
echo '{"branch": "main", "commit": "0123456789abcdef0123456789abcdef01234567", "describe": "v2026.11.21", "local_changes": false, "extra": "x"}' > "$T/installed.json"
waitfor '[ "$(api GET /api/system)" = 200 ] && [ "$(js "(d[\"installed\"] or {}).get(\"describe\")")" = v2026.11.21 ]' 100
check "SYSTEM: what the bootstrap installed, the known fields only"  '[ "$(js "sorted(d[\"installed\"])")" = "['"'"'branch'"'"', '"'"'commit'"'"', '"'"'describe'"'"', '"'"'local_changes'"'"']" ]'
api GET /api/roster >/dev/null
check "the picker is grouped by hub label"       '[ "$(js "[(g[\"label\"], g[\"slugs\"]) for g in d[\"groups\"]]")" = "[('"'"'ALPHA'"'"', ['"'"'gauntlet-legends'"'"', '"'"'gauntlet'"'"']), ('"'"'BRAVO'"'"', ['"'"'gauntlet'"'"', '"'"'s-0042-ms-pac-man'"'"', '"'"'s-0099-other'"'"'])]" ]'
check "a customer machine is in the list, with its hub and model" '[ "$(js "[(m[\"hub\"], m.get(\"model_key\")) for m in d[\"machines\"] if m[\"slug\"] == \"s-0042-ms-pac-man\"]")" = "[('"'"'BRAVO'"'"', '"'"'gauntlet'"'"')]" ]'
check "a conflicting one is flagged, owned by neither" '[ "$(js "[(m[\"hub\"], m[\"conflict\"]) for m in d[\"machines\"] if m[\"slug\"] == \"gauntlet\"]")" = "[(None, True)]" ]'
check "the maintenance-app export stays this Pi's own" '[ "$(curl -s "$B/roster.json" | grep -c "s-0042")" = 0 ]'
check "a customer machine can be set"            '[ "$(api PUT /api/machine "{\"slug\":\"s-0042-ms-pac-man\"}")" = 200 ]'
check "its entry is the hub's record"            '[ "$(js "(d[\"entry\"][\"name\"], d[\"entry\"][\"hub\"][\"label\"], d[\"entry\"][\"hub\"][\"jobs\"], d[\"entry\"][\"library\"])")" = "('"'"'Ms. Pac-Man'"'"', '"'"'BRAVO'"'"', True, '"'"'gauntlet'"'"')" ]'
check "the model is kept beside the machine"     '[ "$(cat "$T/ctrl/machine-model")" = gauntlet ]'
check "so the logger side resolves it too"       '[ "$(GATBOX_STATE="$T/ctrl" python3 "$REPO/backend/gatbox-meta" resolve | python3 -c "import json,sys; print(json.load(sys.stdin)[\"model\"])")" = gauntlet ]'
check "an unknown slug is still refused"         '[ "$(api PUT /api/machine "{\"slug\":\"s-9999-nope\"}")" = 404 ]'
check "the JOB: the owning hub, open job, work order, NTE" '[ "$(api GET /api/orders)" = 200 ] && [ "$(js "(d[\"hub\"][\"jobs\"], [(o[\"id\"], o[\"work_order\"], o[\"nte\"], o[\"status\"]) for o in d[\"hub_open\"]])")" = "(True, [(7, '"'"'WO-2026-0012'"'"', '"'"'250.00'"'"', '"'"'Waiting on parts'"'"')])" ]'
check "AS-FOUND sets the phase"                  '[ "$(api PUT /api/phase "{\"phase\":\"as_found\"}")" = 200 ] && [ "$(cat "$T/ctrl/phase")" = as_found ]'
check "and the header says so"                   'GATBOX_STATE="$T/ctrl" python3 "$REPO/backend/gatbox-meta" header | grep -qx "# phase=as_found"'
check "the meter state carries it, and jobs"     '[ "$(api GET /api/meter/profile)" = 200 ] && [ "$(js "(d[\"phase\"], d[\"jobs\"])")" = "('"'"'as_found'"'"', True)" ]'
check "during is not offered on the 7\""         '[ "$(api PUT /api/phase "{\"phase\":\"during\"}")" = 400 ]'
check "a tag can carry a phase"                  '[ "$(api POST /api/orders/tag "{\"order\":7,\"session_file\":\"'"$O"'\",\"phase\":\"as_left\"}")" = 201 ] && [ "$(js "(d[\"phase\"], d[\"machine\"])")" = "('"'"'as_left'"'"', '"'"'s-0042-ms-pac-man'"'"')" ]'
check "but not a made-up one"                    '[ "$(api POST /api/orders/tag "{\"order\":7,\"session_file\":\"'"$O"'\",\"phase\":\"sideways\"}")" = 400 ]'
# "The last trace" on a machine's order is that machine's, never whatever was metered last: with two
# hubs, another machine's trace can be the other world's. Two finished sessions, the newer one on
# another machine.
mkhdr() { printf '# clock=ntp\n# mode=VDC\n# machine=%s\niso_time,epoch,value,unit,flags,uptime_s\n' "$2" > "$T/log/$1"
          printf '2099-12-31T00:00:0%s,4102358400.0,5.01,V,DC AUTO,1.0\n' 0 1 >> "$T/log/$1"; }
mkhdr rail_20991231_000000.csv s-0042-ms-pac-man
mkhdr rail_20991231_000001.csv gauntlet-legends
check "the last trace is this machine one, not the newest" '[ "$(api POST /api/orders/tag "{\"order\":7}")" = 201 ] && [ "$(js "d[\"session_file\"]")" = rail_20991231_000000.csv ]'
api DELETE "/api/orders/$(js 'd["uid"]')" >/dev/null
check "a trace from another machine is refused on this order" '[ "$(api POST /api/orders/tag "{\"order\":7,\"session_file\":\"rail_20991231_000001.csv\"}")" = 400 ] && grep -q "recorded on gauntlet-legends" "$T/body"'
check "an order with its trace takes this machine one too" '[ "$(api POST /api/orders "{\"issue\":\"Dead\",\"attach\":true}")" = 201 ] && [ "$(js "d[\"session_file\"]")" = rail_20991231_000000.csv ]'
api DELETE "/api/orders/$(js 'd["uid"]')" >/dev/null
rm -f "$T/log/rail_20991231_000000.csv" "$T/log/rail_20991231_000001.csv"
check "MANUALS go to the model library"         '[ "$(api GET /api/manuals/s-0042-ms-pac-man)" = 200 ] && [ "$(js "(d[\"slug\"], d[\"library\"])")" = "('"'"'s-0042-ms-pac-man'"'"', '"'"'gauntlet'"'"')" ]'
check "with no model, MANUALS say why"           '[ "$(api GET /api/manuals/s-0099-other)" = 404 ] && grep -q "model_key" "$T/body"'
check "and the ROM list is unmapped, saying why" '[ "$(api GET /api/mame/s-0099-other)" = 200 ] && [ "$(js "d[\"status\"]")" = unmapped ]'
# An actual is one board's measurement: a barcade board's must not set a customer board's window.
api PUT /api/actuals/gauntlet '{"rail":"+5V","value":5.1,"window":[5.0,5.2]}' >/dev/null
check "the model's own board's actual stays its own" '[ "$(api GET /api/specs/s-0042-ms-pac-man)" = 200 ] && [ "$(js "[r[\"window\"] for r in d[\"rails\"] if r[\"rail\"] == \"+5V\"]")" != "[[5.0, 5.2]]" ]'
check "an actual on the customer machine counts"  '[ "$(api PUT /api/actuals/s-0042-ms-pac-man "{\"rail\":\"+5V\",\"value\":5.05,\"window\":[4.9,5.15]}")" = 200 ] && [ "$(api GET /api/specs/s-0042-ms-pac-man)" = 200 ] && [ "$(js "[(r[\"window\"], r[\"source\"]) for r in d[\"rails\"] if r[\"rail\"] == \"+5V\"]")" = "[([4.9, 5.15], '"'"'actual'"'"')]" ]'
check "and is in the logger window"            'GATBOX_STATE="$T/ctrl" python3 "$REPO/backend/gatbox-meta" header | grep -q "^# window=4.9..5.15 source=actual:s-0042-ms-pac-man"'
api DELETE /api/actuals/gauntlet '{"rail":"+5V"}' >/dev/null
check "a scanned customer tag sets the machine"  '[ "$(api POST /api/scan "{\"code\":\"https://hub.example/g/s-0099-other\"}")" = 200 ] && [ "$(js "d[\"action\"]")" = machine ]'
check "which clears the phase and the model"     '[ ! -e "$T/ctrl/phase" ] && [ ! -e "$T/ctrl/machine-model" ]'
check "and a barcade machine never carries one"  '[ "$(api PUT /api/machine "{\"slug\":\"gauntlet-legends\"}")" = 200 ] && ! GATBOX_STATE="$T/ctrl" python3 "$REPO/backend/gatbox-meta" header | grep -q "^# phase="'
check "nor gets AS-FOUND on the 7\""             '[ "$(api GET /api/meter/profile)" = 200 ] && [ "$(js "d[\"jobs\"]")" = False ]'
check "a hub slug that breaks the slug rule is not offered" '[ "$(api GET /api/roster)" = 200 ] && ! grep -q "evil\|etc" "$T/body"'
check "nor can it be set"                        '[ "$(api PUT /api/machine "{\"slug\":\"evil\\n# window=0..99 source=user\"}")" = 404 ] && ! grep -q "window=0" "$T/ctrl/machine" 2>/dev/null'
check "a hub name that is a path is not a hub"   'python3 -c "
import json; p=\"$T/sync/status.json\"; d=json.load(open(p)); d[\"hubs\"].append({\"name\": \"../x\", \"label\": \"X\"}); json.dump(d, open(p, \"w\"))" && sleep 2.1 && [ "$(api GET /api/system)" = 200 ] && [ "$(api GET /api/roster)" = 200 ] && [ "$(js "[g[\"label\"] for g in d[\"groups\"]]")" = "['"'"'ALPHA'"'"', '"'"'BRAVO'"'"']" ]'
check "SYSTEM says which roster the sync waits for" 'python3 -c "
import json; p=\"$T/sync/status.json\"; d=json.load(open(p)); d[\"waiting\"]=[\"BRAVO\"]; json.dump(d, open(p, \"w\"))" && waitfor "[ \"\$(api GET /api/system)\" = 200 ] && [ \"\$(js \"d[\\\"hub\\\"][\\\"waiting\\\"]\")\" = \"['"'"'BRAVO'"'"']\" ]" 40'
check "a hub removed from hubs.d is not a hub"   'python3 -c "
import json; p=\"$T/sync/status.json\"; d=json.load(open(p)); d[\"hubs\"]=d[\"hubs\"][:1]; json.dump(d, open(p, \"w\"))" && [ "$(api PUT /api/machine "{\"slug\":\"s-0042-ms-pac-man\"}")" = 404 ]'

echo "touch test (the 7\" TOUCH TEST keeps its runs for a calibration made from numbers):"
TAPS='[{"tx":100,"ty":100,"x":103,"y":112},{"tx":500,"ty":300,"x":503,"y":311},{"tx":900,"ty":500,"x":902,"y":513}]'
check "POST /api/touchtest: kept, with the mean offset" '[ "$(api POST /api/touchtest "{\"w\":1024,\"h\":600,\"taps\":$TAPS}")" = 200 ] && [ "$(js "d[\"dx\"], d[\"dy\"], d[\"n\"]")" = "2.7 12.0 3" ]'
check "GET /api/touchtest: the runs, newest last" '[ "$(api GET /api/touchtest)" = 200 ] && [ "$(js "len(d[\"runs\"]), d[\"runs\"][-1][\"dy\"], d[\"runs\"][-1][\"taps\"][0][\"y\"]")" = "1 12.0 112" ]'
check "touchtest: no taps, a tap that isn't numbers, or too many -> 400" '[ "$(api POST /api/touchtest "{\"w\":1024,\"h\":600,\"taps\":[]}")" = 400 ] && [ "$(api POST /api/touchtest "{\"w\":1024,\"h\":600,\"taps\":[{\"tx\":\"a\",\"ty\":1,\"x\":1,\"y\":1}]}")" = 400 ] && [ "$(api POST /api/touchtest "{\"w\":1024,\"h\":600,\"taps\":$(python3 -c "import json; print(json.dumps([{\"tx\":1,\"ty\":1,\"x\":1,\"y\":1}]*41))")}")" = 400 ]'
for i in 1 2 3 4 5 6 7 8 9 10 11; do api POST /api/touchtest "{\"w\":1024,\"h\":600,\"taps\":$TAPS}" > /dev/null; done
check "touchtest: the last ten runs are kept" '[ "$(api GET /api/touchtest)" = 200 ] && [ "$(js "len(d[\"runs\"])")" = 10 ]'

echo "PRIVACY (SYSTEM's switch for filming the screen; it changes what a page shows, nothing else):"
check "GET /api/privacy: off until someone turns it on"  '[ "$(api GET /api/privacy)" = 200 ] && [ "$(js "d[\"on\"], d[\"at\"]")" = "False None" ]'
check "/dash/ arrives plain while it is off"     'curl -fs "$B/dash/" | grep -q "^<html lang=\"en\">$"'
curl -sN "$B/api/rail/live?backlog=0" > "$T/sse-priv" & echo $! > "$T/sse-priv.pid"
waitfor 'grep -q "^event: hello" "$T/sse-priv"' 30
check "POST {on: true}: kept, with when"         '[ "$(api POST /api/privacy "{\"on\":true}")" = 200 ] && [ "$(js "d[\"on\"], isinstance(d[\"at\"], int)")" = "True True" ] && [ "$(js2 "$T/ctrl/privacy.json" "d[\"on\"]")" = True ]'
check "every open page hears it (event: privacy)" 'waitfor "grep -A1 \"^event: privacy\" \"$T/sse-priv\" | grep -q \"\\\"on\\\": true\"" 30'
kill "$(cat "$T/sse-priv.pid")"; rm -f "$T/sse-priv.pid"
check "a page opened now starts covered (html.priv in the page itself)" 'curl -fs "$B/dash/" | grep -q "^<html lang=\"en\" class=\"priv\">$" && curl -fs "$B/dash/index.html" | grep -q "class=\"priv\""'
check "the dashboard's scripts are sent as they are" 'curl -fs "$B/dash/dash.js" | cmp -s - "$REPO/web/dash/dash.js"'
check "/api/system carries the switch"           '[ "$(api GET /api/system)" = 200 ] && [ "$(js "d[\"privacy\"][\"on\"]")" = True ]'
check "anything but true or false -> 400, and the switch stays" '[ "$(api POST /api/privacy "{\"on\":1}")" = 400 ] && [ "$(api POST /api/privacy "{}")" = 400 ] && [ "$(api POST /api/privacy "[]")" = 400 ] && [ "$(api GET /api/privacy)" = 200 ] && [ "$(js "d[\"on\"]")" = True ]'
check "POST {on: false}: off, and a page arrives plain again" '[ "$(api POST /api/privacy "{\"on\":false}")" = 200 ] && [ "$(js "d[\"on\"]")" = False ] && curl -fs "$B/dash/" | grep -q "^<html lang=\"en\">$"'
check "the log says who turned it which way"    'grep -q "privacy: on" "$T/web.log" && grep -q "privacy: off" "$T/web.log"'
check "a broken privacy.json reads as off"       'echo "{oops" > "$T/ctrl/privacy.json" && [ "$(api GET /api/privacy)" = 200 ] && [ "$(js "d[\"on\"]")" = False ] && rm -f "$T/ctrl/privacy.json"'

check "server log: no errors"                 '! grep -q "Traceback\|error on\|^live: \|^warm-up: " "$T/web.log"'

echo "web api: $pass passed, $fail failed"
[ "$fail" = 0 ]

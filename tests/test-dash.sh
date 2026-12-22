#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# The M5 dashboard in headless Chromium over the replay harness: tests/test-dash.py (states, DOM checks, 1024x600
# screenshots), then the LOGIC tab on the laptop tool (tests/test-logic-desk.py). Screenshots are kept in $1 when
# given (look at them), else thrown away.
#   bash tests/test-dash.sh [SCREENSHOT_DIR]
set -u
here="$(dirname "$0")"
rc=0
python3 "$here/test-dash.py" "$@" || rc=1
python3 "$here/test-logic-desk.py" "$@" || rc=1
exit $rc

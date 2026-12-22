#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# The LOGIC tab (docs/plans/2026-12-07-logic.md): gatboxlib/logic.py on the fixtures in tests/fixtures/logic/,
# the capture job against tests/fake-sigrok-cli, and gatbox-web's API over both. No analyzer needed.
#   bash tests/test-logic.sh
set -u
cd "$(dirname "$0")/.." || exit 1
rc=0
echo "gatboxlib/logic.py:"
python3 -m unittest tests/test_logic.py || rc=1
echo "the capture job (tools/gatbox-logic):"
python3 tests/test-logic.py || rc=1
echo "gatbox-web's LOGIC API:"
python3 tests/test-logic-web.py || rc=1
echo "the laptop tool (tools/gatbox-logic-desk) against gatbox-web and the tab:"
python3 tests/test-logic-desk.py --drift-only || rc=1
exit $rc

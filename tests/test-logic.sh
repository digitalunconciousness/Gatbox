#!/usr/bin/env bash
# The LOGIC tab (docs/plans/2026-12-07-logic.md): gatboxlib/logic.py on the fixtures in tests/fixtures/logic/,
# and the capture job against tests/fake-sigrok-cli once it exists. No analyzer needed.
#   bash tests/test-logic.sh
set -u
cd "$(dirname "$0")/.." || exit 1
rc=0
echo "gatboxlib/logic.py:"
python3 -m unittest tests/test_logic.py || rc=1
if [ -f tests/test-logic.py ]; then
    echo "the capture job (tools/gatbox-logic):"
    python3 tests/test-logic.py || rc=1
fi
exit $rc

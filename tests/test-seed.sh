#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# The library's seed and imports (backend/gatboxlib/seed.py, tools/gatbox-library): tests/test-seed.py.
#   bash tests/test-seed.sh
exec python3 "$(dirname "$0")/test-seed.py" "$@"

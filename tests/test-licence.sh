#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# The licence: LICENSE, NOTICE, the source headers and the credit in the UI (tests/test-licence.py).
#   bash tests/test-licence.sh
exec python3 "$(dirname "$0")/test-licence.py" "$@"

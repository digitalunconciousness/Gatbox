#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# Manuals and the spec sheet: tests/test-manuals.py (gatbox-manuals fetch, pages, search, uploads, CONFIRM, actuals).
#   bash tests/test-manuals.sh
exec python3 "$(dirname "$0")/test-manuals.py" "$@"

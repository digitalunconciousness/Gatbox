#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# Each machine's ROM chips from MAME: tests/test-mame.py (gatbox-mame-roms, /api/mame/<slug>, the real SegaSonic set).
#   bash tests/test-mame.sh
exec python3 "$(dirname "$0")/test-mame.py" "$@"

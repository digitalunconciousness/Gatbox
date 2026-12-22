#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# The image integrity sweep (gatbox-disk-sweep): tests/test-disk-sweep.py, the real tool over a fake image store and the fake chdman.
#   bash tests/test-disk-sweep.sh
exec python3 "$(dirname "$0")/test-disk-sweep.py" "$@"

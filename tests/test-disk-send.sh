#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# gatbox-disk-send: the store's disk images to the archive over the home network only (tests/test-disk-send.py).
#   bash tests/test-disk-send.sh
exec python3 "$(dirname "$0")/test-disk-send.py" "$@"

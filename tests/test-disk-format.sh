#!/usr/bin/env bash
# Copyright Greybard Diagnostic and Design. AGPL-3.0 with an attribution term: see NOTICE.
# FORMAT (docs/plans/2026-11-16-restore-and-format.md): tests/test-disk-format.py, on plain files standing in for drives.
#   bash tests/test-disk-format.sh
exec python3 "$(dirname "$0")/test-disk-format.py" "$@"

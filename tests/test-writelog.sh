#!/usr/bin/env bash
# WRITES and RECORDS: the hardware-write log and every procedure's record (/api/writes, /api/record): tests/test-writelog.py,
# a real gatbox-web on a spare port over an invented burn log, dump archive, image store and rail session.
#   bash tests/test-writelog.sh
exec python3 "$(dirname "$0")/test-writelog.py" "$@"

#!/usr/bin/env bash
# REFERENCES, the test-fixture library: tests/test-disk-refs.py, gatbox-disk reference and refcheck over the fake drives and fake chdman.
#   bash tests/test-disk-refs.sh
exec python3 "$(dirname "$0")/test-disk-refs.py" "$@"

#!/bin/sh
set -eu
# Docker Desktop may also list inactive tunnel interfaces.
for device in /sys/class/net/*; do
    if [ -f "$device/flags" ] && [ "$device" != /sys/class/net/lo ]; then
        test $(( $(cat "$device/flags") & 1 )) -eq 0 || exit 1
    fi
done
exec python /tests/verify.py

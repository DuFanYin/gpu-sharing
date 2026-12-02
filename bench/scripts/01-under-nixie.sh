#!/usr/bin/env bash
# The same server as 00, started through nixie run. There is only one application, so no swap-out happens.
set -euo pipefail
source "$(dirname "$0")/lib/common.sh"

start_daemon --device-limit "${DEVICE_LIMIT:-g:12g}"
WRAP="$nixie run -d 0" serve main 18001 --gpu-memory-utilization "${UTIL:-0.08}"
ask main 18001
engine_stats main
"$nixie" status > "$OUT/status.txt" 2>&1 || true

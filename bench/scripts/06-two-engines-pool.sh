#!/usr/bin/env bash
# Two vLLM engines that together exceed the global memory pool our fork adds (--pool), so Nixie must swap one out to serve the other. Requests alternate A, B.
set -euo pipefail
source "$(dirname "$0")/lib/common.sh"

start_daemon --pool "${POOL:-8g}"
export WRAP="$nixie run -d 0"
serve A 18001 --kv-cache-memory-bytes "${KV_BYTES:-3g}" --gpu-memory-utilization "${UTIL:-0.06}"
"$nixie" status > "$OUT/status-after-A.txt" 2>&1 || true
serve B 18002 --kv-cache-memory-bytes "${KV_BYTES:-3g}" --gpu-memory-utilization "${UTIL:-0.06}"
"$nixie" status > "$OUT/status-after-B.txt" 2>&1 || true
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader > "$OUT/gpu-both.txt"

for _ in 1 2 3 4 5; do ask A 18001; ask B 18002; done
ask A 18001; ask A 18001; ask B 18002; ask B 18002
"$nixie" status > "$OUT/status-end.txt" 2>&1 || true
engine_stats A; engine_stats B

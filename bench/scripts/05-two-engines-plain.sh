#!/usr/bin/env bash
# Control for 02: the same two engines and the same request order, without Nixie, co-located by memory fraction.
set -euo pipefail
source "$(dirname "$0")/lib/common.sh"

serve A 18001 --kv-cache-memory-bytes "${KV_BYTES:-3g}" --gpu-memory-utilization "${UTIL:-0.06}"
serve B 18002 --kv-cache-memory-bytes "${KV_BYTES:-3g}" --gpu-memory-utilization "${UTIL:-0.06}"
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader > "$OUT/gpu-both.txt"

for _ in 1 2 3 4 5; do ask A 18001; ask B 18002; done
ask A 18001; ask A 18001; ask B 18002; ask B 18002
engine_stats A; engine_stats B

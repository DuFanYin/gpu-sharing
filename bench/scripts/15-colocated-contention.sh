#!/usr/bin/env bash
# How much two resident engines affect each other: B's request latency alone vs B's latency while A runs LOAD concurrent long generations.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
model_a=${MODEL_A:-Qwen/Qwen3-1.7B}
model_b=${MODEL_B:-Qwen/Qwen3-0.6B}
load=${LOAD:-16}
samples=${SAMPLES:-20}
args=(--kv-cache-memory-bytes "${KV_BYTES:-2g}" --gpu-memory-utilization "${UTIL:-0.15}")

model=$model_a serve A 18091 "${args[@]}" || exit 1
model=$model_b serve B 18092 "${args[@]}" || exit 1
model=$model_b ask B 18092 > /dev/null

measure() {  # label: latency of $samples back-to-back requests to B; print p50 / p90 / max
  local xs=()
  for _ in $(seq "$samples"); do xs+=("$(model=$model_b ask B 18092 | cut -f2 | cut -d' ' -f1)"); done
  printf '%s\n' "${xs[@]}" > "$OUT/b-$1.txt"
  python3 -I -c '
import sys, statistics as s
x = sorted(float(v) for v in open(sys.argv[1]))
print(f"{sys.argv[2]}: n={len(x)} p50={s.median(x):.3f} p90={x[int(len(x)*0.9)-1]:.3f} max={x[-1]:.3f} s")
' "$OUT/b-$1.txt" "$1"
}

measure alone
stop="$OUT/stop"
loaders=()
for w in $(seq "$load"); do
  ( while [ ! -e "$stop" ]; do
      curl -s --max-time 120 localhost:18091/v1/completions -H 'Content-Type: application/json' \
        -d "{\"model\":\"$model_a\",\"prompt\":\"Write a long essay about the sea.\",\"max_tokens\":512,\"temperature\":0.8}" > /dev/null
    done ) &
  loaders+=($!)
done
sleep 5
measure "A-under-${load}-way-load"
touch "$stop"; wait "${loaders[@]}"  # wait only for the load loops; wait with no arguments would also wait for the background engines
model=$model_a ask A 18091

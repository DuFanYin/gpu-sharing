#!/usr/bin/env bash
# Do several engines starting at once interfere with each other. N engines of the same model: START=together starts them at once, START=seq one after another.
# KV=bytes uses --kv-cache-memory-bytes (skips memory profiling); KV=util uses only --gpu-memory-utilization (profiles).
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
n=${N:-3}
start=${START:-together}
kvmode=${KV:-util}
util=${UTIL:-0.06}
args=(--gpu-memory-utilization "$util")
[ "$kvmode" = bytes ] && args+=(--kv-cache-memory-bytes "${KV_BYTES:-2g}")
echo "model=$model n=$n start=$start kv=$kvmode util=$util"

launch() {  # index: start one engine in the background, wait until ready, print the time taken
  local i=$1 port=$((18060 + $1)) t0
  t0=$(date +%s.%N)
  if serve "e$i" "$port" "${args[@]}" > "$OUT/serve-e$i.status" 2>&1; then
    printf 'e%s ready %.1f s\n' "$i" "$(echo "$(date +%s.%N) - $t0" | bc)"
  else
    printf 'e%s failed %.1f s\n' "$i" "$(echo "$(date +%s.%N) - $t0" | bc)"
  fi
}

if [ "$start" = together ]; then
  # each launch runs in a subshell, so its groups do not come back; clean up by port on exit
  for i in $(seq 0 $((n - 1))); do launch "$i" & done
  wait
else
  for i in $(seq 0 $((n - 1))); do launch "$i"; done
fi
for i in $(seq 0 $((n - 1))); do
  ask "e$i" $((18060 + i)) || true
  grep -E 'Available KV cache memory|GPU KV cache size|Free memory on device|ValueError|OutOfMemory|CUDA out of memory' "$OUT/serve-e$i.log" \
    | sed 's/^.*\] /    /' | cut -c1-200
done
nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader > "$OUT/gpu-all.txt"
# with a simultaneous start, groups live in the subshells; find the process groups by port here and clean them up
for i in $(seq 0 $((n - 1))); do
  pid=$(pgrep -f "vllm serve .*--port $((18060 + i))" | head -1)
  [ -n "$pid" ] && groups+=("$(ps -o pgid= -p "$pid" | tr -d ' ')")
done

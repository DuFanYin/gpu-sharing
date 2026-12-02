#!/usr/bin/env bash
# Take a CUDA checkpoint of the engine's GPU process from outside, to see if a sleeping engine can drop to 0 GPU memory.
# Compare: checkpoint while awake; sleep L1 first, then checkpoint. Restore after each and check that it still serves.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
port=18040
ckpt() { "$root/.venv/bin/python" -I "$(dirname "$0")/lib/cudackpt.py" "$@"; }
post() { curl -sf -X POST "localhost:$port$1" > /dev/null; }
gpu_pid() {  # the process in the group that actually holds the GPU
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid --format=csv,noheader | while read -r p; do
    case "$pids" in *" $p "*) echo "$p";; esac
  done | head -1
}

serve main "$port" --enable-sleep-mode --kv-cache-memory-bytes "${KV_BYTES:-2g}" \
  --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
g=${groups[-1]}
ask warmup "$port" > /dev/null
pid=$(gpu_pid "$g")
echo "engine gpu pid=$pid state=$(ckpt state "$pid") awake $(group_mib "$g") MiB"

for case in awake asleep; do
  echo "== $case"
  if [ "$case" = asleep ]; then post "/sleep?level=1&mode=wait"; sleep 1; echo "  after sleep L1 $(group_mib "$g") MiB"; fi
  t=$(ckpt suspend "$pid") || { echo "  suspend failed: $t"; continue; }
  sleep 1
  echo "  suspend ${t} s, state=$(ckpt state "$pid"), GPU memory $(group_mib "$g") MiB"
  t=$(ckpt resume "$pid") || { echo "  resume failed: $t"; continue; }
  echo "  resume ${t} s, state=$(ckpt state "$pid"), GPU memory $(group_mib "$g") MiB"
  if [ "$case" = asleep ]; then post /wake_up; echo "  after wake_up $(group_mib "$g") MiB"; fi
  echo "  request: $(ask "$case" "$port" | cut -f2-)"
done
engine_stats main

#!/usr/bin/env bash
# Can pooling models such as embedding models use sleep mode: memory awake / asleep, sleep and wake time, whether vectors after wake-up match those before sleep.
# Then test an external CUDA checkpoint while asleep. MODEL defaults to Qwen3-Embedding-0.6B.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
model=${MODEL:-Qwen/Qwen3-Embedding-0.6B}
port=18100
ckpt() { "$root/.venv/bin/python" -I "$(dirname "$0")/lib/cudackpt.py" "$@"; }
post() { curl -sf -X POST "localhost:$port$1" -H 'Content-Type: application/json' ${2:+-d "$2"} > /dev/null; }
now() { date +%s.%N; }
since() { printf '%.3f' "$(echo "$(now) - $1" | bc)"; }
embed() {  # print the vector's dimension, first 3 components and sha1
  curl -sf "localhost:$port/v1/embeddings" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"input\":[\"The lighthouse keeper watched the storm.\"]}" \
    | python3 -I -c '
import sys, json, hashlib
v = json.load(sys.stdin)["data"][0]["embedding"]
print(len(v), [round(x, 5) for x in v[:3]], hashlib.sha1(json.dumps(v).encode()).hexdigest()[:12])'
}
gpu_pid() {
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid --format=csv,noheader | while read -r p; do
    case "$pids" in *" $p "*) echo "$p";; esac
  done | head -1
}

serve main "$port" --enable-sleep-mode --gpu-memory-utilization "${UTIL:-0.05}" --max-model-len 4096 || exit 1
g=${groups[-1]}
base=$(embed) || { echo "embedding request failed"; exit 1; }
echo "model=$model awake $(group_mib "$g") MiB, baseline $base"
for level in 1 2; do
  t=$(now); post "/sleep?level=$level&mode=wait" || { echo "L$level sleep failed"; continue; }
  echo "== L$level: sleep $(since "$t") s, asleep $(group_mib "$g") MiB"
  t=$(now)
  if [ "$level" = 2 ]; then
    post "/wake_up?tags=weights" && post /collective_rpc '{"method":"reload_weights"}' && post "/wake_up?tags=kv_cache" || echo "  a step of the staged wake-up failed"
  else
    post /wake_up || echo "  wake_up failed"
  fi
  out=$(embed); echo "  wake $(since "$t") s, after wake $(group_mib "$g") MiB, vector $out $([ "$out" = "$base" ] && echo match || echo mismatch)"
done
pid=$(gpu_pid "$g")
post "/sleep?level=2&mode=wait"
echo "== L2 + checkpoint: suspend $(ckpt suspend "$pid") s, GPU memory $(group_mib "$g") MiB, RSS $(( $(ps -o rss= -p "$pid") / 1024 )) MiB"
t=$(now); ckpt resume "$pid" > /dev/null
post "/wake_up?tags=weights"; post /collective_rpc '{"method":"reload_weights"}'; post "/wake_up?tags=kv_cache"
out=$(embed); echo "  restore $(since "$t") s, vector $out $([ "$out" = "$base" ] && echo match || echo mismatch)"
engine_stats main

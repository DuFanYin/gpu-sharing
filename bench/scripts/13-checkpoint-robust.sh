#!/usr/bin/env bash
# Is repeated checkpointing stable, and what happens when a request arrives while the engine is parked.
# One engine cycles "park (sleep L2 + checkpoint) → restore" CYCLES times, checking each time that the output matches the baseline exactly;
# on even cycles, send a request while parked and restore 2 s later, to see if the request waits and completes correctly.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
port=18070
cycles=${CYCLES:-20}
level=${LEVEL:-2}
ckpt() { "$root/.venv/bin/python" -I "$(dirname "$0")/lib/cudackpt.py" "$@"; }
post() { curl -sf -X POST "localhost:$port$1" -H 'Content-Type: application/json' ${2:+-d "$2"} > /dev/null; }
now() { date +%s.%N; }
gpu_pid() {
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid --format=csv,noheader | while read -r p; do
    case "$pids" in *" $p "*) echo "$p";; esac
  done | head -1
}
complete() {  # generate 64 tokens, print the text
  curl -sf --max-time 120 "localhost:$port/v1/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"prompt\":\"Write a short story about a lighthouse keeper.\",\"max_tokens\":64,\"temperature\":0}" \
    | python3 -I -c 'import sys,json; print(json.load(sys.stdin)["choices"][0]["text"])'
}

serve main "$port" --enable-sleep-mode --kv-cache-memory-bytes "${KV_BYTES:-2g}" \
  --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
g=${groups[-1]}
base=$(complete)
pid=$(gpu_pid "$g")
echo "model=$model level=$level cycles=$cycles pid=$pid"
echo "cycle	park	restore	request_while_parked	output_match	memory(parked)"
ok=0
for c in $(seq "$cycles"); do
  t0=$(now)
  post "/sleep?level=$level&mode=wait"
  ckpt suspend "$pid" > /dev/null || { echo "$c suspend failed"; break; }
  park=$(echo "$(now) - $t0" | bc)
  parked_mib=$(group_mib "$g")
  inflight="-"
  if [ $((c % 2)) = 0 ]; then
    complete > "$OUT/inflight-$c.txt" 2>&1 & req=$!
    sleep 2
    kill -0 $req 2>/dev/null && inflight="waiting" || inflight="done"
  fi
  t1=$(now)
  ckpt resume "$pid" > /dev/null || { echo "$c resume failed"; break; }
  if [ "$level" = 2 ]; then  # wake weights, reload, then wake KV; otherwise queued requests run on invalid weights (see 14)
    post "/wake_up?tags=weights"; post /collective_rpc '{"method":"reload_weights"}'; post "/wake_up?tags=kv_cache"
  else
    post /wake_up
  fi
  unpark=$(echo "$(now) - $t1" | bc)
  if [ "$inflight" != "-" ]; then
    wait $req
    [ "$(cat "$OUT/inflight-$c.txt")" = "$base" ] && inflight="$inflight→match" || inflight="$inflight→mismatch"
  fi
  out=$(complete)
  same=no; [ "$out" = "$base" ] && { same=yes; ok=$((ok + 1)); }
  printf '%s\t%.3f\t%.3f\t%s\t%s\t%s\n' "$c" "$park" "$unpark" "$inflight" "$same" "$parked_mib"
done
echo "match $ok / $cycles"
engine_stats main

#!/usr/bin/env bash
# How long it takes an idle model to serve again: restart the process, sleep L1, sleep L2 (reload weights).
# Each method repeats REPEAT times; MODEL picks the model, KV_BYTES fixes the KV size.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1   # /sleep, /wake_up and /collective_rpc are only mounted in dev mode
port=18010
repeat=${REPEAT:-3}
kv=${KV_BYTES:-2g}
# Even with an absolute KV size, the startup check still requires free memory per --gpu-memory-utilization (default 0.92); on a shared GPU it must be lowered.
util=${UTIL:-0.15}
now() { date +%s.%N; }
since() { echo "$(now) - $1" | bc; }
post() { curl -sf -X POST "localhost:$port$1" -H 'Content-Type: application/json' ${2:+-d "$2"} > /dev/null; }
engine_mib() { group_mib "${groups[-1]}"; }
first_token() { ask "$1" "$port"; }

echo "model=$model kv=$kv util=$util repeat=$repeat"
echo "method	round	switch_s	first_request	output"

# 1. Restart: from launching the process to the first request returning.
for i in $(seq "$repeat"); do
  t0=$(now)
  serve restart-$i "$port" --kv-cache-memory-bytes "$kv" --gpu-memory-utilization "$util" || exit 1
  ready=$(since "$t0")
  printf 'restart\t%s\t%.2f\t%s\n' "$i" "$ready" "$(first_token restart)"
  kill -- -"${groups[-1]}"; wait "${groups[-1]}" 2>/dev/null; unset 'groups[-1]'
  sleep 2
done

# 2, 3. Sleep: the same engine with sleep mode on sleeps and wakes repeatedly.
serve sleepy "$port" --kv-cache-memory-bytes "$kv" --gpu-memory-utilization "$util" --enable-sleep-mode || exit 1
echo "awake_mib=$(engine_mib)"
first_token warmup > /dev/null
for level in 1 2; do
  for i in $(seq "$repeat"); do
    t0=$(now); post "/sleep?level=$level"; slept=$(since "$t0")
    sleep 1; asleep_mib=$(engine_mib)
    t0=$(now)
    post /wake_up
    if [ "$level" = 2 ]; then post /collective_rpc '{"method":"reload_weights"}'; fi
    woke=$(since "$t0")
    printf 'sleep-L%s\t%s\t%.2f\t%s\t(sleep took %.2f s, %s MiB while asleep)\n' \
      "$level" "$i" "$woke" "$(first_token L$level)" "$slept" "$asleep_mib"
  done
done
engine_stats sleepy

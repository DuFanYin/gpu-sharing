#!/usr/bin/env bash
# Manual arbitration: several engines with sleep mode on, only one awake at a time, requests rotate across models.
# MODELS space-separated; LEVEL sleep level (1/2); OFFLOAD_GRAPH=1 turns on cudagraph offload; ROUNDS number of rounds.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
read -ra models <<< "${MODELS:-Qwen/Qwen3-0.6B Qwen/Qwen3-1.7B}"
level=${LEVEL:-1}
rounds=${ROUNDS:-3}
extra=(--enable-sleep-mode --kv-cache-memory-bytes "${KV_BYTES:-2g}" --gpu-memory-utilization "${UTIL:-0.15}")
[ "${OFFLOAD_GRAPH:-0}" = 1 ] && extra+=(--sleep-mode-offload-cudagraph)
now() { date +%s.%N; }
post() { curl -sf -X POST "localhost:$1$2" -H 'Content-Type: application/json' ${3:+-d "$3"} > /dev/null; }
port_of() { echo $((18020 + $1)); }
sleep_engine() { post "$(port_of "$1")" "/sleep?level=$level"; }
wake_engine() {
  post "$(port_of "$1")" /wake_up
  [ "$level" = 2 ] && post "$(port_of "$1")" /collective_rpc '{"method":"reload_weights"}'
  return 0
}

echo "models=${models[*]} level=$level offload_graph=${OFFLOAD_GRAPH:-0} rounds=$rounds"
pg=()
for i in "${!models[@]}"; do
  model=${models[$i]} serve "e$i" "$(port_of "$i")" "${extra[@]}" || exit 1
  pg[$i]=${groups[-1]}
  model=${models[$i]} ask "e$i" "$(port_of "$i")" > /dev/null
  awake=$(group_mib "${pg[$i]}")
  sleep_engine "$i"; sleep 1
  echo "e$i ${models[$i]}: awake ${awake} MiB, asleep $(group_mib "${pg[$i]}") MiB"
done
echo "all asleep: $(for i in "${!models[@]}"; do printf 'e%s=%s ' "$i" "$(group_mib "${pg[$i]}")"; done)MiB"

echo "target	sleep(prev)	wake	request	output"
cur=-1
for _ in $(seq "$rounds"); do
  for i in "${!models[@]}"; do
    t0=$(now)
    [ "$cur" -ge 0 ] && sleep_engine "$cur"
    t1=$(now)
    wake_engine "$i"
    t2=$(now)
    out=$(model=${models[$i]} ask "e$i" "$(port_of "$i")")
    printf 'e%s\t%.3f\t%.3f\t%s\n' "$i" "$(echo "$t1 - $t0" | bc)" "$(echo "$t2 - $t1" | bc)" "$(cut -f2- <<< "$out")"
    cur=$i
  done
done
for i in "${!models[@]}"; do engine_stats "e$i"; done

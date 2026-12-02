#!/usr/bin/env bash
# When two engines must restore at once, how much faster parallel restore is than sequential. TIER=warm (sleep L1) or cold (sleep L2 + checkpoint).
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
# Parallel restore needs all models to fit while awake at the same time; the default set takes about 12 GB awake in total.
read -ra models <<< "${MODELS:-Qwen/Qwen3-0.6B Qwen/Qwen3-1.7B}"
tier=${TIER:-warm}
rounds=${ROUNDS:-3}
ckpt() { "$root/.venv/bin/python" -I "$(dirname "$0")/lib/cudackpt.py" "$@" > /dev/null; }
port_of() { echo $((18130 + $1)); }
post() { curl -sf -X POST "localhost:$(port_of "$1")$2" -H 'Content-Type: application/json' ${3:+-d "$3"} > /dev/null; }
now() { date +%s.%N; }
gpu_pid() {
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid --format=csv,noheader | while read -r p; do
    case "$pids" in *" $p "*) echo "$p";; esac
  done | head -1
}
park() {
  if [ "$tier" = cold ]; then post "$1" "/sleep?level=2&mode=wait"; ckpt suspend "${gp[$1]}"
  else post "$1" "/sleep?level=1&mode=wait"; fi
}
unpark() {
  if [ "$tier" = cold ]; then
    ckpt resume "${gp[$1]}"
    post "$1" "/wake_up?tags=weights"; post "$1" /collective_rpc '{"method":"reload_weights"}'; post "$1" "/wake_up?tags=kv_cache"
  else post "$1" /wake_up; fi
}
timed() { local t; t=$(now); "$@"; printf '%.3f' "$(echo "$(now) - $t" | bc)"; }

pg=(); gp=()
for i in "${!models[@]}"; do
  model=${models[$i]} serve "e$i" "$(port_of "$i")" --enable-sleep-mode \
    --kv-cache-memory-bytes "${KV_BYTES:-2g}" --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
  pg[$i]=${groups[-1]}; gp[$i]=$(gpu_pid "${pg[$i]}")
  model=${models[$i]} ask "e$i" "$(port_of "$i")" > /dev/null
  park "$i"
done
echo "models=${models[*]} tier=$tier"
echo "round	seq: e0	e1	total	parallel: total	e0	e1"
for r in $(seq "$rounds"); do
  a=$(timed unpark 0); b=$(timed unpark 1); seq_total=$(echo "$a + $b" | bc)
  park 0; park 1
  t=$(now)
  ( timed unpark 0 > "$OUT/p0" ) & w0=$!
  ( timed unpark 1 > "$OUT/p1" ) & w1=$!
  wait "$w0" "$w1"  # wait only for these two; wait with no arguments would also wait for the background engines
  par=$(printf '%.3f' "$(echo "$(now) - $t" | bc)")
  printf '%s\t\t%s\t%s\t%.3f\t\t%s\t%s\t%s\n' "$r" "$a" "$b" "$seq_total" "$par" "$(cat "$OUT/p0")" "$(cat "$OUT/p1")"
  for i in 0 1; do model=${models[$i]} ask "e$i" "$(port_of "$i")" | cut -f2- | sed "s/^/  e$i /"; done
  park 0; park 1
done
if [ "$tier" = cold ]; then for i in "${!models[@]}"; do unpark "$i"; done; fi

#!/usr/bin/env bash
# Cold parking for several engines: an unused engine goes to sleep L1, then CUDA checkpoint (0 GPU memory); as requests rotate, park the previous engine cold and restore the target.
# TIER=warm only sleeps, no checkpoint, as a control. LEVEL sleep level (at 2, reload weights after wake-up). MODELS space-separated; ROUNDS number of rounds.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
read -ra models <<< "${MODELS:-Qwen/Qwen3-0.6B Qwen/Qwen3-1.7B Qwen/Qwen3-4B}"
tier=${TIER:-cold}
rounds=${ROUNDS:-3}
level=${LEVEL:-1}
now() { date +%s.%N; }
ckpt() { "$root/.venv/bin/python" -I "$(dirname "$0")/lib/cudackpt.py" "$@" > /dev/null; }
port_of() { echo $((18050 + $1)); }
post() { curl -sf -X POST "localhost:$(port_of "$1")$2" > /dev/null; }
gpu_pid() {
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid --format=csv,noheader | while read -r p; do
    case "$pids" in *" $p "*) echo "$p";; esac
  done | head -1
}
rss_mib() { echo $(( $(ps -o rss= -p "$1") / 1024 )); }
park() { post "$1" "/sleep?level=$level&mode=wait"; [ "$tier" = cold ] && ckpt suspend "${gp[$1]}"; return 0; }
unpark() {
  [ "$tier" = cold ] && ckpt resume "${gp[$1]}"
  if [ "$level" = 2 ]; then  # wake weights, reload, then wake KV; otherwise queued requests run on invalid weights (see 14)
    post "$1" "/wake_up?tags=weights"
    curl -sf -X POST "localhost:$(port_of "$1")/collective_rpc" -H 'Content-Type: application/json' -d '{"method":"reload_weights"}' > /dev/null
    post "$1" "/wake_up?tags=kv_cache"
  else
    post "$1" /wake_up
  fi
}

echo "models=${models[*]} tier=$tier level=$level rounds=$rounds"
pg=(); gp=()
for i in "${!models[@]}"; do
  model=${models[$i]} serve "e$i" "$(port_of "$i")" --enable-sleep-mode \
    --kv-cache-memory-bytes "${KV_BYTES:-2g}" --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
  pg[$i]=${groups[-1]}
  model=${models[$i]} ask "e$i" "$(port_of "$i")" > /dev/null
  gp[$i]=$(gpu_pid "${pg[$i]}")
  awake=$(group_mib "${pg[$i]}"); rss0=$(rss_mib "${gp[$i]}")
  park "$i"; sleep 1
  echo "e$i ${models[$i]}: awake ${awake} MiB / RSS ${rss0} MiB → parked $(group_mib "${pg[$i]}") MiB / RSS $(rss_mib "${gp[$i]}") MiB"
done
echo "all parked: GPU memory $(for i in "${!models[@]}"; do printf 'e%s=%s ' "$i" "$(group_mib "${pg[$i]}")"; done)MiB"

echo "target	park_prev	restore_target	request	output"
cur=-1
for _ in $(seq "$rounds"); do
  for i in "${!models[@]}"; do
    t0=$(now); [ "$cur" -ge 0 ] && park "$cur"
    t1=$(now); unpark "$i"
    t2=$(now)
    out=$(model=${models[$i]} ask "e$i" "$(port_of "$i")")
    printf 'e%s\t%.3f\t%.3f\t%s\n' "$i" "$(echo "$t1 - $t0" | bc)" "$(echo "$t2 - $t1" | bc)" "$(cut -f2- <<< "$out")"
    cur=$i
  done
done
# restore before cleanup so the processes can exit normally
for i in "${!models[@]}"; do [ "$tier" = cold ] && [ "$i" != "$cur" ] && ckpt resume "${gp[$i]}"; done
for i in "${!models[@]}"; do engine_stats "e$i"; done

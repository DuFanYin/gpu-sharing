#!/usr/bin/env bash
# Co-location cost: the same set of engines with the same config; only placement changes. This measures co-location in
# space and time: all engines are busy at the same time.
#
#   ARM=solo    one engine on the whole machine; measure each in turn (baseline)
#   ARM=split   one GPU per engine (engine i on GPU i); start together, measure together
#   ARM=shared  all on GPU 0; start together, measure together; under MPS when MPS=1
#
# Symmetric measurement (split / shared): all engines start their measured load at the same time. When one finishes, a
# filler client (lib/filler.py), started in advance and waiting, takes over the same load at once (not counted) until all
# engines finish. So during each engine's whole measurement window, the other engines are working.
#
# Parameters:
#   MODELS          space-separated, default "Qwen/Qwen3-4B Qwen/Qwen3-1.7B"
#   KV_BYTES        absolute KV size per engine (default 8g); fixed, to rule out "smaller KV leads to smaller batches"
#   UTIL            used only for the free-memory check at startup (default 0.3)
#   MAX_SEQS        --max-num-seqs per engine (default 64)
#   MBT             --max-num-batched-tokens (unset by default; vLLM default)
#   MEAS="IL OL CONC N"   load per engine: input length, output length, concurrency, request count (default "512 256 8 64")
#   MEAS_0 / MEAS_1 / …   load for engine i alone, overrides MEAS (e.g. prefill-heavy paired with decode-heavy)
#   EXTRA           extra args appended to every vllm serve
#   MPS=1           (shared only) run under MPS. Two further ways to divide the GPU:
#     MPS_PCT_0 / MPS_PCT_1 / …   CUDA_MPS_ACTIVE_THREAD_PERCENTAGE for engine i (a cap, not a reservation)
#     MPS_SM="12 10"              static SM partitions (daemon -S): engine i gets partition i alone, in chunks (8 SM on this machine)
#   TIMESLICE=1|2|3 (shared only) set the cross-process time slice of GPU 0 to SHORT / MEDIUM / LONG; reset to 0=DEFAULT on exit.
#                   Needs passwordless sudo for nvidia-smi compute-policy (allow just this one command in sudoers).
#   TS_0 / TS_1 / … engine i uses this cross-process time slice (µs). How: LD_PRELOAD lib/rmtrace.c into that engine to rewrite
#                   the SET_TIMESLICE that libcuda sends (default 2048) to this value; no privileges needed. Log rmtrace-e<i>.log.
#   SENTINEL=1      attach the GPU steal-time sentinel to every engine (lib/sentinel.cu, injected via lib/sentinel-py/sitecustomize.py);
#                   writes sentinel-e<i>-<pid>.txt, analyzed with bench/analysis/steal-24.py. SENTINEL_PERIOD_US / SENTINEL_WIN_US are passed through.
#   POWER_W         during the experiment, set the power cap of the GPUs in use to this value (W); restore the default on exit.
#                   Needs passwordless sudo for nvidia-smi -i <gpu> -pl <W> (allow just this one command in sudoers).
#   NSYS=1          wrap each engine in nsys and capture NSYS_DUR seconds (default 3) of CUDA timeline only after NSYS_DELAY
#                   seconds (default 20) of measurement (vLLM --profiler-config cuda + /start_profile, /stop_profile);
#                   report nsys-e<i>.nsys-rep, analyzed with bench/analysis/nsys-20.py. nsys adds overhead; we do not use throughput from these runs.
#
# Engines start one after another (starting at the same time on the same GPU makes memory profiling interfere; run 20261103-130827).
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
source "$(dirname "$0")/lib/coloc.sh"

arm=${ARM:?ARM=solo|split|shared}
read -r -a models <<< "${MODELS:-Qwen/Qwen3-4B Qwen/Qwen3-1.7B}"
serve_args=(--kv-cache-memory-bytes "${KV_BYTES:-8g}" --gpu-memory-utilization "${UTIL:-0.3}"
            --max-num-seqs "${MAX_SEQS:-64}" ${MBT:+--max-num-batched-tokens "$MBT"} ${EXTRA:-})
here=$(dirname "$0")

meas_of() {  # index → "IL OL CONC N"
  local v="MEAS_$1"
  echo "${!v:-${MEAS:-512 256 8 64}}"
}

nvidia-smi --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "other GPU processes are running; machine not clean"; nvidia-smi; exit 1; }

mpsc() { echo "$*" | nvidia-cuda-mps-control; }
timeslice() { sudo -n /usr/bin/nvidia-smi compute-policy -i 0 --set-timeslice "$1"; }
if [ -n "${TIMESLICE:-}" ]; then
  [ "$arm" = shared ] || { echo "TIMESLICE only applies to ARM=shared"; exit 2; }
  timeslice "$TIMESLICE" || { echo "failed to set time slice (sudo permission?)"; exit 1; }
  ts_set=1
fi
nvidia-smi compute-policy -l -i 0 | grep -i timeslice
mps_env=()   # extra env vars for engine i (MPS division)
if [ "${MPS:-0}" = 1 ]; then
  [ "$arm" = shared ] || { echo "MPS only applies to ARM=shared"; exit 2; }
  # Put the pipe directory on a short path: socket paths are capped at 108 bytes and the run directory is too long. Logs stay in the run directory.
  export CUDA_MPS_PIPE_DIRECTORY="${XDG_RUNTIME_DIR:-/tmp}/mps-$(basename "$OUT")" CUDA_MPS_LOG_DIRECTORY="$OUT/mps-log"
  mkdir -p "$CUDA_MPS_PIPE_DIRECTORY" "$CUDA_MPS_LOG_DIRECTORY"
  CUDA_VISIBLE_DEVICES=0 nvidia-cuda-mps-control -d ${MPS_SM:+-S} || { echo "MPS failed to start"; exit 1; }
  mps_on=1
  echo "MPS on (pipe $CUDA_MPS_PIPE_DIRECTORY${MPS_SM:+, static SM partitions $MPS_SM})"
  if [ -n "${MPS_SM:-}" ]; then
    uuid=$(nvidia-smi --query-gpu=uuid --format=csv,noheader -i 0)
    read -r -a chunks <<< "$MPS_SM"
    for i in "${!chunks[@]}"; do
      line=$(mpsc sm_partition add "$uuid" "${chunks[$i]}")
      part=$(sed -n 's/^Partition \(\S*\) created$/\1/p' <<< "$line")
      [ -n "$part" ] || { echo "failed to create MPS partition of ${chunks[$i]} chunks: $line"; exit 1; }
      mps_env[$i]="CUDA_MPS_SM_PARTITION=$part"
    done
    mpsc lspart
  fi
  for i in "${!models[@]}"; do
    v="MPS_PCT_$i"
    [ -n "${!v:-}" ] && mps_env[$i]="${mps_env[$i]:-} CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=${!v}"
  done
  for i in "${!models[@]}"; do echo "e$i MPS env: ${mps_env[$i]:-(default)}"; done
fi

for i in "${!models[@]}"; do  # per-engine time slice
  v="TS_$i"
  [ -n "${!v:-}" ] || continue
  [ -f "$OUT/rmtrace.so" ] || gcc -O2 -Wall -shared -fPIC -o "$OUT/rmtrace.so" "$here/lib/rmtrace.c" -ldl || exit 1
  mps_env[$i]="${mps_env[$i]:-} LD_PRELOAD=$OUT/rmtrace.so RMTRACE_TIMESLICE_US=${!v} RMTRACE_LOG=$OUT/rmtrace-e$i.log"
  echo "e$i time slice rewritten to ${!v} µs"
done

if [ "${SENTINEL:-0}" = 1 ]; then
  /usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -Xcompiler -fPIC -shared -o "$OUT/libsentinel.so" "$here/lib/sentinel.cu" -lpthread || exit 1
  for i in "${!models[@]}"; do
    mps_env[$i]="${mps_env[$i]:-} PYTHONPATH=$here/lib/sentinel-py SENTINEL_LIB=$OUT/libsentinel.so SENTINEL_OUT=$OUT/sentinel-e$i"
    mps_env[$i]+=" SENTINEL_PERIOD_US=${SENTINEL_PERIOD_US:-0} SENTINEL_WIN_US=${SENTINEL_WIN_US:-5000}"
  done
  echo "sentinel: period ${SENTINEL_PERIOD_US:-0} µs (0 = continuous), window ${SENTINEL_WIN_US:-5000} µs"
fi
if [ -n "${POWER_W:-}" ]; then
  pgpus=0; [ "$arm" = split ] && pgpus="0 1"
  for g in $pgpus; do
    sudo -n /usr/bin/nvidia-smi -i "$g" -pl "$POWER_W" || { echo "failed to set power cap (sudo permission?)"; exit 1; }
  done
  power_set=1
fi

gpu_of() { case $arm in split) echo "$1" ;; *) echo 0 ;; esac; }
port_of() { echo $((18100 + $1)); }

nsys_wrap() {  # index → nsys command to prepend to vllm serve (when NSYS=1)
  [ "${NSYS:-0}" = 1 ] || return 0
  echo "nsys profile -o $OUT/nsys-e$1 --trace=cuda --cuda-graph-trace=node --sample=none --cpuctxsw=none" \
       "--capture-range=cudaProfilerApi --capture-range-end=stop"
}
[ "${NSYS:-0}" = 1 ] && serve_args+=(--profiler-config '{"profiler":"cuda"}')

start_engine() {  # index
  local i=$1 g il ol conc n; g=$(gpu_of "$i")
  read -r il ol conc n <<< "$(meas_of "$i")"
  WRAP="env CUDA_VISIBLE_DEVICES=$g ${mps_env[$i]:-} $(nsys_wrap "$i")" model=${models[$i]} \
    serve "e$i" "$(port_of "$i")" "${serve_args[@]}" || exit 1
  engine_stats "e$i"
  echo "e$i ${models[$i]} on GPU $g: $(nvidia-smi --query-gpu=memory.used --format=csv,noheader -i "$g") · load $il/$ol conc $conc n $n"
  # warm-up: keep first-pass compilation / allocation outside CUDA graphs out of the measurement
  bench "${models[$i]}" "$(port_of "$i")" "warmup-e$i" "$il" "$ol" "$conc" "$conc" || true
}

summarize() { python3 -I "$here/lib/summary.py" "$OUT/bench-e$1.json" "e$1 ${models[$1]}"; }

measure_one() {  # index: only this engine is running (solo)
  local i=$1 il ol conc n
  read -r il ol conc n <<< "$(meas_of "$i")"
  mark "begin e$i"
  bench "${models[$i]}" "$(port_of "$i")" "e$i" "$il" "$ol" "$conc" "$n"
  mark "end e$i"
  summarize "$i"
}

measure_all() {  # measure all engines at once; when an engine finishes, its filler client takes over the same load until all finish
  local i pids=() fillers=()
  rm -f "$OUT/stop-all" "$OUT"/done-e*
  # Start the filler clients first and keep them waiting (startup cost is paid before measurement); each goes when done-e<i> appears. See lib/filler.py.
  for i in "${!models[@]}"; do
    read -r il ol conc _ <<< "$(meas_of "$i")"
    "$(dirname "$vllm")/python" -I "$here/lib/filler.py" --port "$(port_of "$i")" --model "${models[$i]}" \
      --input-len "$il" --output-len "$ol" --concurrency "$conc" \
      --go "$OUT/done-e$i" --stop "$OUT/stop-all" > "$OUT/filler-e$i.log" 2>&1 &
    fillers+=($!)
  done
  for i in "${!models[@]}"; do
    for _ in $(seq 300); do grep -q '^ready' "$OUT/filler-e$i.log" 2>/dev/null && break; sleep 0.2; done
    grep -q '^ready' "$OUT/filler-e$i.log" || { echo "filler client e$i not ready within 60 s"; cat "$OUT/filler-e$i.log"; exit 1; }
  done
  mark "begin all"
  for i in "${!models[@]}"; do
    (
      read -r il ol conc n <<< "$(meas_of "$i")"
      bench "${models[$i]}" "$(port_of "$i")" "e$i" "$il" "$ol" "$conc" "$n"
      mark "end e$i"
      touch "$OUT/done-e$i"
    ) &
    pids+=($!)
  done
  if [ "${NSYS:-0}" = 1 ]; then  # capture a short timeline in steady state; all engines start and stop at almost the same time
    profile() {  # start|stop: send to all engines at once
      local c=() i
      for i in "${!models[@]}"; do curl -sf -X POST "localhost:$(port_of "$i")/$1_profile" & c+=($!); done
      wait "${c[@]}"
      mark "nsys $1"
    }
    sleep "${NSYS_DELAY:-20}"
    profile start
    sleep "${NSYS_DUR:-3}"
    profile stop
  fi
  wait "${pids[@]}"   # pids is non-empty (at least one engine)
  mark "end all"
  touch "$OUT/stop-all"
  wait "${fillers[@]}"
  for i in "${!models[@]}"; do summarize "$i"; grep -E '^(go|stop)' "$OUT/filler-e$i.log" | tr '\n' ' ' | sed "s/^/  filler e$i: /"; echo; done
}

start_samplers
# On exit, stop the samplers first: common.sh cleanup ends with a bare wait, which would wait forever while samplers live.
# Quit MPS only after all engines exit (quitting first leaves still-connected clients in an undefined state).
trap 'stop_samplers; cleanup; [ "${mps_on:-0}" = 1 ] && { mpsc quit; rm -rf "$CUDA_MPS_PIPE_DIRECTORY"; }
      [ "${ts_set:-0}" = 1 ] && { timeslice 0; nvidia-smi compute-policy -l -i 0 | grep -i timeslice; }
      [ "${power_set:-0}" = 1 ] && for g in $pgpus; do
        sudo -n /usr/bin/nvidia-smi -i "$g" -pl "$(nvidia-smi -i "$g" --query-gpu=power.default_limit --format=csv,noheader,nounits | cut -d. -f1)"; done' EXIT
if [ "$arm" = solo ]; then
  for i in "${!models[@]}"; do
    start_engine "$i"
    measure_one "$i"
    # wait only for the engines: a bare wait would also wait for the resident samplers and never return
    for g in "${groups[@]}"; do kill -- -"$g" 2>/dev/null; done
    [ ${#groups[@]} -gt 0 ] && wait "${groups[@]}" 2>/dev/null; groups=()
    sleep 5
  done
else
  for i in "${!models[@]}"; do start_engine "$i"; done
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader
  if [ "${mps_on:-0}" = 1 ]; then  # confirm both engines really are MPS clients
    srv=$(mpsc get_server_list | head -1)
    echo "MPS server $srv clients: $(mpsc get_client_list "$srv" | tr '\n' ' ')"
  fi
  measure_all
fi
stop_samplers

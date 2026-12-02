#!/usr/bin/env bash
# Validation of the GPU steal-time sentinel (lib/sentinel.cu), and the "pickup latency" across streams in one process (lib/pickup.cu). No vLLM.
#   - sentinel reading vs ground truth: block 0 of lib/spin.cu records, via globaltimer, every gap when it was switched off, giving the share of time off the GPU;
#   - sentinel cost: how much time the neighbor loses once an idle process carries the sentinel ("observer effect");
#   - pickup latency: while the process is on the GPU, how long until a new kernel on another idle stream starts (alone vs with a neighbor).
#
# Cell: name | seconds | processes (space-separated) | optional period=<µs> win=<µs> (sentinel args; default continuous mode, window 5000 µs)
#   S:<block>,<threads>[,<timeslice µs>]  spin with sentinel (process under test)
#   N:<block>,<threads>[,<timeslice µs>]  spin without sentinel (neighbor)
#   I                                     idle process: only creates a CUDA context and sleeps, with sentinel
#   P:<hi|lo>[,<stream A blocks>]         pickup: a long kernel holds stream A; stream B (high / normal priority) sends small kernels at random intervals
#   The time slice is rewritten with lib/rmtrace.c (no privileges needed).
#   CASES runs only these cells; GPU defaults to 0
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
gpu=${GPU:-0}
nvidia-smi -i "$gpu" --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "GPU $gpu not clean"; nvidia-smi; exit 1; }

table=(
  "solo            6 S:1,32"
  "p2              6 S:1,32 N:1,32"
  "p3              6 S:1,32 N:1,32 N:1,32"
  "p2-full         6 S:188,1024 N:188,1024"
  "selffull        6 S:188,1024"
  "p2-w2x8         6 S:1,32,2048 N:1,32,8192"
  "p2-w8x2         6 S:1,32,8192 N:1,32,2048"
  "idle-base       6 N:1,32"
  "idle-cont       6 N:1,32 I"
  "idle-sparse     6 N:1,32 I period=20000 win=200"
  "p2-sparse       6 S:1,32 N:1,32 period=20000 win=200"
  "pickup-solo-hi  6 P:hi"
  "pickup-solo-lo  6 P:lo"
  "pickup-p2-hi    6 P:hi N:1,32"
  "pickup-p2-lo    6 P:lo N:1,32"
  "pickup-p3-hi    6 P:hi N:1,32 N:1,32"
  "pickup-p2-ts1k  6 P:hi,1,1024 N:1,32,1024"
)
lib="$(dirname "$0")/lib"
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/spin" "$lib/spin.cu" || exit 1
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/pickup" "$lib/pickup.cu" || exit 1
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -Xcompiler -fPIC -shared -o "$OUT/libsentinel.so" "$lib/sentinel.cu" -lpthread || exit 1
gcc -O2 -Wall -shared -fPIC -o "$OUT/rmtrace.so" "$lib/rmtrace.c" -ldl || exit 1
cat > "$OUT/idle.cu" <<'EOF'
#include <cuda_runtime.h>
#include <unistd.h>
#include <cstdlib>
int main(int c, char **v) { cudaFree(0); usleep((useconds_t)(atof(v[1]) * 1e6)); return 0; }
EOF
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/idle" "$OUT/idle.cu" || exit 1

for row in "${table[@]}"; do
  read -r name secs rest <<<"$row"
  [ -n "${CASES:-}" ] && [[ " $CASES " != *" $name "* ]] && continue
  period=0; win=5000; words=()
  for w in $rest; do
    case $w in period=*) period=${w#period=} ;; win=*) win=${w#win=} ;; *) words+=("$w") ;; esac
  done
  echo "== $name: ${words[*]} (sentinel period $period µs, window $win µs) · $(date +%T)"
  d="$OUT/$name"; mkdir -p "$d"
  start=$(python3 -c "import time; print(f'{time.time() + 5:.3f}')")
  pids=(); i=0
  for w in "${words[@]}"; do
    role=${w%%:*}; IFS=, read -ra a <<<"${w#*:}"
    envs=(CUDA_VISIBLE_DEVICES=$gpu); pre=()
    ts=; [ "$role" = P ] && ts=${a[2]:-} || ts=${a[2]:-}
    [ -n "$ts" ] && { pre+=("$OUT/rmtrace.so"); envs+=(RMTRACE_TIMESLICE_US=$ts RMTRACE_LOG=$d/rmtrace-p$i.log); }
    if [ "$role" = S ] || [ "$role" = I ]; then
      pre+=("$OUT/libsentinel.so")
      envs+=(SENTINEL_AUTOSTART=1 SENTINEL_OUT=$d/sentinel-p$i SENTINEL_PERIOD_US=$period SENTINEL_WIN_US=$win)
    fi
    [ ${#pre[@]} -gt 0 ] && envs+=(LD_PRELOAD=$(IFS=:; echo "${pre[*]}"))
    case $role in
      I) env "${envs[@]}" "$OUT/idle" "$(python3 -c "print($secs + 7)")" ;;
      P) env "${envs[@]}" "$OUT/pickup" "$d/pickup-p$i.txt" "$secs" "${a[0]}" "$start" "${a[1]:-1}" ;;
      *) env "${envs[@]}" "$OUT/spin" "$d/p$i.txt" "$secs" "${a[0]}" "${a[1]}" 0 "$start" ;;
    esac > "$d/stdout-p$i.txt" 2>&1 &
    pids+=($!); echo "p$i $w" >> "$d/procs.txt"; i=$((i + 1))
  done
  code=0; for p in "${pids[@]}"; do wait "$p" || code=1; done
  [ $code = 0 ] || { echo "$name had a process fail"; tail "$d"/stdout-p*.txt; exit 1; }
  sleep 2
done

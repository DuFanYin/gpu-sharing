#!/usr/bin/env bash
# Time-slice microbenchmark (GPU 0): no vLLM. lib/spin.cu keeps several processes on the GPU at once, and we read the GPU global timer to measure
# how long each process stays on the GPU at a stretch (the time slice) and how long the whole GPU sits empty at a switch (switch overhead);
# lib/rmtrace.c (LD_PRELOAD) also records the time slice libcuda sets for its own TSG, and can rewrite it.
#
#   CASES  cells to run (default all, see the table below), space-separated
#   SECS   seconds per cell (default 5)
# Cell: name, process count, block count, threads per block, short kernel µs (0 = long kernel), compute-policy level, rewritten time slice µs per process (comma-separated, - = unchanged)
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
nvidia-smi --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "other GPU processes are running; machine not clean"; nvidia-smi; exit 1; }

table=(
  "solo         1   1  32  0 0 -"
  "p2           2   1  32  0 0 -"
  "p2-full      2 188 1024 0 0 -"
  "p3           3   1  32  0 0 -"
  "p2-short20   2 188 256 20 0 -"
  "p2-pol3      2   1  32  0 3 -"
  "p2-ts1024    2   1  32  0 0 1024,1024"
  "p2-ts4096    2   1  32  0 0 4096,4096"
  "p2-ts8192    2   1  32  0 0 8192,8192"
  "p2-ts8192-2048 2 1  32  0 0 8192,2048"
)
secs=${SECS:-5}
lib="$(dirname "$0")/lib"
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/spin" "$lib/spin.cu" || exit 1
gcc -O2 -Wall -shared -fPIC -o "$OUT/rmtrace.so" "$lib/rmtrace.c" -ldl || exit 1

timeslice() { sudo -n /usr/bin/nvidia-smi compute-policy -i 0 --set-timeslice "$1" >/dev/null; }
trap 'timeslice 0; nvidia-smi compute-policy -l -i 0 | grep -i timeslice' EXIT

for row in "${table[@]}"; do
  read -r name np nb nt kus pol ov <<<"$row"
  [ -n "${CASES:-}" ] && [[ " $CASES " != *" $name "* ]] && continue
  echo "== $name: processes $np, block $nb × $nt, short kernel ${kus} µs, policy $pol, rewrite $ov"
  timeslice "$pol" || { echo "failed to set compute-policy"; exit 1; }
  nvidia-smi compute-policy -l -i 0 | grep -i timeslice
  IFS=, read -ra ovs <<<"$ov"
  mkdir -p "$OUT/$name"
  start=$(python3 -c "import time; print(f'{time.time() + 4:.3f}')")  # leave 4 s to create contexts
  pids=()
  for i in $(seq 0 $((np - 1))); do
    o=${ovs[$i]:--}; [ "$o" = - ] && o=
    CUDA_VISIBLE_DEVICES=0 RMTRACE_LOG="$OUT/$name/rmtrace-p$i.log" RMTRACE_TIMESLICE_US=$o LD_PRELOAD="$OUT/rmtrace.so" \
      "$OUT/spin" "$OUT/$name/p$i.txt" "$secs" "$nb" "$nt" "$kus" "$start" &
    pids+=($!)
  done
  code=0; for p in "${pids[@]}"; do wait "$p" || code=1; done
  grep -h "0xa06c0103" "$OUT/$name"/rmtrace-p*.log
  [ $code = 0 ] || { echo "$name failed"; exit 1; }
  sleep 2
done

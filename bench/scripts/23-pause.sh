#!/usr/bin/env bash
# Probe for user-space pause / preemption / time-slice changes.
# No vLLM: lib/spin.cu (records when it is switched off, using the GPU global timer) and lib/pausecheck.cu (checks computed results);
# each process has LD_PRELOAD lib/rmctl.c, and commands (stop / cont / preempt / ts …) are written from outside into each process's named pipe at set times.
# Questions: can we pause; how fast does it take effect and how fast does it resume; does the neighbor get the whole GPU solo during the pause; are results correct;
# what happens with a long pause, or a kill during a pause; does a time-slice change take effect at once while running; do interleave / realtime need privileges.
#
#   CASES  cells to run (default all, see the table below), space-separated
#   GPU    which GPU to use (default 0)
# Cell: name | seconds | per process "program:args" (spin:block,threads,short kernel µs; check:long s,short s) | commands "proc@seconds:command" (seconds from the start time)
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
gpu=${GPU:-0}
busy() { nvidia-smi -i "$gpu" --query-compute-apps=pid --format=csv,noheader | grep -q .; }
busy && { echo "other processes on GPU $gpu; machine not clean"; nvidia-smi; exit 1; }

# Two runs on 2026-11-06 (020352, 023139): the "hang" was the rmctl control thread blocking in fgets and deadlocking at process exit (now uses read());
# stop / cont (GPFIFO_SCHEDULE) return success but have no effect; preempt works; a time-slice change while running takes effect at once.
# Third version: pause by "setting the time slice to the minimum / 0" (the XSched approach), keeping one stop cell as a control; every process still has a hard timeout.
table=(
  "solo-stop0      6  spin:1,32,0                 0@2:stop@0 0@3:cont@0"
  "solo-ts0        6  spin:1,32,0                 0@2:ts_0@0 0@3:ts_2048@0"
  "p2-ts0          6  spin:1,32,0 spin:1,32,0     0@2:ts_0@0 0@3:ts_2048@0"
  "p2-ts1          6  spin:1,32,0 spin:1,32,0     0@2:ts_1@0 0@3:ts_2048@0"
  "p2-ts0-pre      6  spin:1,32,0 spin:1,32,0     0@2:ts_0@0 0@2.001:preempt@0 0@3:ts_2048@0"
  "p2-full-ts0     6  spin:188,1024,0 spin:188,1024,0  0@2:ts_0@0 0@2.001:preempt@0 0@3:ts_2048@0"
  "p2-short-ts0    6  spin:188,256,20 spin:1,32,0 0@2:ts_0@0 0@2.001:preempt@0 0@3:ts_2048@0"
  "p2-ts-live      6  spin:1,32,0 spin:1,32,0     0@2:ts_8192@0 0@4:ts_2048@0"
  "p2-preempt      6  spin:1,32,0 spin:1,32,0     0@2:preempt@0 0@2.5:preempt@0 0@3:preempt@0 0@3.5:preempt@0"
  "check           9  check:3,4                   0@1.5:ts_0@0 0@1.501:preempt@0 0@2.5:ts_2048@0 0@5.5:ts_0@0 0@5.501:preempt@0 0@6.5:ts_2048@0"
  "p2-long-ts0     30 spin:1,32,0 spin:1,32,0     0@3:ts_0@0 0@3.001:preempt@0 0@23:ts_2048@0"
  "p2-kill-ts0     10 spin:1,32,0 spin:1,32,0     0@2:ts_0@0 0@2.001:preempt@0 0@4:kill"
  "perm            4  spin:1,32,0                 0@1:il_0@0 0@1.2:il_1@0 0@1.4:il_2@0 0@1.6:rt_1@0 0@1.8:rt_0@0"
)
lib="$(dirname "$0")/lib"
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/spin" "$lib/spin.cu" || exit 1
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/pausecheck" "$lib/pausecheck.cu" || exit 1
gcc -O2 -Wall -shared -fPIC -o "$OUT/rmctl.so" "$lib/rmctl.c" -ldl -lpthread || exit 1

# at the set time, write one line to the pipe; if the reader is gone (process exited), log it and do not block
send() {  # absolute_time pipe command
  python3 - "$@" <<'EOF'
import os, sys, time
t, fifo, cmd = float(sys.argv[1]), sys.argv[2], sys.argv[3]
time.sleep(max(0.0, t - time.time()))
try:
    fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
    os.write(fd, (cmd + "\n").encode()); os.close(fd)
except OSError as e:
    print(f"failed to send {cmd} to {fifo}: {e}", file=sys.stderr)
EOF
}

for row in "${table[@]}"; do
  read -r name secs rest <<<"$row"
  [ -n "${CASES:-}" ] && [[ " $CASES " != *" $name "* ]] && continue
  procs=(); cmds=()
  for w in $rest; do [[ $w == *@* ]] && cmds+=("$w") || procs+=("$w"); done
  echo "== $name: ${procs[*]} | ${cmds[*]} · $(date +%T)"
  d="$OUT/$name"; mkdir -p "$d"
  start=$(python3 -c "import time; print(f'{time.time() + 6:.3f}')")  # leave 6 s to create contexts and calibrate
  pids=()
  for i in "${!procs[@]}"; do
    prog=${procs[$i]%%:*}; IFS=, read -ra a <<<"${procs[$i]#*:}"
    mkfifo "$d/fifo-p$i"
    if [ "$prog" = spin ]; then argv=("$OUT/spin" "$d/p$i.txt" "$secs" "${a[0]}" "${a[1]}" "${a[2]}" "$start")
    else argv=("$OUT/pausecheck" "$d/check-p$i.txt" "$start" "${a[0]}" "${a[1]}"); fi
    CUDA_VISIBLE_DEVICES=$gpu RMCTL_FIFO="$d/fifo-p$i" RMCTL_LOG="$d/rmctl-p$i.log" LD_PRELOAD="$OUT/rmctl.so" \
      timeout -s KILL $((secs + 30)) "${argv[@]}" > "$d/stdout-p$i.txt" 2>&1 &
    pids+=($!)
  done
  senders=()
  for c in "${cmds[@]}"; do
    p=${c%%@*}; rest2=${c#*@}; at=${rest2%%:*}; cmd=${rest2#*:}; cmd=${cmd//_/ }
    t=$(python3 -c "print(f'{$start + $at:.3f}')")
    if [ "$cmd" = kill ]; then
      ( python3 -c "import time; time.sleep(max(0, $t - time.time()))"; kill -9 $(pgrep -P "${pids[$p]}") "${pids[$p]}";
        echo "kill -9 p$p at_ns $(date +%s%N)" >> "$d/events.log" ) &
    else
      send "$t" "$d/fifo-p$p" "$cmd" &
    fi
    senders+=($!)
  done
  code=0
  for i in "${!pids[@]}"; do
    wait "${pids[$i]}"; rc=$?
    [ $rc = 137 ] && [[ $name != *kill* ]] && echo "p$i hung, killed by the hard timeout after $((secs + 30)) s" >> "$d/events.log"
    echo "p$i exit=$rc" >> "$d/events.log"; [ $rc = 0 ] || code=1
  done
  wait "${senders[@]}" 2>/dev/null
  cat "$d/events.log"; grep -h '^verify' "$d"/check-p*.txt 2>/dev/null; grep -h '^cmd' "$d"/rmctl-p*.log | awk '{print "  "$0}' | head -20
  # after each cell: check no processes are left on the GPU, then run a 1 s spin to confirm the GPU still works
  sleep 1
  busy && { echo "processes still on the GPU after $name"; nvidia-smi; exit 1; }
  s2=$(python3 -c "import time; print(f'{time.time() + 2:.3f}')")
  CUDA_VISIBLE_DEVICES=$gpu timeout 60 "$OUT/spin" "$d/health.txt" 1 1 32 0 "$s2" || { echo "health check failed after $name"; exit 1; }
  [ $code = 0 ] || [[ $name == *kill* ]] || echo "$name had a process exit non-zero (see events.log)"
  sleep 2
done

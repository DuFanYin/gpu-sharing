#!/usr/bin/env bash
# Restore from the memory-saving cold tier (L2 + checkpoint) depends on the page cache: how long restore takes after the model files are evicted from it.
# Each round: park → (even rounds) evict this model's files from the page cache → restore. Only this model's own files are touched.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
port=18120
rounds=${ROUNDS:-4}
ckpt() { "$root/.venv/bin/python" -I "$(dirname "$0")/lib/cudackpt.py" "$@" > /dev/null; }
post() { curl -sf -X POST "localhost:$port$1" -H 'Content-Type: application/json' ${2:+-d "$2"} > /dev/null; }
now() { date +%s.%N; }
gpu_pid() {
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid --format=csv,noheader | while read -r p; do
    case "$pids" in *" $p "*) echo "$p";; esac
  done | head -1
}
snapshot="$HF_HOME/hub/models--${model//\//--}/snapshots"
drop_cache() {  # POSIX_FADV_DONTNEED on every file in the model snapshot (following symlinks); print the size covered (MiB)
  "$root/.venv/bin/python" -I - "$snapshot" <<'EOF'
import os, sys
total = 0
for d, _, files in os.walk(sys.argv[1]):
    for f in files:
        p = os.path.realpath(os.path.join(d, f))
        fd = os.open(p, os.O_RDONLY)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        total += os.fstat(fd).st_size
        os.close(fd)
print(total >> 20)
EOF
}

serve main "$port" --enable-sleep-mode --kv-cache-memory-bytes "${KV_BYTES:-2g}" \
  --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
g=${groups[-1]}
ask warmup "$port" > /dev/null
pid=$(gpu_pid "$g")
echo "model=$model snapshot files $(du -shL "$snapshot" | cut -f1)"
echo "round	page cache	restore	request"
for r in $(seq "$rounds"); do
  post "/sleep?level=2&mode=wait"; ckpt suspend "$pid"
  state=hot
  if [ $((r % 2)) = 0 ]; then mib=$(drop_cache); state="evicted ${mib} MiB"; fi
  sleep 1
  t=$(now)
  ckpt resume "$pid"
  post "/wake_up?tags=weights"; post /collective_rpc '{"method":"reload_weights"}'; post "/wake_up?tags=kv_cache"
  printf '%s\t%s\t%.3f\t%s\n' "$r" "$state" "$(echo "$(now) - $t" | bc)" "$(ask r$r "$port" | cut -f2-)"
done

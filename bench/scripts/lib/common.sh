# Shared by all experiment scripts. Set OUT before calling (tools/record provides it).
# record passes in ROOT: scripts run from a copy inside the run directory, so they cannot work out the repo root from their own location.
root=${ROOT:-$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)}
nixie=${NIXIE:-$root/third_party/nixie/target/release/nixie}   # build instructions are in third_party/nixie/README.md
vllm=${VLLM_BIN:-$root/.venv/bin/vllm}  # point VLLM_BIN at another vLLM install, e.g. an editable install of upstream main
model=${MODEL:-Qwen/Qwen3-0.6B}
export HF_HOME="$root/cache/hf"
# Without nvcc / ninja on PATH, the JIT build of the FlashInfer sampler fails (run 20261103-112323-00-baseline; CUDA 13.0 is installed in /usr/local/cuda, not on the default PATH).
export VLLM_USE_FLASHINFER_SAMPLER=0
: "${OUT:?run via tools/record}"

groups=()
# Each background process is started with setsid as its own process group, and the whole group is killed on exit: nixie run does not forward signals.
cleanup() {
  for g in "${groups[@]}"; do kill -- -"$g" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT

start_daemon() {  # extra arguments are passed to nixie daemon
  if pgrep -x nixie >/dev/null; then echo "a nixie daemon is already running"; exit 1; fi
  # A killed daemon does not clean up its sockets, and the leftovers make a new daemon fail to bind (see run 20261103-112853-02-two-engines-swap).
  rm -f /tmp/nixie.sock /tmp/nixie-ctl.sock
  setsid "$nixie" daemon --shmem 8g --hostmem 16g "$@" > "$OUT/daemon.log" 2>&1 &
  groups+=($!)
  for _ in $(seq 30); do [ -S /tmp/nixie-ctl.sock ] && [ -S /tmp/nixie.sock ] && return 0; sleep 1; done
  echo "daemon not ready"; exit 1
}

serve() {  # name port [vllm serve args...]; put a prefix command in WRAP
  local name=$1 port=$2; shift 2
  setsid ${WRAP:-} "$vllm" serve "$model" --port "$port" --max-model-len 4096 "$@" \
    > "$OUT/serve-$name.log" 2>&1 &
  local g=$!; groups+=($g)
  for _ in $(seq 600); do
    curl -sf "localhost:$port/health" >/dev/null && return 0
    kill -0 "$g" 2>/dev/null || { echo "$name exited"; tail -30 "$OUT/serve-$name.log"; return 1; }
    sleep 1
  done
  echo "$name not ready"; return 1
}

ask() {  # name port: print the name, the time taken, and the first 40 characters of the output
  local t0 t1 text
  t0=$(date +%s.%N)
  text=$(curl -sf --max-time 120 "localhost:$2/v1/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"prompt\":\"The capital of France is\",\"max_tokens\":32,\"temperature\":0}" \
    | python3 -I -c 'import sys,json; print(json.load(sys.stdin)["choices"][0]["text"])') || text="<request failed>"
  t1=$(date +%s.%N)
  printf '%s\t%.3f s\t%s\n' "$1" "$(echo "$t1 - $t0" | bc)" "${text:0:40}"
}

engine_stats() {  # name: pull the memory and init numbers out of the serve log
  grep -E 'Model loading took|Available KV cache|Graph capturing finished|init engine' "$OUT/serve-$1.log" \
    | sed "s/^.*\] /$1: /"
}

group_mib() {  # GPU memory used by process group $1 (including EngineCore), MiB
  local pids; pids=" $(ps -o pid= -g "$1" | tr -s ' \n' ' ') "
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits \
    | awk -F', ' -v p="$pids" 'index(p, " " $1 " ") {s += $2} END {print s + 0}'
}

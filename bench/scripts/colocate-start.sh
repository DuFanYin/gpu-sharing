#!/usr/bin/env bash
# Several vLLM instances (one container each) start on the same GPU on a given schedule, to see whether memory sizing counts a neighbor's memory as its own.
# Env:
#   INST="a:Qwen/Qwen3-4B:0.30:0 b:Qwen/Qwen3-0.6B:0.06:20"
#        each item name:model:gpu_memory_utilization:start time (seconds from t0; seq means start after the previous one is ready)
#   KV=ext|noext|bytes   ext = 0.34 default (extensible KV); noext = --no-enable-extensible-kv-cache;
#                        bytes = --kv-cache-memory-bytes $KV_BYTES (default 2g), util still passed (only for the startup check)
#   SLEEP="a:12"         put instance a into sleep level 1 at t0+12 s (it needs sleep mode; the script adds it)
#   SLEEP_REF=b          make the SLEEP time relative to instance b's start time (unset: relative to t0)
#   WAKE=1               after all other instances are ready, wake the sleeping instance and see if it gets its memory back
#   PATCH=<dir>          each vllm/**.py under the directory is mounted read-only into the image's vllm package (overriding the file of the same name)
#   IMAGE (default vllm/vllm-openai:v0.34.0)  GPU (default 0)
set -uo pipefail
: "${ROOT:?run via tools/record (it sets ROOT)}"
IMAGE=${IMAGE:-vllm/vllm-openai:v0.34.0}; GPU=${GPU:-0}; KV=${KV:-ext}; KV_BYTES=${KV_BYTES:-2g}
INST=${INST:?}; SLEEP=${SLEEP:-}; WAKE=${WAKE:-0}; SLEEP_REF=${SLEEP_REF:-}
CACHE=$ROOT/local/cache/vllm-$(echo "$IMAGE" | tr -c 'a-zA-Z0-9.\n' '_')
mkdir -p "$CACHE"
pmounts=()
if [ -n "${PATCH:-}" ]; then
  vpkg=/usr/local/lib/python3.12/dist-packages
  while read -r f; do pmounts+=(-v "$PATCH/$f:$vpkg/$f:ro"); done < <(cd "$PATCH" && find vllm -name '*.py' | sort)
  echo "patch: ${#pmounts[@]} args, $(cd "$PATCH" && find vllm -name '*.py' | sort | tr '\n' ' ')"
  ( cd "$PATCH" && find vllm -name '*.py' | sort | xargs sha256sum ) > "$OUT/patch-sha256.txt"
fi
sleeper=${SLEEP%%:*}; sleep_at=${SLEEP#*:}
echo "image=$IMAGE gpu=$GPU kv=$KV inst=[$INST] sleep=[$SLEEP] wake=$WAKE"
nvidia-smi --query-gpu=index,memory.used,memory.total --format=csv,noheader -i "$GPU"
[ "$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i "$GPU")" -lt 100 ] || { echo "GPU $GPU not empty"; exit 1; }

names=(); i=0
cleanup() { for n in "${names[@]}"; do docker rm -f "cs-$GPU-$n" >/dev/null 2>&1; done; }
trap cleanup EXIT

launch() {  # name model util port
  local n=$1 m=$2 u=$3 p=$4 args=(--gpu-memory-utilization "$u" --max-model-len 4096) env=()
  case $KV in noext) args+=(--no-enable-extensible-kv-cache);; bytes) args+=(--kv-cache-memory-bytes "$KV_BYTES");; esac
  [ "$n" = "$sleeper" ] && { args+=(--enable-sleep-mode); env+=(-e VLLM_SERVER_DEV_MODE=1); }
  docker run -d --name "cs-$GPU-$n" --gpus "\"device=$GPU\"" --ipc host -p "127.0.0.1:$p:8000" \
    -v "$ROOT/cache/hf":/root/.cache/huggingface -v "$CACHE":/root/.cache/vllm \
    -e HF_HUB_OFFLINE=1 "${env[@]}" "${pmounts[@]}" "$IMAGE" "$m" "${args[@]}" > /dev/null
  echo "$(date +%s.%N) launch $n" >> "$OUT/events.txt"
}
wait_ready() {  # name port: return 0 when ready, 1 if the container exits
  for _ in $(seq 1 300); do
    curl -sf -m 2 "localhost:$2/health" > /dev/null && { echo "$(date +%s.%N) ready $1" >> "$OUT/events.txt"; return 0; }
    [ "$(docker inspect -f '{{.State.Running}}' "cs-$GPU-$1" 2>/dev/null)" = true ] || { echo "$(date +%s.%N) exit $1" >> "$OUT/events.txt"; return 1; }
    sleep 1
  done; return 1
}

t0=$(date +%s.%N); echo "$t0 t0" > "$OUT/events.txt"
pids=()
for spec in $INST; do
  IFS=: read -r n m u at <<< "$spec"; p=$((18160 + GPU * 10 + i)); i=$((i + 1)); names+=("$n")
  echo "$n $m $u $at $p" >> "$OUT/instances.txt"
  if [ "$at" = seq ]; then
    wait "${pids[@]}" 2>/dev/null   # start after all earlier ones are ready (or failed)
    launch "$n" "$m" "$u" "$p"; wait_ready "$n" "$p" & pids+=($!)
  else
    ( sleep "$(echo "$t0 + $at - $(date +%s.%N)" | bc | sed 's/^-.*/0/')"; launch "$n" "$m" "$u" "$p"; wait_ready "$n" "$p" ) & pids+=($!)
  fi
done
if [ -n "$SLEEP" ]; then
  ( while ! grep -q "launch $sleeper" "$OUT/events.txt" 2>/dev/null; do sleep 0.2; done
    sp=$(awk -v n="$sleeper" '$1==n{print $5}' "$OUT/instances.txt")
    until curl -sf -m 2 "localhost:$sp/health" > /dev/null; do sleep 0.5; done  # wait for it to be ready first
    ref=$t0
    if [ -n "$SLEEP_REF" ]; then
      while ! grep -q "launch $SLEEP_REF" "$OUT/events.txt"; do sleep 0.1; done
      ref=$(awk -v n="$SLEEP_REF" '$2=="launch" && $3==n {print $1}' "$OUT/events.txt")
    fi
    sleep "$(echo "$ref + $sleep_at - $(date +%s.%N)" | bc | sed 's/^-.*/0/')"
    curl -sf -X POST "localhost:$sp/sleep?level=1" > /dev/null && echo "$(date +%s.%N) sleep $sleeper" >> "$OUT/events.txt"
  ) & spid=$!
fi
wait "${pids[@]}" 2>/dev/null
[ -n "$SLEEP" ] && wait "$spid"

snap() {  # label: GPU memory (MiB) of the processes in each instance's container
  nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits > "$OUT/apps.tmp"
  for n in "${names[@]}"; do
    hp=" $(docker top "cs-$GPU-$n" -eo pid 2>/dev/null | tail -n +2 | tr '\n' ' ') "
    echo "$1 $n $(awk -F', ' -v p="$hp" 'index(p, " " $1 " ") {s += $2} END {print s + 0}' "$OUT/apps.tmp")"
  done >> "$OUT/mem.txt"
  echo "$1 device $(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i "$GPU")" >> "$OUT/mem.txt"
}
snap ready
while read -r n m u at p; do  # send one request to each ready instance
  curl -sf -m 60 "localhost:$p/health" > /dev/null || continue
  [ "$n" = "$sleeper" ] && continue
  r=$(curl -sf -m 60 "localhost:$p/v1/completions" -H 'Content-Type: application/json' \
      -d "{\"model\":\"$m\",\"prompt\":\"The capital of France is\",\"max_tokens\":16,\"temperature\":0}" \
      | python3 -I -c 'import sys,json; print(json.load(sys.stdin)["choices"][0]["text"].strip()[:30])') || r="<failed>"
  echo "request $n: $r"
done < "$OUT/instances.txt"
if [ -n "$SLEEP" ] && [ "$WAKE" = 1 ]; then
  sp=$(awk -v n="$sleeper" '$1==n{print $5}' "$OUT/instances.txt")
  curl -s -m 120 -X POST "localhost:$sp/wake_up" -o "$OUT/wake.txt" -w '%{http_code}\n' > "$OUT/wake-code.txt"
  echo "$(date +%s.%N) wake $sleeper http=$(cat "$OUT/wake-code.txt")" >> "$OUT/events.txt"
  sleep 3
  r=$(curl -sf -m 60 "localhost:$sp/v1/completions" -H 'Content-Type: application/json' \
      -d "{\"model\":\"$(awk -v n="$sleeper" '$1==n{print $2}' "$OUT/instances.txt")\",\"prompt\":\"The capital of France is\",\"max_tokens\":16,\"temperature\":0}" \
      | python3 -I -c 'import sys,json; print(json.load(sys.stdin)["choices"][0]["text"].strip()[:30])') || r="<failed>"
  echo "request $sleeper after wake: $r"
  snap woken
fi
for n in "${names[@]}"; do docker logs -t "cs-$GPU-$n" > "$OUT/$n.log" 2>&1; done
total=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits -i "$GPU")
python3 -I "$(dirname "$0")/lib/colocate_start_summary.py" "$OUT" "$total" | tee "$OUT/summary.txt"
exit 0

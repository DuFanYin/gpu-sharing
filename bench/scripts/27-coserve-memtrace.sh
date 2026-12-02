#!/usr/bin/env bash
# Phase 4 E1b: an LLM (vLLM) and a diffusion model (vLLM-Omni) on the same GPU, with load in alternating phases; record the GPU memory over time of every process on both sides.
# The sampler is bench/scripts/lib/memtrace/sitecustomize.py (injected into every Python process: torch allocated / reserved / peak per period / vLLM KV block usage).
# Phases (GAP seconds between each): chat burst → image burst → both at once → chat burst.
# Env:
#   GPU default 2; LLM default Qwen/Qwen3.8-27B-FP8 (image vllm/vllm-openai:v0.33.0, LLM_UTIL default 0.45, LLM_ARGS extra args)
#   DIT default Qwen/Qwen-Image-2.1 (image omni-dev:v0.33.0, source <src>/vllm-omni; the diffusion stage has no memory budget by default)
#   CHAT_N default 16 (concurrency of each chat burst), CHAT_LONG default 40 (paragraphs repeated in the prompt), CHAT_MAX default 256
#   IMG_N default 2, IMG_SIZE default 1024x1024, IMG_STEPS default 20; GAP default 8
set -uo pipefail
: "${ROOT:?run via tools/record}" "${OUT:?}"
gpu=${GPU:-2}
LLM=${LLM:-Qwen/Qwen3.8-27B-FP8}; LLM_UTIL=${LLM_UTIL:-0.45}
DIT=${DIT:-Qwen/Qwen-Image-2.1}
CHAT_N=${CHAT_N:-16}; CHAT_LONG=${CHAT_LONG:-40}; CHAT_MAX=${CHAT_MAX:-256}
IMG_N=${IMG_N:-2}; IMG_SIZE=${IMG_SIZE:-1024x1024}; IMG_STEPS=${IMG_STEPS:-20}; GAP=${GAP:-8}
HF=$ROOT/cache/hf
MTLIB=$ROOT/bench/scripts/lib/memtrace
SRC=${SRC:?set SRC to a vllm-omni checkout}
PL=8981; PD=8982
nvidia-smi -i "$gpu" --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "GPU $gpu not clean"; exit 1; }
mkdir -p "$OUT/mt-llm" "$OUT/mt-dit"; chmod 777 "$OUT/mt-llm" "$OUT/mt-dit"
trap 'docker logs cs-llm > "$OUT/llm.log" 2>&1; docker logs cs-dit > "$OUT/dit.log" 2>&1; docker rm -f cs-llm cs-dit > /dev/null 2>&1' EXIT
trap 'exit 143' TERM INT
docker rm -f cs-llm cs-dit > /dev/null 2>&1
mt() { echo -v "$MTLIB":/memtrace-lib:ro -v "$OUT/$1":/memtrace -e PYTHONPATH=/memtrace-lib -e MEMTRACE_DIR=/memtrace; }
wait_up() {  # $1 port $2 name
  for _ in $(seq 1 360); do
    curl -sf -m 3 "http://127.0.0.1:$1/health" > /dev/null && return 0
    [ "$(docker inspect -f '{{.State.Running}}' "$2")" = true ] || { echo "$2 exited"; docker logs --tail 20 "$2"; return 1; }
    sleep 5
  done
  return 1
}
smi() { nvidia-smi -i "$gpu" --query-gpu=memory.used --format=csv,noheader,nounits; }
echo "gpu $gpu idle: $(smi) MiB"
# shellcheck disable=SC2046
docker run -d --name cs-llm --gpus "\"device=$gpu\"" --ipc host -p "127.0.0.1:$PL:8000" -e HF_HUB_OFFLINE=1 \
  -v "$HF":/root/.cache/huggingface $(mt mt-llm) vllm/vllm-openai:v0.33.0 \
  --model "$LLM" --served-model-name m --gpu-memory-utilization "$LLM_UTIL" --max-model-len 32768 ${LLM_ARGS:-} > /dev/null || exit 1
wait_up $PL cs-llm || exit 1
echo "llm up: $(smi) MiB"
# shellcheck disable=SC2046
docker run -d --name cs-dit --gpus "\"device=$gpu\"" --ipc host -p "127.0.0.1:$PD:8000" -e HF_HUB_OFFLINE=1 \
  -v "$HF":/root/.cache/huggingface -v "$SRC":/opt/vllm-omni:ro $(mt mt-dit) --entrypoint vllm omni-dev:v0.33.0 \
  serve "$DIT" --omni --port 8000 --served-model-name m > /dev/null || exit 1
wait_up $PD cs-dit || exit 1
echo "dit up: $(smi) MiB"
touch "$OUT/mt-llm/ready" "$OUT/mt-dit/ready"
( while :; do echo "$(date +%s.%N | cut -c1-14) $(smi)"; sleep 0.5; done ) > "$OUT/gpu-trace.txt" &
SMI=$!
CHAT=$(python3 -c "
import json; p='The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, gulls circling low over the harbor, a fishing boat returning early with its nets half empty, the bell buoy ringing faster as the tide turned. '
print(json.dumps({'model':'m','messages':[{'role':'user','content':p*$CHAT_LONG+'Summarize these notes.'}],'max_tokens':$CHAT_MAX,'ignore_eos':True}))")
IMG=$(python3 -c "import json;print(json.dumps({'model':'m','prompt':'a ceramic teapot on a wooden table, soft window light','size':'$IMG_SIZE','num_inference_steps':$IMG_STEPS,'seed':42,'n':1,'response_format':'b64_json'}))")
chat() { local pids=(); for _ in $(seq 1 "$CHAT_N"); do curl -s -o /dev/null -w '%{http_code}\n' -m 900 "http://127.0.0.1:$PL/v1/chat/completions" -H 'Content-Type: application/json' -d "$CHAT" >> "$OUT/codes-chat.txt" & pids+=($!); done; wait "${pids[@]}"; }
img() { local pids=(); for _ in $(seq 1 "$IMG_N"); do curl -s -o /dev/null -w '%{http_code}\n' -m 900 "http://127.0.0.1:$PD/v1/images/generations" -H 'Content-Type: application/json' -d "$IMG" >> "$OUT/codes-img.txt" & pids+=($!); done; wait "${pids[@]}"; }
phase() { echo "$(date +%s.%N | cut -c1-14) $1 $2" >> "$OUT/phases.txt"; }
for step in chat img both chat; do
  phase start "$step"; t0=$(date +%s.%N)
  case $step in chat) chat;; img) img;; both) chat & c=$!; img; wait $c;; esac
  phase end "$step"; echo "$step: $(python3 -c "print(round($(date +%s.%N)-$t0,1))") s, gpu $(smi) MiB"
  sleep "$GAP"
done
kill $SMI 2>/dev/null
echo "http codes: chat $(sort "$OUT/codes-chat.txt" | uniq -c | tr '\n' ' ') img $(sort "$OUT/codes-img.txt" | uniq -c | tr '\n' ' ')"
echo "gpu peak: $(sort -k2 -n "$OUT/gpu-trace.txt" | tail -1 | cut -d' ' -f2) MiB"
# merge samples from both sides (pids from the two containers can collide, so add a prefix)
mkdir -p "$OUT/memtrace"; for s in llm dit; do for f in "$OUT/mt-$s"/*.csv; do [ -f "$f" ] && cp "$f" "$OUT/memtrace/$s-$(basename "$f")"; done; done
cp -p "$OUT/mt-llm/ready" "$OUT/memtrace/ready"  # keep mtime: the summary uses it to cut "after ready"
python3 "$(dirname "$0")/lib/memtrace_summary.py" "$OUT/memtrace" "$OUT/phases.txt"

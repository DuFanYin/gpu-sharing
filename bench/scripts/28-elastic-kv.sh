#!/usr/bin/env bash
# Phase 4 E4: prototype of shrinking / growing vLLM's KV pool while running (lib/elastic_kv.py, monkeypatch only, no vLLM changes).
# Each cell: static shrink → grow (per-token output comparison, time taken, memory returned to the driver) + drain-style shrink while running (drain steps, output comparison).
# CHUNK=0 is the control: the original implementation maps a segment as a single handle, so the tail cannot be returned.
# Env: GPU default 3; IMAGE default vllm/vllm-openai:nightly (must include vllm#56492); MODEL default Qwen/Qwen3-4B; UTIL default 0.5;
#      CASES default "32:0.25 0:0.25 2:0.25 256:0.25" (CHUNK_MiB:keep_fraction)
set -uo pipefail
: "${ROOT:?run via tools/record}" "${OUT:?}"
gpu=${GPU:-3}; IMAGE=${IMAGE:-vllm/vllm-openai:nightly}; MODEL=${MODEL:-Qwen/Qwen3-4B}; UTIL=${UTIL:-0.5}
CASES=${CASES:-32:0.25 0:0.25 2:0.25 256:0.25}
lib="$(cd "$(dirname "$0")" && pwd)/lib"
nvidia-smi -i "$gpu" --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "GPU $gpu not clean"; exit 1; }
echo "image $IMAGE ($(docker image inspect -f '{{.Id}}' "$IMAGE" | cut -c1-19)) model $MODEL util $UTIL"
for c in $CASES; do
  ch=${c%%:*}; keep=${c#*:}
  echo "== chunk ${ch} MiB keep ${keep}"
  docker run --rm --gpus "\"device=$gpu\"" --ipc host -e HF_HUB_OFFLINE=1 -v "$ROOT/cache/hf":/root/.cache/huggingface \
    -e B_REQS="${B_REQS:-24}" ${ENVS:+$(for e in $ENVS; do printf -- "-e %s " "$e"; done)} ${B_KEEP:+-e B_KEEP=$B_KEEP} -v "$lib":/lib-r:ro --entrypoint python3 "$IMAGE" /lib-r/elastic_kv.py "$MODEL" "$UTIL" "$ch" "$keep" > "$OUT/case-$ch-$keep.log" 2>&1
  grep -E '^\{' "$OUT/case-$ch-$keep.log" || { echo "failed"; grep -E "Error|error" "$OUT/case-$ch-$keep.log" | tail -5; }
done

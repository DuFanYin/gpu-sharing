#!/usr/bin/env bash
# The reproduction in the vllm-omni preempt-reserve PR description, run as posted: Qwen3-Omni's three stages on one GPU (0.75 / 0.15 / 0.05,
# #9584's deploy); once serving, runs lib/pr_reserve_client.py in the container (48 and 64 concurrent, the same ≈7.4k-token prompt, 512 tokens, with audio).
# Run with tools/record. Environment: SRC (a vLLM-Omni checkout, mounted read-only; required), GPU (default 0), PORT (default 8971),
#   IMAGE default omni-dev:v0.33.0; MODEL default Qwen/Qwen3-Omni-30B-A3B-Instruct
set -uo pipefail
: "${ROOT:?run with tools/record (it sets ROOT)}" "${OUT:?}"
IMAGE=${IMAGE:-omni-dev:v0.33.0}; SRC=${SRC:?set SRC to a vLLM-Omni checkout}
MODEL=${MODEL:-Qwen/Qwen3-Omni-30B-A3B-Instruct}; HF_CACHE=${HF_CACHE:-$ROOT/cache/hf}
GPU=${GPU:-0}; PORT=${PORT:-8971}; NAME=pr-reserve-repro-$PORT
HERE=$(cd "$(dirname "$0")" && pwd)
cat > "$OUT/deploy.yaml" <<'YAML'
base_config: /opt/vllm-omni/vllm_omni/deploy/qwen3_omni_moe.yaml
connectors:
  connector_of_shared_memory:
    extra:
      code_predictor_fused_sampling: true
      codec_graph_batch_sizes: [2, 4]
YAML
cp "$HERE/lib/pr_reserve_client.py" "$OUT/client.py"
OVR='{"0":{"devices":"0","gpu_memory_utilization":0.75},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}'
echo "src: $SRC @ $(git -C "$SRC" rev-parse --short HEAD)$(git -C "$SRC" diff --quiet HEAD && [ -z "$(git -C "$SRC" status --porcelain)" ] || echo ' (dirty)')  gpu: $GPU  image: $IMAGE"
[ -z "$(git -C "$SRC" status --porcelain)" ] || { git -C "$SRC" status --porcelain; git -C "$SRC" diff HEAD | sha256sum | cut -c1-12 | sed 's/^/tracked diff sha: /'; }
echo "serve: vllm serve $MODEL --omni --port 8000 --served-model-name m --deploy-config deploy.yaml --stage-overrides '$OVR'"
docker rm -f "$NAME" > /dev/null 2>&1
trap 'docker logs "$NAME" > "$OUT/serve.log" 2>&1; docker rm -f "$NAME" > /dev/null 2>&1' EXIT
trap 'exit 143' TERM INT
docker run -d --name "$NAME" --gpus "\"device=$GPU\"" --ipc host -p "127.0.0.1:$PORT:8000" -e HF_HUB_OFFLINE=1 \
  -v "$HF_CACHE":/root/.cache/huggingface -v "$SRC":/opt/vllm-omni:ro -v "$OUT":/repro:ro --entrypoint vllm "$IMAGE" \
  serve "$MODEL" --omni --port 8000 --served-model-name m --deploy-config /repro/deploy.yaml --stage-overrides "$OVR" > /dev/null || exit 1
t0=$(date +%s)
for _ in $(seq 1 360); do
  curl -sf -m 3 "http://127.0.0.1:$PORT/health" > /dev/null && break
  [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = true ] || break
  sleep 5
done
curl -sf -m 3 "http://127.0.0.1:$PORT/health" > /dev/null || { echo "service failed to start"; docker logs "$NAME" 2>&1 | tail -20; exit 1; }
echo "ready in $(( $(date +%s) - t0 )) s"
docker exec "$NAME" python3 /repro/client.py
docker logs "$NAME" > "$OUT/serve.log" 2>&1
echo "== service log"
sed -E 's/\x1b\[[0-9;]*m//g' "$OUT/serve.log" | grep -cE "Preempting request" | sed 's/^/Preempting request lines: /'
sed -E 's/\x1b\[[0-9;]*m//g' "$OUT/serve.log" | grep -E "Preemption reserve" | sed -E 's/^.*\] //' | sort | uniq -c | cut -c1-220

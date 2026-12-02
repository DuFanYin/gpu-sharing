#!/usr/bin/env bash
# vllm-omni#10508 normal-load performance A/B (asked for in review on 11-26). In one service lifetime it runs
#   burst-A (the first round after start, the estimator has no history) → long (one long answer) → burst-B (same as A, no restart),
# recording each request's success or failure, end-to-end latency and audio seconds, and scraping /metrics every 0.5 s (running / waiting / KV use per stage).
# Run with tools/record. Environment:
#   SRC     a vLLM-Omni checkout (mounted read-only)
#   DEPLOY  constrained (all three stages on one GPU at 0.75/0.15/0.05, #9584's deploy) or ample (upstream's default two GPUs: the Thinker on one, Talker + Code2Wav on the other)
#   GPUS    one for constrained (e.g. 2), two for ample (e.g. 2,3)
#   TALKER_BLOCKS  optional: on the one-GPU deploy, fix the Talker's (stage 1) KV to this many blocks (num_gpu_blocks_override)
#   C       burst concurrency (default 24); PORT default 8972; IMAGE default omni-dev:v0.34.0
set -uo pipefail
: "${ROOT:?run with tools/record (it sets ROOT)}" "${OUT:?}" "${SRC:?}" "${GPUS:?}"
DEPLOY=${DEPLOY:-constrained}; C=${C:-24}; PORT=${PORT:-8972}; IMAGE=${IMAGE:-omni-dev:v0.34.0}
MODEL=${MODEL:-Qwen/Qwen3-Omni-30B-A3B-Instruct}; HF_CACHE=${HF_CACHE:-$ROOT/cache/hf}; NAME=pr-reserve-perf-$PORT
HERE=$(cd "$(dirname "$0")" && pwd)
cat > "$OUT/deploy.yaml" <<'YAML'
base_config: /opt/vllm-omni/vllm_omni/deploy/qwen3_omni_moe.yaml
connectors:
  connector_of_shared_memory:
    extra:
      code_predictor_fused_sampling: true
      codec_graph_batch_sizes: [2, 4]
YAML
case $DEPLOY in
  constrained) T1=${TALKER_BLOCKS:+,\"num_gpu_blocks_override\":$TALKER_BLOCKS}
    OVR=(--stage-overrides "{\"0\":{\"devices\":\"0\",\"gpu_memory_utilization\":0.75},\"1\":{\"devices\":\"0\",\"gpu_memory_utilization\":0.15$T1},\"2\":{\"devices\":\"0\",\"gpu_memory_utilization\":0.05}}") ;;
  ample) OVR=() ;;
  *) echo "DEPLOY?"; exit 1 ;;
esac
echo "src: $SRC @ $(git -C "$SRC" rev-parse HEAD)$([ -z "$(git -C "$SRC" status --porcelain)" ] || echo ' (dirty)')"
git -C "$SRC" log --oneline -3
echo "deploy: $DEPLOY  talker_blocks: ${TALKER_BLOCKS:-auto}  gpus: $GPUS  C: $C  image: $IMAGE"
echo "serve: vllm serve $MODEL --omni --port 8000 --served-model-name m --deploy-config deploy.yaml ${OVR[*]}"
docker rm -f "$NAME" > /dev/null 2>&1
trap 'docker logs -t "$NAME" > "$OUT/serve.log" 2>&1; docker rm -f "$NAME" > /dev/null 2>&1' EXIT
trap 'exit 143' TERM INT
docker run -d --name "$NAME" --gpus "\"device=$GPUS\"" --ipc host -p "127.0.0.1:$PORT:8000" -e HF_HUB_OFFLINE=1 \
  -v "$HF_CACHE":/root/.cache/huggingface -v "$SRC":/opt/vllm-omni:ro -v "$OUT":/repro:ro --entrypoint vllm "$IMAGE" \
  serve "$MODEL" --omni --port 8000 --served-model-name m --deploy-config /repro/deploy.yaml "${OVR[@]}" > /dev/null || exit 1
t0=$(date +%s)
for _ in $(seq 1 360); do
  curl -sf -m 3 "http://127.0.0.1:$PORT/health" > /dev/null && break
  [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = true ] || break
  sleep 5
done
curl -sf -m 3 "http://127.0.0.1:$PORT/health" > /dev/null || { echo "service failed to start"; docker logs "$NAME" 2>&1 | tail -20; exit 1; }
echo "ready in $(( $(date +%s) - t0 )) s"
docker logs "$NAME" 2>&1 | sed -E 's/\x1b\[[0-9;]*m//g' | grep -E "GPU KV cache size|Preemption reserve enabled" | sed -E 's/^.*\] //'
curl -s "http://127.0.0.1:$PORT/metrics" | grep -E "^vllm:(num_requests_running|num_requests_waiting|kv_cache_usage_perc)" > "$OUT/metrics-at-ready.txt"
python3 "$HERE/lib/pr_reserve_perf.py" run "$PORT" "$C" "$OUT"
docker logs -t "$NAME" > "$OUT/serve.log" 2>&1
python3 "$HERE/lib/pr_reserve_perf.py" summarize "$OUT"

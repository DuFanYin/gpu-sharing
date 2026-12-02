#!/usr/bin/env bash
# Memory accounting for several stages on one GPU: put all 3 stages of Qwen3-Omni (thinker / talker / code2wav) on one GPU,
# record each stage's declared budget, actual process usage and KV size, then send requests and watch the peak and whether it OOMs. Run with tools/record.
# BURSTS / LOAD_SPEC / MEMTRACE / ELASTIC were added mainly for the elastic-memory experiments.
# Env:
#   IMAGE default omni-dev:v0.33.0; SRC default <src>/vllm-omni; MODEL default Qwen/Qwen3-Omni-30B-A3B-Instruct
#   GPU default 0 (one GPU); UTILS default "0.5,0.25,0.1" (gpu_memory_utilization of stages 0,1,2); PORT default 8970
#   MEMTRACE=1  inject lib/memtrace/sitecustomize.py into every process; it logs torch allocated/reserved every 20 ms to $OUT/memtrace/<pid>.csv
#   ELASTIC=1   inject the elastic KV controller (bench/scripts/lib/elastic_omni in this repo; logs to $OUT/elastic/);
#               ELASTIC_* env vars are passed into the container as is (see elastic_stage.py); can be combined with MEMTRACE=1
#   BURSTS  space-separated concurrency levels, sent in order with GAP seconds (default 5) between levels, to see how each stage's demand changes over time.
#           Each level can take a prefix: a = default request (LONG / MAX_TOKENS, same prompt); b = a unique number at the start of each prompt (avoids the prefix cache),
#           answer of MAX_TOKENS_B (default 64) tokens, loads Thinker compute; t = text only (no audio), unique prompt, answer of MAX_TOKENS_T (default 512),
#           loads Thinker KV; m = a / b alternating. E.g. "a48 b32 t64 m64"; a bare number means a
#   LONG    repeat a ~120-token paragraph LONG times in the prompt (default 0, i.e. a short prompt); MAX_TOKENS default 256
#   OVR0    JSON fragment appended to the stage 0 (thinker) overrides, e.g. '"max_model_len":16384'
#   OVR1 / OVR2  same, appended to stage 1 (talker) / stage 2 (code2wav), e.g. OVR2='"model_runner":"v1"'
#   DEPLOY  local YAML path, mounted at /deploy.yaml in the container, adding --deploy-config /deploy.yaml
#   LOAD_SPEC  send streaming load with lib/omni_load.py (syntax in that file; e.g. "u48 u64 P300r0.4"), after BURSTS; LONG_MIN, MIX, SEED are passed to it
#   CONTAINER_ENV  space-separated K=V, passed into the container as is
#   EXTRA  extra args for serve; N default 4 (sequential requests); CONC default 8 (concurrent requests; space-separated for several levels, e.g. "8 32 64"; 0 = skip)
set -uo pipefail
: "${ROOT:?run via tools/record (it sets ROOT)}" "${OUT:?}"
IMAGE=${IMAGE:-omni-dev:v0.33.0}; SRC=${SRC:?set SRC to a vllm-omni checkout}
MODEL=${MODEL:-Qwen/Qwen3-Omni-30B-A3B-Instruct}; HF_CACHE=${HF_CACHE:-$ROOT/cache/hf}
GPU=${GPU:-0}; UTILS=${UTILS:-0.5,0.25,0.1}; PORT=${PORT:-8970}; N=${N:-4}; CONC=${CONC:-8}
IFS=, read -r U0 U1 U2 <<< "$UTILS"
OVR="{\"0\":{\"devices\":\"0\",\"gpu_memory_utilization\":$U0${OVR0:+,$OVR0}},\"1\":{\"devices\":\"0\",\"gpu_memory_utilization\":$U1${OVR1:+,$OVR1}},\"2\":{\"devices\":\"0\",\"gpu_memory_utilization\":$U2${OVR2:+,$OVR2}}}"
NAME=omni-colocate-$PORT
MT=(); if [ "${MEMTRACE:-0}" = 1 ]; then mkdir -p "$OUT/memtrace"; chmod 777 "$OUT/memtrace"; MT=(-v "$(cd "$(dirname "$0")" && pwd)/lib/memtrace":/memtrace-lib:ro -v "$OUT/memtrace":/memtrace -e PYTHONPATH=/memtrace-lib -e MEMTRACE_DIR=/memtrace); fi
if [ "${ELASTIC:-0}" = 1 ]; then
  mkdir -p "$OUT/elastic"; chmod 777 "$OUT/elastic"
  # copy the controller code into the run directory before mounting it, so the run record keeps the version actually used (it kept changing during the work)
  cp -r "$ROOT/bench/scripts/lib/elastic_omni" "$OUT/elastic-lib"; rm -rf "$OUT/elastic-lib/__pycache__"
  echo "elastic-lib: $(cat "$OUT"/elastic-lib/*.py | sha256sum | cut -c1-12)"
  MT+=(-v "$OUT/elastic-lib":/elastic-lib:ro -v "$OUT/elastic":/elastic -e PYTHONPATH=/elastic-lib -e ELASTIC_DIR=/elastic -e MEMTRACE_LIB=/memtrace-lib)
  for v in $(env | grep -oE '^ELASTIC_[A-Z_]+' | grep -v '^ELASTIC_DIR$'); do MT+=(-e "$v=${!v}"); done
fi
for v in ${CONTAINER_ENV:-}; do MT+=(-e "$v"); done  # CONTAINER_ENV: space-separated K=V, passed into the container as is (e.g. PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True)
echo "image: $IMAGE  src: $SRC @ $(git -C "$SRC" rev-parse --short HEAD)  model: $MODEL  gpu: $GPU  utils: $UTILS  deploy: ${DEPLOY:-}  extra: ${EXTRA:-}"
echo "ovr: $OVR"
git -C "$SRC" diff > "$OUT/src-diff.txt"   # changes vs HEAD in the code actually mounted into the container
echo "load: N=$N CONC=$CONC BURSTS=${BURSTS:-} LOAD_SPEC=${LOAD_SPEC:-} CONTAINER_ENV=${CONTAINER_ENV:-} LONG_MIN=${LONG_MIN:-} MIX=${MIX:-} SEED=${SEED:-} GAP=${GAP:-5} LONG=${LONG:-0} MAX_TOKENS=${MAX_TOKENS:-256} MAX_TOKENS_B=${MAX_TOKENS_B:-64} MAX_TOKENS_T=${MAX_TOKENS_T:-512} MEMTRACE=${MEMTRACE:-0} ELASTIC=${ELASTIC:-0} $(env | grep -E '^ELASTIC_' | sort | tr '\n' ' ')"
docker rm -f "$NAME" > /dev/null 2>&1
trap 'kill $SMI 2>/dev/null; docker logs "$NAME" > "$OUT/serve.log" 2>&1; docker rm -f "$NAME" > /dev/null 2>&1' EXIT
trap 'exit 143' TERM INT
nvidia-smi -i "$GPU" --query-gpu=memory.used,memory.total --format=csv,noheader > "$OUT/gpu-idle.txt"
# shellcheck disable=SC2086
docker run -d --name "$NAME" --gpus "\"device=$GPU\"" --ipc host -p "127.0.0.1:$PORT:8000" -e HF_HUB_OFFLINE=1 \
  -v "$HF_CACHE":/root/.cache/huggingface -v "$SRC":/opt/vllm-omni:ro "${MT[@]}" ${DEPLOY:+-v "$DEPLOY":/deploy.yaml:ro} --entrypoint vllm "$IMAGE" \
  serve "$MODEL" --omni --port 8000 --served-model-name m --stage-overrides "$OVR" ${DEPLOY:+--deploy-config /deploy.yaml} ${EXTRA:-} > /dev/null || exit 1
( while :; do echo "$(date +%s.%N | cut -c1-14) $(nvidia-smi -i "$GPU" --query-gpu=memory.used --format=csv,noheader,nounits)"; sleep 0.5; done ) > "$OUT/mem-trace.txt" &
SMI=$!
t0=$(date +%s)
for _ in $(seq 1 360); do
  curl -sf -m 3 "http://127.0.0.1:$PORT/health" > /dev/null && break
  [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = true ] || break
  sleep 5
done
docker logs "$NAME" > "$OUT/serve.log" 2>&1
clean() { sed -E 's/\x1b\[[0-9;]*m//g' "$OUT/serve.log"; }
if ! curl -sf -m 3 "http://127.0.0.1:$PORT/health" > /dev/null; then
  echo "failed to start"; clean | grep -E "Error|error|OOM|out of memory|ValueError" | tail -8 | cut -c1-300; exit 1; fi
[ "${MEMTRACE:-0}" = 1 ] && touch "$OUT/memtrace/ready"
echo "ready in $(( $(date +%s) - t0 )) s; GPU used $(tail -1 "$OUT/mem-trace.txt" | cut -d' ' -f2) MiB / $(cut -d, -f2 "$OUT/gpu-idle.txt")"
nvidia-smi -i "$GPU" --query-compute-apps=pid,process_name,used_memory --format=csv,noheader | grep -i stage | tee "$OUT/apps-ready.txt"
echo "== memory lines in the startup log"
clean | grep -E "Model loading took|KV cache|Available KV|GPU KV cache size|Maximum concurrency|memory profiling|requested memory|gpu_memory_utilization|CUDA graph pool|non-torch" \
  | sed -E 's/^.*\] //' | sort -u | cut -c1-200
BODY=$(python3 -c '
import json, os, random
n = int(os.environ.get("LONG", "0") or 0); mt = int(os.environ.get("MAX_TOKENS", "256"))
para = "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, gulls circling low over the harbor, a fishing boat returning early with its nets half empty, the bell buoy ringing faster as the tide turned. "
ctx = (para * n) if n else ""
q = "Summarize the notes above, then describe a sunrise over the sea." if n else "Describe a sunrise over the sea in about 80 words."
print(json.dumps({"model": "m", "messages": [{"role": "user", "content": (ctx + "\n\n" + q).strip()}], "modalities": ["text", "audio"], "max_tokens": mt}))
')
BODY_B=$(python3 -c '
import json, os
n = int(os.environ.get("LONG", "0") or 0) or 150; mt = int(os.environ.get("MAX_TOKENS_B", "64"))
para = "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, gulls circling low over the harbor, a fishing boat returning early with its nets half empty, the bell buoy ringing faster as the tide turned. "
print(json.dumps({"model": "m", "messages": [{"role": "user", "content": para * n + "\n\nSummarize the notes above in one sentence."}], "modalities": ["text", "audio"], "max_tokens": mt}))
')
BODY_T=$(python3 -c '
import json, os
n = int(os.environ.get("LONG", "0") or 0) or 150; mt = int(os.environ.get("MAX_TOKENS_T", "512"))
para = "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, gulls circling low over the harbor, a fishing boat returning early with its nets half empty, the bell buoy ringing faster as the tide turned. "
print(json.dumps({"model": "m", "messages": [{"role": "user", "content": para * n + "\n\nSummarize the notes above, then write a long story about the keeper."}], "modalities": ["text"], "max_tokens": mt}))
')
req() {  # $1 = id; $2 = type a (default) / b / t
  local t body=$BODY; t=$(date +%s.%N)
  [ "${2:-a}" = b ] && body=${BODY_B/\"content\": \"/\"content\": \"Ticket $1-$RANDOM$RANDOM. }
  [ "${2:-a}" = t ] && body=${BODY_T/\"content\": \"/\"content\": \"Ticket $1-$RANDOM$RANDOM. }
  curl -s -m 1200 "http://127.0.0.1:$PORT/v1/chat/completions" -H 'Content-Type: application/json' -d "$body" > "$OUT/resp-$1.json"
  python3 - "$OUT/resp-$1.json" "$t" "$1" <<'PY'
import json, sys, time, base64
p, t0, i = sys.argv[1], float(sys.argv[2]), sys.argv[3]
try:
    d = json.load(open(p))
    ch = d.get("choices", [])
    txt = next((c["message"].get("content") for c in ch if c["message"].get("content")), "") or ""
    au = next((c["message"]["audio"]["data"] for c in ch if c["message"].get("audio")), None)
    nb = len(base64.b64decode(au)) if au else 0
    print(f"req {i}: {time.time()-t0:.1f}s text {len(txt)} chars audio {nb} bytes" + ("" if ch else f" ERROR {str(d)[:200]}"))
except Exception as e:
    print(f"req {i}: parse failed {e}: {open(p).read()[:200]}")
PY
}
echo "== $N sequential requests"
for i in $(seq 1 "$N"); do req "s$i"; done
for c in $CONC; do
  [ "$c" -gt 0 ] || continue
  echo "== $c concurrent requests (GPU at $(tail -1 "$OUT/mem-trace.txt" | cut -d' ' -f2) MiB before start)"
  pids=(); for i in $(seq 1 "$c"); do req "c$c-$i" > "$OUT/req-c$c-$i.txt" & pids+=($!); done; wait "${pids[@]}"
  cat "$OUT"/req-c"$c"-*.txt | sort -t: -k1,1V | awk '{print}' | python3 -c "
import sys,re; L=sys.stdin.read().splitlines(); ok=[l for l in L if 'audio' in l and 'ERROR' not in l and 'parse failed' not in l]
t=[float(re.search(r': ([0-9.]+)s',l).group(1)) for l in ok]
print(f'  ok {len(ok)}/{len(L)}; latency min {min(t):.1f} s / max {max(t):.1f} s' if t else f'  ok 0/{len(L)}'); [print('  '+l) for l in L if l not in ok][:3]"
  rm -f "$OUT"/req-c"$c"-*.txt
  nvidia-smi -i "$GPU" --query-compute-apps=pid,process_name,used_memory --format=csv,noheader | grep -i stage | sed "s/^/  after c$c: /"
  echo "  health: $(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1:$PORT/health")"
  [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" = true ] || { echo "  container exited"; break; }
done
if [ -n "${BURSTS:-}" ]; then
  echo "== burst sequence $BURSTS (gap ${GAP:-5} s)"
  for tok in $BURSTS; do
    kind=${tok%%[0-9]*}; kind=${kind:-a}; c=${tok#"$kind"}; tok=$kind$c
    echo "$(date +%s.%N | cut -c1-14) burst $tok" >> "$OUT/bursts.txt"
    pids=(); for i in $(seq 1 "$c"); do
      k=$kind; [ "$kind" = m ] && { [ $((i % 2)) = 1 ] && k=a || k=b; }
      req "$tok-$i$k" "$k" >> "$OUT/burst-req.txt" & pids+=($!)
    done; wait "${pids[@]}"
    echo "$(date +%s.%N | cut -c1-14) done $tok" >> "$OUT/bursts.txt"; sleep "${GAP:-5}"
  done
fi
if [ -n "${LOAD_SPEC:-}" ]; then  # streaming load client (lib/omni_load.py): unique prompts, Poisson mix, records TTFT / TTFA
  echo "== load $LOAD_SPEC (gap ${GAP:-10} s, MIX=${MIX:-u:0.4,t:0.3,b:0.3})"
  GAP=${GAP:-10} LONG=${LONG:-150} python3 "$(dirname "$0")/lib/omni_load.py" "$PORT" "$OUT"
fi
rm -f "$OUT"/resp-*.json
docker logs "$NAME" > "$OUT/serve.log" 2>&1
# paper/data/make_data.py takes this "== peak" line (or the Chinese marker older runs printed) as the sign that a run finished.
echo "== peak: $(sort -k2 -n "$OUT/mem-trace.txt" | tail -1 | cut -d' ' -f2) MiB; container status $(docker inspect -f '{{.State.Status}}' "$NAME")"
clean | grep -iE "out of memory|OutOfMemory|CUDA error" | head -3 | cut -c1-250 || true

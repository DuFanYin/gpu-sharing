#!/usr/bin/env bash
# Does a request that arrives during L2 sleep run before the weights are reloaded (no checkpoint).
# ORDERS (default "plain tagged") lists the wake orders to try. plain: wake_up → reload_weights; tagged: wake_up?tags=weights → reload_weights → wake_up?tags=kv_cache.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
port=18080
post() { curl -s -X POST "localhost:$port$1" -H 'Content-Type: application/json' ${2:+-d "$2"}; echo; }
complete() {
  curl -sf --max-time 120 "localhost:$port/v1/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"prompt\":\"Write a short story about a lighthouse keeper.\",\"max_tokens\":64,\"temperature\":0}" \
    | python3 -I -c 'import sys,json; print(json.load(sys.stdin)["choices"][0]["text"])'
}

serve main "$port" --enable-sleep-mode --kv-cache-memory-bytes "${KV_BYTES:-2g}" \
  --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
base=$(complete)
for order in ${ORDERS:-plain tagged}; do
  echo "== order=$order"
  echo "  sleep: $(post '/sleep?level=2&mode=wait')"
  complete > "$OUT/queued-$order.txt" 2>&1 & req=$!
  sleep 2
  kill -0 $req 2>/dev/null && echo "  request waiting while asleep" || echo "  request finished while asleep"
  if [ "$order" = plain ]; then
    echo "  wake_up: $(post /wake_up)"
    echo "  reload: $(post /collective_rpc '{"method":"reload_weights"}' | head -c 80)"
  else
    echo "  wake weights: $(post '/wake_up?tags=weights')"
    sleep 1
    kill -0 $req 2>/dev/null && echo "  request still waiting with only weights awake" || echo "  request finished with only weights awake"
    echo "  reload: $(post /collective_rpc '{"method":"reload_weights"}' | head -c 80)"
    echo "  wake kv_cache: $(post '/wake_up?tags=kv_cache')"
  fi
  wait $req
  [ "$(cat "$OUT/queued-$order.txt")" = "$base" ] && echo "  queued request output: matches baseline" || echo "  queued request output: mismatch: $(head -c 80 "$OUT/queued-$order.txt" | tr '\n' ' ')"
  [ "$(complete)" = "$base" ] && echo "  later request: match" || echo "  later request: mismatch"
done

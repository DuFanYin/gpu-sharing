#!/usr/bin/env bash
# What happens when the engine sleeps with a request in flight: for each mode (abort / wait / keep), send one long generation request,
# put the engine to sleep 1 s later, and see when /sleep returns, how the request ends, whether it continues after wake-up, and whether the engine still works.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_SERVER_DEV_MODE=1
port=18030
now() { date +%s.%N; }
since() { printf '%.2f' "$(echo "$(now) - $1" | bc)"; }

serve main "$port" --enable-sleep-mode --kv-cache-memory-bytes "${KV_BYTES:-2g}" \
  --gpu-memory-utilization "${UTIL:-0.15}" || exit 1
ask warmup "$port" > /dev/null

for mode in ${MODES:-abort wait keep}; do
  echo "== mode=$mode"
  t0=$(now)
  curl -s --max-time 300 "localhost:$port/v1/completions" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"prompt\":\"Count from 1 to 10000:\",\"max_tokens\":3000,\"temperature\":0,\"ignore_eos\":true}" \
    > "$OUT/long-$mode.json" 2>&1 &
  req=$!
  sleep 1
  ts=$(now)
  code=$(curl -s -o "$OUT/sleep-$mode.txt" -w '%{http_code}' --max-time 120 -X POST "localhost:$port/sleep?level=1&mode=$mode")
  echo "  /sleep returned $code in $(since "$ts") s (request had run $(since "$t0") s)"
  sleep 2
  kill -0 $req 2>/dev/null && echo "  request still waiting 2 s after sleep" || echo "  request ended within 2 s of sleep"
  tw=$(now)
  curl -sf -X POST "localhost:$port/wake_up" > /dev/null && echo "  wake-up took $(since "$tw") s" || echo "  wake-up failed"
  wait $req; rc=$?
  echo "  request exit code $rc, total $(since "$t0") s: $(python3 -I -c '
import sys, json
try:
    d = json.load(open(sys.argv[1]))
    c = d["choices"][0]
    print("finish_reason=%s completion_tokens=%s" % (c.get("finish_reason"), d.get("usage", {}).get("completion_tokens")))
except Exception as e:
    print("cannot parse:", open(sys.argv[1]).read()[:200].replace("\n", " "))
' "$OUT/long-$mode.json")"
  echo "  next new request: $(ask after-$mode "$port" | cut -f2-)"
done
engine_stats main

#!/usr/bin/env bash
# Are results still correct when both engines have concurrent requests. NIXIE=1 goes through Nixie (--pool, swaps back and forth); NIXIE=0 skips Nixie as a control.
# Each engine first computes baseline outputs for the prompts serially, then runs CONC concurrent workers with REQS requests each, comparing every output to the baseline.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
nixie_on=${NIXIE:-1}
conc=${CONC:-4}
reqs=${REQS:-10}
args=(--kv-cache-memory-bytes "${KV_BYTES:-3g}" --gpu-memory-utilization "${UTIL:-0.06}")
prompts=("The capital of France is" "Write a haiku about rain." "Explain photosynthesis in one sentence." "List three prime numbers:" "Translate 'good morning' into Spanish:")

if [ "$nixie_on" = 1 ]; then
  start_daemon --pool "${POOL:-10g}"
  export WRAP="$nixie run -d 0"
fi
serve A 18111 "${args[@]}" || exit 1
serve B 18112 "${args[@]}" || exit 1

gen() {  # port prompt_index: print the output (newlines escaped)
  curl -sf --max-time 300 "localhost:$1/v1/completions" -H 'Content-Type: application/json' \
    -d "$(python3 -I -c 'import json,sys; print(json.dumps({"model":sys.argv[1],"prompt":sys.argv[2],"max_tokens":64,"temperature":0}))' "$model" "${prompts[$2]}")" \
    | python3 -I -c 'import sys,json; print(json.dumps(json.load(sys.stdin)["choices"][0]["text"]))' || echo '"<request failed>"'
}
for e in A B; do
  port=$([ $e = A ] && echo 18111 || echo 18112)
  for i in "${!prompts[@]}"; do gen "$port" "$i" > "$OUT/base-$e-$i.txt"; done
done
echo "baseline done; starting $conc workers x 2 engines concurrently, $reqs requests per worker"
t0=$(date +%s.%N)
workers=()
for e in A B; do
  port=$([ $e = A ] && echo 18111 || echo 18112)
  for w in $(seq "$conc"); do
    ( for r in $(seq "$reqs"); do
        i=$(( (w + r) % ${#prompts[@]} ))
        printf '%s\t%s\t%s\n' "$e" "$i" "$(gen "$port" "$i")"
      done > "$OUT/results-$e-$w.txt" ) &
    workers+=($!)
  done
done
wait "${workers[@]}"
echo "concurrent phase took $(printf '%.1f' "$(echo "$(date +%s.%N) - $t0" | bc)") s"
python3 -I - "$OUT" <<'EOF'
import glob, json, os, sys
out = sys.argv[1]
base = {}
for f in glob.glob(f"{out}/base-*.txt"):
    e, i = os.path.basename(f)[5:-4].split("-")
    base[(e, i)] = json.loads(open(f).read())
total = same = fail = 0
diffs = []
for f in glob.glob(f"{out}/results-*.txt"):
    for line in open(f):
        e, i, text = line.rstrip("\n").split("\t", 2)
        text = json.loads(text); total += 1
        if text == "<request failed>": fail += 1; continue
        b = base[(e, i)]
        if text == b: same += 1; continue
        p = next((k for k, (x, y) in enumerate(zip(text, b)) if x != y), min(len(text), len(b)))
        diffs.append((e, i, p, text[:60]))
print(f"requests {total}, match baseline {same}, mismatch {len(diffs)}, failed {fail}")
for e, i, p, t in diffs[:8]:
    print(f"  {e} prompt {i}: first {p} characters match; output starts {t!r}")
EOF
if [ "$nixie_on" = 1 ]; then "$nixie" status 2>&1 | head -3; fi

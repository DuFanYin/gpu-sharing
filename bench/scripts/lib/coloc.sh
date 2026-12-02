# Shared by phase 3 (co-location loss): samplers, load client, background load. Depends on common.sh (OUT, vllm, groups).

# Per GPU every 100 ms: utilization, clocks, power, throttle reasons (bitmask), temperature. Per process every 1 s: SM usage.
start_samplers() {
  nvidia-smi --query-gpu=timestamp,index,utilization.gpu,utilization.memory,clocks.sm,clocks.mem,power.draw,clocks_event_reasons.active,temperature.gpu \
    --format=csv,noheader,nounits -lms 100 > "$OUT/gpu.csv" 2>&1 &
  sampler_gpu=$!
  nvidia-smi pmon -s u -d 1 -o T > "$OUT/pmon.txt" 2>&1 &
  sampler_pmon=$!
  # NVML GPM (per GPU): SM active / occupancy, memory bandwidth, tensor cores. utilization.gpu cannot show idle SMs; this can.
  "$(dirname "$vllm")/python" -I "$(dirname "${BASH_SOURCE[0]}")/gpm.py" > "$OUT/gpm.csv" 2> "$OUT/gpm.err" &
  sampler_gpm=$!
}
stop_samplers() {
  kill "$sampler_gpu" "$sampler_pmon" "$sampler_gpm" 2>/dev/null
  wait "$sampler_gpu" "$sampler_pmon" "$sampler_gpm" 2>/dev/null
  return 0   # gpm.py stopped by SIGTERM returns 143; that must not become the script's exit code
}

# Timestamp marks: the analysis cuts windows by them.
mark() { printf '%s %s\n' "$(date +%s.%N)" "$*" >> "$OUT/marks.txt"; }

# One load test: model port tag input-len output-len concurrency num-requests. --ignore-eos keeps the output length fixed.
bench() {
  local m=$1 port=$2 tag=$3 il=$4 ol=$5 conc=$6 n=$7
  "$vllm" bench serve --backend vllm --model "$m" --port "$port" \
    --dataset-name random --random-input-len "$il" --random-output-len "$ol" --ignore-eos \
    --num-prompts "$n" --max-concurrency "$conc" --seed 0 \
    --percentile-metrics ttft,tpot,itl,e2el --metric-percentiles 50,90,99 \
    --save-result --result-dir "$OUT" --result-filename "bench-$tag.json" \
    > "$OUT/bench-$tag.log" 2>&1
}

# Background load: load-test repeatedly (results not saved) until $OUT/stop-$tag appears. model port tag input output concurrency
background() {
  local m=$1 port=$2 tag=$3 il=$4 ol=$5 conc=$6
  ( while [ ! -e "$OUT/stop-$tag" ]; do
      "$vllm" bench serve --backend vllm --model "$m" --port "$port" \
        --dataset-name random --random-input-len "$il" --random-output-len "$ol" --ignore-eos \
        --num-prompts $((conc * 4)) --max-concurrency "$conc" --seed $RANDOM \
        >> "$OUT/background-$tag.log" 2>&1
    done ) &
  bg_pids+=($!)
}
stop_background() { touch "$OUT/stop-$1"; }

#!/usr/bin/env bash
# CPU scheduler microbenchmark for vllm-omni#10508: the time schedule() takes when one step admits a burst of N short requests, with and without the preemption reserve
# (lib/reserve_sched_bench.py). Scheduling runs on the CPU; the container gets a GPU only so vLLM's config can infer the device type. Run with tools/record.
# Environment: IMAGE default omni-dev:v0.34.0; SRC the source under test (a worktree), required;
#       SIZES default 32,64,128,256,512; REPS default 7; GPU required (pick an idle GPU)
set -uo pipefail
: "${ROOT:?run with tools/record (it sets ROOT)}" "${OUT:?}"
IMAGE=${IMAGE:-omni-dev:v0.34.0}; SRC=${SRC:?set SRC to the vLLM-Omni source under test}
SIZES=${SIZES:-32,64,128,256,512}; REPS=${REPS:-7}; GPU=${GPU:?set GPU=<idle GPU index>}
LIB=$(cd "$(dirname "$0")/lib" && pwd)
echo "image: $IMAGE  src: $SRC @ $(git -C "$SRC" rev-parse --short HEAD)  sizes: $SIZES  reps: $REPS"
git -C "$SRC" diff > "$OUT/src-diff.txt"
docker run --rm --gpus "\"device=$GPU\"" -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$SRC":/opt/vllm-omni:ro -v "$LIB":/probe:ro -w /opt/vllm-omni --entrypoint python3 "$IMAGE" \
  /probe/reserve_sched_bench.py "$SIZES" "$REPS" 2> "$OUT/stderr.txt" | tee "$OUT/bench.jsonl"
code=${PIPESTATUS[0]}
echo "exit: $code"
[ "$code" = 0 ] || tail -20 "$OUT/stderr.txt"
exit "$code"

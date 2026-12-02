#!/usr/bin/env bash
# Phase 4 E3: can the memory a CUDA graph uses be returned and then taken back at the same address.
#   C layer (lib/graphremap.cu): a kernel in the graph reads and writes a VMM region; each round unmap + release → someone else borrows it → remap at the original address → replay → verify.
#   torch layer (lib/graphremap_torch.py): two torch CUDA graphs, each captured into its own MemPool / tag of vLLM CuMemAllocator;
#     discard only one graph's pool while the other replays as usual; after it is borrowed and returned, wake_up restores it in place, and replay results are compared with eager.
#   fault: replay without remapping, to confirm it is unsafe (illegal address expected).
# Env: GPU default 0; IMAGE (for the torch layer) default omni-dev:v0.33.0; with REMOTE=<ssh-host> only the C layer runs
set -uo pipefail
: "${ROOT:?run via tools/record}" "${OUT:?}"
gpu=${GPU:-0}
lib="$(cd "$(dirname "$0")" && pwd)/lib"
cmds=("64 2 50" "64 64 50" "1024 2 20" "1024 32 20" "1024 1024 20" "4096 32 10")
if [ -n "${REMOTE:-}" ]; then
  scp -q "$lib/graphremap.cu" "$REMOTE:/tmp/"
  ssh "$REMOTE" "docker run --rm --gpus all -v /tmp:/w --entrypoint bash vllm/vllm-openai:v0.33.0 -c 'cd /w && nvcc -O2 -arch=native -o graphremap graphremap.cu -lcuda && for c in \"${cmds[*]}\"; do :; done; $(for c in "${cmds[@]}"; do printf "./graphremap %s; " "$c"; done) ./graphremap fault 64'" 2>&1 | tee "$OUT/results.txt"
  exit 0
fi
nvidia-smi -i "$gpu" --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "GPU $gpu not clean"; exit 1; }
/usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/graphremap" "$lib/graphremap.cu" -lcuda || exit 1
{ for c in "${cmds[@]}"; do CUDA_VISIBLE_DEVICES=$gpu "$OUT/graphremap" $c; done
  CUDA_VISIBLE_DEVICES=$gpu "$OUT/graphremap" fault 64; } 2>&1 | tee "$OUT/results.txt"
echo "== torch layer"
IMAGE=${IMAGE:-omni-dev:v0.33.0}
for h in 4096 8192; do
  docker run --rm --gpus "\"device=$gpu\"" -v "$lib":/lib-r:ro --entrypoint python3 "$IMAGE" /lib-r/graphremap_torch.py "$h" 20 2>&1 \
    | grep -E '^\{|Error|error' | tee -a "$OUT/results-torch.txt"
done

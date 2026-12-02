#!/usr/bin/env bash
# Phase 4 E2: the cost of CUDA VMM operations (lib/vmmbench.cu). The granularity and rate of elastic-memory lend / return depend on it.
#   ops: time of reserve / create / map / setaccess / unmap / release across region sizes × physical handle sizes;
#   interfere: while a bandwidth-saturating copy kernel runs on one stream and another thread maps / unmaps repeatedly, how much the kernel slows and how slow map itself is;
#   export: time of create / export / import for a handle exportable across processes (POSIX_FD).
# Env: GPU default 0; REPS default 7; set REMOTE to an ssh host (e.g. <ssh-host>) to compile and run in a container on that machine (IMAGE default vllm/vllm-openai:v0.33.0)
set -uo pipefail
: "${ROOT:?run via tools/record}" "${OUT:?}"
gpu=${GPU:-0}; reps=${REPS:-7}
lib="$(cd "$(dirname "$0")" && pwd)/lib"
cmds=(gran)
for s in 2 32 256 1024 4096 16384; do
  for p in 2 32 1024; do [ "$p" -le "$s" ] && cmds+=("ops $s $p $reps"); done
  cmds+=("ops $s $s $reps")
done
cmds+=("interfere 1024 2 6" "interfere 1024 1024 6" "interfere 64 2 6" "export 2 50" "export 32 50" "export 1024 10")
printf '%s\n' "${cmds[@]}" | awk '!seen[$0]++' > "$OUT/cmds.txt"
if [ -n "${REMOTE:-}" ]; then
  IMAGE=${IMAGE:-vllm/vllm-openai:v0.33.0}
  scp -q "$lib/vmmbench.cu" "$OUT/cmds.txt" "$REMOTE:/tmp/"
  ssh "$REMOTE" "docker run --rm --gpus all -v /tmp:/w --entrypoint bash $IMAGE -c 'cd /w && nvcc -O2 -arch=native -o vmmbench vmmbench.cu -lcuda && while read -r c; do ./vmmbench \$c; done < cmds.txt'" 2>&1 | tee "$OUT/results.txt"
else
  nvidia-smi -i "$gpu" --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "GPU $gpu not clean"; exit 1; }
  /usr/local/cuda/bin/nvcc -O2 -arch=sm_120 -o "$OUT/vmmbench" "$lib/vmmbench.cu" -lcuda || exit 1
  while read -r c; do CUDA_VISIBLE_DEVICES=$gpu "$OUT/vmmbench" $c; done < "$OUT/cmds.txt" 2>&1 | tee "$OUT/results.txt"
fi

#!/usr/bin/env bash
# What a sleeping engine still holds: run vLLM in one process and print, per stage, process GPU memory, torch allocated, torch reserved, and memory outside torch.
# MODEL picks the model; LEVEL sleep level; EAGER=1 skips CUDA graph capture.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
export VLLM_ENABLE_V1_MULTIPROCESSING=0
"$root/.venv/bin/python" "$(dirname "$0")/lib/residual.py" "$model" 2>"$OUT/stderr.log"

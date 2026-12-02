#!/usr/bin/env bash
# Calibration: with GPU 0 saturating memory bandwidth (pure device→device copy), record the GPM DRAM BW% reading, actual GB/s, power and SM clock.
# Used to judge how far the 40–66% DRAM BW under MPS in 20-colocation is from "truly saturated", and whether a pure bandwidth load hits 300 W.
#
#   SECS   seconds per phase (default 20)
# Phases: copy (bandwidth-bound); gemm (large bf16 matmul, compute-bound). 5 s idle before and after each phase.
set -uo pipefail
source "$(dirname "$0")/lib/common.sh"
source "$(dirname "$0")/lib/coloc.sh"
nvidia-smi --query-compute-apps=pid --format=csv,noheader | grep -q . && { echo "other GPU processes are running; machine not clean"; exit 1; }

start_samplers
trap 'stop_samplers; cleanup' EXIT
sleep 5
CUDA_VISIBLE_DEVICES=0 SECS=${SECS:-20} OUT="$OUT" "$(dirname "$vllm")/python" -I - <<'EOF'
import os, time, torch
secs = float(os.environ["SECS"]); out = os.environ["OUT"]
def mark(m):
    with open(f"{out}/marks.txt", "a") as f:
        f.write(f"{time.time():.9f} {m}\n")
dev = torch.device("cuda")
# copy: two 4 GiB buffers copied back and forth, far larger than L2
n = 4 << 30
a = torch.empty(n, dtype=torch.uint8, device=dev); b = torch.empty_like(a)
for _ in range(3): b.copy_(a)
torch.cuda.synchronize()
mark("begin copy"); t0 = time.time(); k = 0
while time.time() - t0 < secs:
    for _ in range(10): b.copy_(a); k += 1
    torch.cuda.synchronize()
dt = time.time() - t0; mark("end copy")
print(f"copy: {k} times × {n / 2**30:.0f} GiB, {dt:.1f} s, read + write {2 * n * k / dt / 1e9:.0f} GB/s")
del a, b; torch.cuda.empty_cache(); time.sleep(5)
# GEMM: bf16 8192³
x = torch.randn(8192, 8192, dtype=torch.bfloat16, device=dev); y = torch.randn_like(x)
for _ in range(3): x @ y
torch.cuda.synchronize()
mark("begin gemm"); t0 = time.time(); k = 0
while time.time() - t0 < secs:
    for _ in range(20): x @ y; k += 1
    torch.cuda.synchronize()
dt = time.time() - t0; mark("end gemm")
print(f"gemm: {k} times 8192³ bf16, {dt:.1f} s, {2 * 8192**3 * k / dt / 1e12:.0f} TFLOP/s")
EOF
sleep 5
stop_samplers
# Analysis: the begin / end copy and gemm marks in marks.txt use the same format as 20-colocation; read them with the windows and samplers of bench/analysis/analyze-20.py.

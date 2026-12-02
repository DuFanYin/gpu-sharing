#!/usr/bin/env bash
# Plain vLLM without Nixie; the control for every later experiment.
set -euo pipefail
source "$(dirname "$0")/lib/common.sh"

serve main 18000 --gpu-memory-utilization "${UTIL:-0.08}"
ask main 18000
engine_stats main

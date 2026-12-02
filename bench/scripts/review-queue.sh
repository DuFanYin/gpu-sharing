#!/usr/bin/env bash
# Queue script for the follow-up experiments added during paper review (r15 / r16): SRC=<vLLM-Omni source, d64649c41> review-queue.sh <GPU> <PORT> <label:kind:load> ...
# Runs several omni-colocate.sh in order on one GPU (via tools/record); notes.md in each run directory records the kind / load it used.
#   kind: ebb (v10) | ebbna (v10 without admission control) | ebbrcp (v10 + one recapture after Code2Wav starts) | ebbr2 / ebbr4 (RESERVE 2/4 GiB) | ebbh75 / ebbh95 (HI)
#         adm (S3 + admission control) | rcp (S3 + admission control + one recapture after Code2Wav starts)
#         rcpNN (as rcp, Thinker share 0.NN) | s1rcp (0.75/0.15/0.05 + rcp) | s1t (0.75/0.18/0.05 + rcp) | ebbs1 (final Ebb, baseline = the KV of S1*)
#   load: orig (a48 a64 b32 b48 t32 t64 m64) | r13 (u48 u64 t64 P300r0.4) | p0.1 / p0.2 / ... (Poisson segment only)
set -u
GPU=$1; PORT=$2; shift 2
ROOT=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
DEP=$ROOT/bench/omni/deploy/qwen3-omni-pr9584.yaml
COMMON=(N=1 CONC=0 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0
        ELASTIC_RESERVE_GIB=3 SRC="${SRC:?need SRC=vLLM-Omni source directory (d64649c41)}" 'OVR0="max_model_len":16384' DEPLOY=$DEP)
EBB=(UTILS=0.85,0.24,0.05 ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=code2wav,talker,thinker ELASTIC_TRIM_MIB=256)
STATIC=(ELASTIC_MODE=trace ELASTIC_PRIORITY=talker,thinker ELASTIC_ADMIT=talker)
RCP=(ELASTIC_GRAPH_RECAPTURE_AT_START=1)  # expandable_segments was tried: Code2Wav took 10 GiB while warming up graphs and hit OOM at startup (r15-a1a)
for item in "$@"; do
  IFS=: read -r label kind load <<< "$item"
  case $kind in
    ebb)    X=("${EBB[@]}" ELASTIC_ADMIT=talker);;
    ebbna)  X=("${EBB[@]}");;
    ebbrcp) X=("${EBB[@]}" ELASTIC_ADMIT=talker "${RCP[@]}");;
    ebbr2)  X=("${EBB[@]}" ELASTIC_ADMIT=talker ELASTIC_RESERVE_GIB=2);;
    ebbr4)  X=("${EBB[@]}" ELASTIC_ADMIT=talker ELASTIC_RESERVE_GIB=4);;
    ebbh75) X=("${EBB[@]}" ELASTIC_ADMIT=talker ELASTIC_HI=0.75);;
    ebbh95) X=("${EBB[@]}" ELASTIC_ADMIT=talker ELASTIC_HI=0.95);;
    adm)    X=(UTILS=0.70,0.20,0.05 "${STATIC[@]}");;
    rcp)    X=(UTILS=0.70,0.20,0.05 "${STATIC[@]}" "${RCP[@]}");;
    rcp[0-9][0-9]) X=(UTILS=0.${kind#rcp},0.20,0.05 "${STATIC[@]}" "${RCP[@]}");;
    s1rcp)  X=(UTILS=0.75,0.15,0.05 "${STATIC[@]}" "${RCP[@]}");;
    s1t)    X=(UTILS=0.75,0.18,0.05 "${STATIC[@]}" "${RCP[@]}");;  # S1* + the memory saved by recapture goes to Talker (sum 0.98): r16-s1ta/b/c crashed all 3 times
    s17)    X=(UTILS=0.75,0.17,0.05 "${STATIC[@]}" "${RCP[@]}");;  # sum 0.97 (0.72/0.20 + recapture: 3 runs, no crash)
    ebbs1)  X=(UTILS=0.85,0.24,0.05 ELASTIC_BASE=thinker=7.41,talker=5.88 ELASTIC_PRIORITY=code2wav,talker,thinker ELASTIC_TRIM_MIB=256 ELASTIC_ADMIT=talker "${RCP[@]}");;  # final Ebb, baseline taken from the KV of S1*
    *) echo "unknown kind $kind"; continue;;
  esac
  case $load in
    orig) L=("BURSTS=a48 a64 b32 b48 t32 t64 m64");;
    r13)  L=("LOAD_SPEC=u48 u64 t64 P300r0.4" LONG_MIN=50 MIX=u:0.4,t:0.3,b:0.3 SEED=7);;
    p*)   L=("LOAD_SPEC=P300r${load#p}" LONG_MIN=50 MIX=u:0.4,t:0.3,b:0.3 SEED=7);;
    *) echo "unknown load $load"; continue;;
  esac
  env "${COMMON[@]}" "${X[@]}" "${L[@]}" LABEL=$label GPU=$GPU PORT=$PORT "$ROOT/tools/record" "$ROOT/bench/scripts/omni-colocate.sh" 2>&1 | tail -n 2
done

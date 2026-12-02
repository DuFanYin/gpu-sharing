## Record

End-to-end comparison for the upstream PR draft (preempt-reserve): after = main 0781f0f9a + the uncommitted changes in the working tree (worktree draft-preempt-reserve); no controller injected.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni-wt/draft-preempt-reserve @ 0781f0f9a  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.75},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=0 ELASTIC=0 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0           118.3    83.1   114.5   118.3
   a64    a  64/64          0/0           134.3   111.4   117.9   134.3
```

Service log: Preempting request lines: 0; Preemption reserve enabled: 1.

**Superseded**: this set used the code from before the independent review (it reserved too little during chunked prefill; fixed). The final evidence is `20261117-105232-…-pr-reserve-before2 / after2`.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.

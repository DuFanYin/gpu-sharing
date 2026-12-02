## Record

End-to-end comparison for the upstream PR draft (preempt-reserve) (the set with the final code): before = main 0781f0f9a; no controller injected.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ 0781f0f9a  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.75},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=0 ELASTIC=0 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  35/48         13/0            82.3    78.5    81.3    82.3
   a64    a  50/64         14/0           126.2    90.2   124.0   126.2
```

Service log: Preempting request: 27; Preemption reserve enabled: 0; Preemption reserve: holding: 0. The before and after sets ran at the same time on GPU 0 / GPU 2.

**Superseded**: the code was changed again after the second review round (the eligible KV managers are now picked by an exact type check; log wording). The final set is `20261117-110947-omni-colocate-pr-reserve-before3` / `-after3`.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.

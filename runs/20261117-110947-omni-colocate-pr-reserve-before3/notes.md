## Record

End-to-end comparison for the upstream PR draft (preempt-reserve) (final code; this is the set the final version rests on): before = main 0781f0f9a; no controller injected.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ 0781f0f9a  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.75},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=0 ELASTIC=0 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  35/48         13/0           100.6    78.7    81.5   100.6
   a64    a  49/64         15/0           110.8    83.5   110.3   110.8
```

Service log: Preempting request: 28; Preemption reserve enabled: 0; admission held: 0. The before and after sets ran at the same time on GPU 0 / GPU 2.

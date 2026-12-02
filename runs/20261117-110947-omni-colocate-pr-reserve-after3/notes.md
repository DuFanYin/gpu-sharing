## Record

End-to-end comparison for the upstream PR draft (preempt-reserve) (final code; this is the set the final version rests on): after = main 0781f0f9a + preempt-reserve.patch (in this directory, sha256 first 12 hex digits: a2d54d008377, uncommitted in the worktree); no controller injected.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni-wt/draft-preempt-reserve @ 0781f0f9a  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.75},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=0 ELASTIC=0 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0           114.6    82.4   111.2   114.6
   a64    a  64/64          0/0           124.1   111.5   121.2   124.1
```

Service log: Preempting request: 0; Preemption reserve enabled: 1; admission held: 6. The before and after sets ran at the same time on GPU 0 / GPU 2.

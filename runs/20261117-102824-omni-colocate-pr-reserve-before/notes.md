## Record

End-to-end comparison for the upstream PR draft (preempt-reserve): before = vLLM-Omni main 0781f0f9a; no controller injected.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ 0781f0f9a  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.75},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=0 ELASTIC=0 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  34/48         14/0            81.7    78.5    80.6    81.7
   a64    a  50/64         14/0           122.2    88.1   119.8   122.2
```

Service log: Preempting request lines: 28; Preemption reserve enabled: 0.

**Superseded**: this set used the code from before the independent review (it reserved too little during chunked prefill; fixed), and the code changed in two more rounds after that. The final set is `20261117-110947-omni-colocate-pr-reserve-before3` / `-after3`.

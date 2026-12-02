## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.70,0.20,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.70,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.20},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            87.4    79.7    85.2    87.4
   a64    a  62/64          2/0           118.1   106.8   110.1   118.1
   b32    b  32/32          0/0            36.2    22.0    34.7    36.1
   b48    b  48/48          0/0            54.1    31.6    51.6    54.1
   t32    t  32/32          0/0            75.5    41.7    69.7    75.5
   t64    t  64/64          0/0           150.4    76.7   139.4   150.4
   m64    a  32/32          0/0           110.3   104.3   108.4   110.3
   m64    b  32/32          0/0           110.3    34.2    61.9    64.9
```

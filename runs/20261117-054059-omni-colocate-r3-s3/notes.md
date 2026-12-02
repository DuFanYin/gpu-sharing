## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.70,0.20,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.70,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.20},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=0 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            97.1    91.9    95.0    97.0
   a64    a  62/64          2/0           107.9   103.5   106.7   107.9
   b32    b  32/32          0/0            36.4    21.6    35.1    36.4
   b48    b  48/48          0/0            53.7    30.9    51.4    53.7
   t32    t  32/32          0/0            75.2    41.6    69.5    75.2
   t64    t  64/64          0/0           150.2    76.5   139.1   150.2
   m64    a  32/32          0/0           107.4   101.9   105.1   107.4
   m64    b  32/32          0/0           107.4    34.6    61.7    63.9
```

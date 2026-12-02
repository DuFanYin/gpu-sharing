## E6 record (written up on 11-17)

E6 elastic v4: v3 + actively grow back when below the base + priority (talker first; return by draining even when busy).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_BASE=thinker=7.38,talker=5.83 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            92.2    87.5    90.6    92.2
   a64    a  64/64          0/0           105.7   101.1   103.9   105.7
   b32    b  32/32          0/0            27.4    23.3    27.3    27.4
   b48    b  48/48          0/0            42.3    29.6    42.2    42.3
   t32    t  32/32          0/0            42.9    32.5    42.8    42.9
   t64    t  64/64          0/0            82.6    50.2    82.3    82.5
   m64    a  30/32          2/0            96.8    91.7    94.9    96.8
   m64    b  32/32          0/0            96.8    28.4    53.3    53.5

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

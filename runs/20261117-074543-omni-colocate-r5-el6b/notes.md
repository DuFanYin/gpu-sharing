## E6 record (written up on 11-17)

E6 elastic v6: activations go into the ledger (each stage reserves by the growth of its own reserved memory: Thinker 4.5 / Talker 1.5 / Code2Wav 2 GiB; reserve 0.75 GiB) (too conservative: heavy preemption in the a bursts).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT=thinker=4.5,talker=1.5,code2wav=2 ELASTIC_BASE=thinker=7.38,talker=5.83 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  33/48         15/0            84.7    81.6    83.2    84.7
   a64    a  48/64         16/0           129.9    92.0   123.9   129.9
   b32    b  32/32          0/0            33.5    22.5    33.1    33.5
   b48    b  48/48          0/0            48.4    29.4    46.7    48.4
   t32    t  32/32          0/0            61.4    36.1    56.4    61.4
   t64    t  64/64          0/0           122.2    64.1   110.8   122.2
   m64    a  29/32          3/0           108.7   105.4   108.0   108.7
   m64    b  28/32          4/0           108.7    25.9    41.3    57.4

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

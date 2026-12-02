## E6 record (written up on 11-17)

E6 elastic v5: v4 + a stage that is short first clears its own cache + restoring the base also posts a demand (which only triggers cache clearing) + reserve 2 GiB (worse: Talker OOM).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_BASE=thinker=7.38,talker=5.83 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  44/48          4/0            97.6    90.9    94.4    97.6
   a64    a  51/64         13/0           103.2    97.8   101.1   103.2
   b32    b  32/32          0/0            27.2    21.9    27.0    27.2
   b48    b  14/48          0/34           21.1    14.3    19.9    20.3
   t32    t  32/32          0/0            37.8    28.2    37.8    37.8
   t64    t  64/64          0/0            71.2    52.8    71.1    71.2
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5 

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

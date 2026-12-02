## E6 record (written up on 11-17)

E6 elastic v5: v4 + a stage that is short first clears its own cache + restoring the base also posts a demand (which only triggers cache clearing) + reserve 2 GiB (worse: Talker OOM).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_BASE=thinker=7.38,talker=5.83 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  45/48          3/0            96.8    89.9    92.7    96.8
   a64    a  45/64         19/0           102.4    96.9   100.2   102.4
   b32    b   1/32          0/31           11.0     9.9     9.9     9.9
   b48    b   0/48          0/48            0.4 
   t32    t  32/32          0/0            37.0    28.0    37.0    37.0
   t64    t  64/64          0/0            71.1    52.5    71.0    71.1
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5 

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

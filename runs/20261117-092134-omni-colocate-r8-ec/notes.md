## E6 record (written up on 11-17)

E6 elastic v8 (the final E6 version): v7 + a stage below its base still lends when idle (it no longer posts a restore demand) + clear caches only when another stage is really short, at most once every 5 s per process.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=talker,thinker ELASTIC_RESERVE_GIB=3 ELASTIC_TRIM_MIB=256`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            90.9    87.6    89.8    90.9
   a64    a  64/64          0/0           118.5   111.9   115.6   118.5
   b32    b  32/32          0/0            35.2    25.4    34.9    35.2
   b48    b  48/48          0/0            45.1    30.6    44.7    45.1
   t32    t  32/32          0/0            48.2    31.5    44.9    48.2
   t64    t  64/64          0/0            95.0    59.4    90.1    95.0
   m64    a  32/32          0/0           107.3   101.1   106.3   107.3
   m64    b  32/32          0/0           107.3    31.8    67.6    69.0

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 1815 blocks, floor 181 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 34865 blocks, floor 3486 blocks, 20 segments, 8 MiB physical chunks
```

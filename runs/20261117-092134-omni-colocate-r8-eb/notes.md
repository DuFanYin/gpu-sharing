## E6 record (written up on 11-17)

E6 elastic v8 (the final E6 version): v7 + a stage below its base still lends when idle (it no longer posts a restore demand) + clear caches only when another stage is really short, at most once every 5 s per process.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=talker,thinker ELASTIC_RESERVE_GIB=3 ELASTIC_TRIM_MIB=256`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            99.4    93.8    96.4    99.4
   a64    a  64/64          0/0           137.4   111.0   113.9   137.4
   b32    b  32/32          0/0            33.5    24.7    33.1    33.5
   b48    b  48/48          0/0            45.6    30.3    45.5    45.6
   t32    t  32/32          0/0            44.0    32.9    44.0    44.0
   t64    t  64/64          0/0            89.0    50.9    82.0    89.0
   m64    a  32/32          0/0           104.2    97.2   103.3   104.1
   m64    b  32/32          0/0           104.2    29.1    58.3    58.7

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 1815 blocks, floor 181 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 34865 blocks, floor 3486 blocks, 20 segments, 8 MiB physical chunks
```

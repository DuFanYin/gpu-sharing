## E6 record (written up on 11-17)

E6 round-6 elastic: the v4 strategy (reserve 3 GiB, no per-stage activation reservation) + Talker admission control (max growth over the last 32 requests); base Thinker 7.38 / Talker 5.83 GiB.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=7.38,talker=5.83 ELASTIC_PRIORITY=talker,thinker ELASTIC_RESERVE_GIB=3`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0           115.9    83.6   115.2   115.9
   a64    a  64/64          0/0           132.4   111.0   121.2   132.4
   b32    b  32/32          0/0            28.6    22.5    28.6    28.6
   b48    b  48/48          0/0            43.9    27.4    43.3    43.9
   t32    t  32/32          0/0            46.8    25.6    46.8    46.8
   t64    t  64/64          0/0            93.0    51.3    88.8    93.0
   m64    a  27/32          5/0           118.4    83.9   115.1   118.4
   m64    b  31/32          1/0           118.4    24.8    88.1    90.0

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

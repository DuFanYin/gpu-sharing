## E6 record (written up on 11-17)

I3 (strategy version v9): v8 + drop Code2Wav's CUDA graphs when it has been idle for 5 s and someone is waiting for memory, and re-capture when the upstream Talker has requests (priority code2wav > talker > thinker). The run used strategy version v9 (controller code sha256 first 12 hex digits: 61b73fa7293e); the final version is bench/scripts/lib/elastic_omni/.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a8 t32 a8 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=code2wav,talker,thinker ELASTIC_RESERVE_GIB=3 ELASTIC_TRIM_MIB=256`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
    a8    a  16/16          0/0            34.7    33.3    35.6    35.8
   t32    t  32/32          0/0            38.3    26.7    38.2    38.3
    a8    a  16/16          0/0            35.8    33.3    35.6    35.8

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 1815 blocks, floor 181 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 34865 blocks, floor 3486 blocks, 20 segments, 8 MiB physical chunks
```

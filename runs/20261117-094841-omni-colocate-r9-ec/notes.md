## E6 / I3 record

I3 (strategy version v9): v8 + drop Code2Wav's CUDA graphs when it has been idle for 5 s and someone is waiting for memory, and re-capture when the upstream Talker has requests (priority code2wav > talker > thinker). The run used strategy version v9 (controller code sha256 first 12 hex digits: 61b73fa7293e, taken from a copy saved after the run started); the final version is bench/scripts/lib/elastic_omni/.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=code2wav,talker,thinker ELASTIC_RESERVE_GIB=3 ELASTIC_TRIM_MIB=256 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            94.0    88.2    91.2    94.0
   a64    a  64/64          0/0           111.7   103.5   108.2   111.6
   b32    b  32/32          0/0            34.9    24.0    34.4    34.9
   b48    b  48/48          0/0            45.2    31.1    44.9    45.2
   t32    t  32/32          0/0            38.6    26.4    38.5    38.6
   t64    t  64/64          0/0            78.9    47.7    78.7    78.9
   m64    a  32/32          0/0           147.4   130.1   139.5   147.4
   m64    b  32/32          0/0           147.4    59.3   106.6   110.2
```

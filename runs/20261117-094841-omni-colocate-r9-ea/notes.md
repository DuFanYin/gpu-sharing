## E6 / I3 record

I3 (strategy version v9): v8 + drop Code2Wav's CUDA graphs when it has been idle for 5 s and someone is waiting for memory, and re-capture when the upstream Talker has requests (priority code2wav > talker > thinker). The run used strategy version v9 (controller code sha256 first 12 hex digits: 61b73fa7293e, taken from a copy saved after the run started); the final version is bench/scripts/lib/elastic_omni/.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=code2wav,talker,thinker ELASTIC_RESERVE_GIB=3 ELASTIC_TRIM_MIB=256 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            97.6    91.8    94.9    97.6
   a64    a  64/64          0/0           125.1   107.9   111.3   125.1
   b32    b  32/32          0/0            38.9    26.0    38.5    38.9
   b48    b  48/48          0/0            46.5    29.9    45.6    46.4
   t32    t  32/32          0/0            38.3    26.2    38.2    38.3
   t64    t  64/64          0/0            76.9    46.8    76.8    76.9
   m64    a  32/32          0/0           101.4    95.3   100.9   101.4
   m64    b  32/32          0/0           101.4    26.3    57.7    58.4
```

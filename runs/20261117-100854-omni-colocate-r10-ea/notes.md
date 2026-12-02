## E6 / I3 record

v10: v9 (I3) + cancel stale drains + reclaim by preemption cost (a stage that can replay gets "squeezed" in priority reclaim) + without an activation reservation, the ledger counts only the reserve. The run used strategy version v10; the final version is bench/scripts/lib/elastic_omni/.

- `elastic-lib: 9cdf46544e2c`
- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra: `
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_BASE=thinker=2.66,talker=10.64 ELASTIC_PRIORITY=code2wav,talker,thinker ELASTIC_RESERVE_GIB=3 ELASTIC_TRIM_MIB=256 `

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            92.9    88.1    91.2    92.8
   a64    a  64/64          0/0           118.8   113.3   115.9   118.8
   b32    b  32/32          0/0            33.7    23.5    33.6    33.7
   b48    b  48/48          0/0            48.0    31.4    47.2    48.0
   t32    t  32/32          0/0            39.2    28.7    39.2    39.2
   t64    t  64/64          0/0            71.8    51.8    71.7    71.8
   m64    a  32/32          0/0            97.9    92.5    96.6    97.8
   m64    b  32/32          0/0            97.9    26.6    50.0    51.0
```

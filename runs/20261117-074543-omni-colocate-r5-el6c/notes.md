## E6 record (written up on 11-17)

E6 elastic v6: activations go into the ledger (each stage reserves by the growth of its own reserved memory: Thinker 4.5 / Talker 1.5 / Code2Wav 2 GiB; reserve 0.75 GiB) (too conservative: heavy preemption in the a bursts).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT=thinker=4.5,talker=1.5,code2wav=2 ELASTIC_BASE=thinker=7.38,talker=5.83 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  34/48         14/0            85.5    81.2    83.3    85.5
   a64    a  48/64         16/0           133.1    96.5   129.4   133.0
   b32    b  32/32          0/0            33.8    22.9    33.1    33.8
   b48    b  48/48          0/0            48.1    30.5    47.3    48.1
   t32    t  32/32          0/0            56.1    30.2    50.3    56.1
   t64    t  64/64          0/0           109.5    60.7   101.1   109.5
   m64    a  28/32          4/0           105.0   100.6   103.1   105.0
   m64    b  30/32          2/0           105.0    27.2    48.0    59.5

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

## E6 record (written up on 11-17)

E6 round-6 static control: S3 (0.70 / 0.20 / 0.05) + Talker admission control; the controller only records and does not lend or return (ELASTIC_MODE=trace); KV is committed all at once.

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.70,0.20,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.70,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.20},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=1 ELASTIC_ACT_DEFAULT_GIB=0 ELASTIC_ADMIT=talker ELASTIC_MODE=trace ELASTIC_PRIORITY=talker,thinker ELASTIC_RESERVE_GIB=3`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            96.9    91.6    93.1    96.9
   a64    a  64/64          0/0           141.5   108.2   133.8   141.5
   b32    b  32/32          0/0            36.4    22.4    34.9    36.3
   b48    b  48/48          0/0            53.9    31.1    51.3    53.9
   t32    t  32/32          0/0            75.8    41.8    70.0    75.8
   t64    t  64/64          0/0           151.3    77.1   140.1   151.3
   m64    a  32/32          0/0           109.2   104.2   106.7   109.2
   m64    b  32/32          0/0           109.2    33.3    61.1    63.2

thinker: capacity 1818 blocks (2.663 GiB), 1536 KiB per block, base 1818 blocks, floor 181 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 34850 blocks (10.635 GiB), 320 KiB per block, base 34850 blocks, floor 3485 blocks, 20 segments, 8 MiB physical chunks
```

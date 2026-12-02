## E6 record (written up on 11-17)

E6 first elastic round, v1: v0 + two-way lend / return (shrinking by draining).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.80,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `load: N=1 CONC=0 BURSTS=a48 a64 b16 b32 b48 m48 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MEMTRACE=1 ELASTIC=1 ELASTIC_BASE=thinker=7.38,talker=5.83`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            93.8    90.5    92.8    93.8
   a64    a  64/64          0/0           109.3   101.4   105.9   109.3
   b16    b  16/16          0/0            21.3    14.3    21.2    21.3
   b32    b  32/32          0/0            39.3    23.2    37.6    39.3
   b48    b  48/48          0/0            58.7    33.7    56.7    58.6
   m48    a  24/24          0/0            95.9    88.8    93.0    95.8
   m48    b  24/24          0/0            95.9    33.6    58.7    61.1
   m64    a  32/32          0/0           108.4   103.0   107.0   108.3
   m64    b  32/32          0/0           108.4    41.3    63.2    66.3

thinker: capacity 8281 blocks (12.13 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.70,0.20,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.70,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.20},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b16 b32 b48 m48 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            93.8    91.2    92.9    93.8
   a64    a  62/64          2/0           115.3   110.2   113.0   115.3
   b16    b  16/16          0/0            18.9    13.7    18.4    18.9
   b32    b  32/32          0/0            35.7    21.7    34.7    35.7
   b48    b  48/48          0/0            55.0    31.3    52.2    55.0
   m48    a  24/24          0/0            86.9    81.5    86.4    86.9
   m48    b  24/24          0/0            86.9    27.2    46.8    48.3
   m64    a  32/32          0/0           108.1   104.3   107.9   108.1
   m64    b  32/32          0/0           108.1    33.9    63.2    64.8
```

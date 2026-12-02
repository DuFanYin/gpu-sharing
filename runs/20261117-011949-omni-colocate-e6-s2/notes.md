## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.72,0.18,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.72,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.18},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b16 b32 b48 m48 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            91.2    85.8    88.4    91.2
   a64    a  50/64         14/0           101.8    98.0    99.6   101.8
   b16    b  16/16          0/0            15.6    13.4    15.6    15.6
   b32    b  32/32          0/0            31.2    21.7    30.5    31.2
   b48    b  48/48          0/0            46.8    29.3    46.1    46.8
   m48    a  24/24          0/0            82.5    79.4    81.4    82.4
   m48    b  24/24          0/0            82.5    24.0    39.4    40.1
   m64    a  32/32          0/0           101.2    96.0    98.4   101.2
   m64    b  32/32          0/0           101.2    28.1    51.9    53.2
```

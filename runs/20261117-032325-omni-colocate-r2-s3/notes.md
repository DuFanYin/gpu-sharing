## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.70,0.20,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.70,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.20},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            95.0    90.3    93.7    95.0
   a64    a  62/64          2/0           113.8   110.5   112.8   113.8
   b32    b  32/32          0/0            36.4    23.1    34.6    36.4
   b48    b  48/48          0/0            53.8    31.1    51.1    53.8
   t32    t  32/32          0/0            75.3    41.7    69.6    75.3
   t64    t  64/64          0/0           150.6    76.8   139.5   150.6
   m64    a  32/32          0/0           106.3   102.7   105.0   106.3
   m64    b  32/32          0/0           106.3    33.6    60.0    62.2
```

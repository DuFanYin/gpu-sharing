## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.72,0.18,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.72,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.18},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b32 b48 t32 t64 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MAX_TOKENS_T=512 MEMTRACE=1 ELASTIC=0 ELASTIC_PRIORITY=talker,thinker`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            90.7    86.0    89.8    90.7
   a64    a  50/64         14/0           104.8   101.6   103.6   104.8
   b32    b   0/32          0/32            1.2 
   b48    b   0/48          0/48            0.3 
   t32    t   0/32          0/32            0.2 
   t64    t   0/64          0/64            0.4 
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5
```

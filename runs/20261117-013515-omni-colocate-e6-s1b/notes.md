## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 3  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.75,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.15},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b16 b32 b48 m48 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  34/48         14/0            81.4    76.8    79.9    81.4
   a64    a  50/64         14/0           121.0    87.9   120.5   121.0
   b16    b   0/16          0/16            5.9 
   b32    b   0/32          0/32            0.3 
   b48    b   0/48          0/48            0.4 
   m48    a   0/24          0/24            0.4 
   m48    b   0/24          0/24            0.4 
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5
```

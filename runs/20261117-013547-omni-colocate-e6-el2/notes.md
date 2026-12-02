## E6 record (written up on 11-17)

E6 elastic v2: v1 + reserve only VA at startup, plus a floor of pages; the control logic runs before the engine step; return after 2 s idle, lowest-numbered blocks first; "requests queued" also counts as short (this rule took queuing for compute as a KV shortage and led to OOM).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.85,0.24,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `ovr: {"0":{"devices":"0","gpu_memory_utilization":0.85,"max_model_len":16384},"1":{"devices":"0","gpu_memory_utilization":0.24},"2":{"devices":"0","gpu_memory_utilization":0.05}}`
- `load: N=1 CONC=0 BURSTS=a48 a64 b16 b32 b48 m48 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MEMTRACE=1 ELASTIC=1 ELASTIC_BASE=thinker=7.38,talker=5.83`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  48/48          0/0            94.7    90.2    93.1    94.7
   a64    a  64/64          0/0           113.5   107.4   111.3   113.5
   b16    b  16/16          0/0            13.8    13.4    13.7    13.8
   b32    b   0/32          0/32            9.6 
   b48    b   0/48          0/48            0.4 
   m48    a   0/24          0/24            0.4 
   m48    b   0/24          0/24            0.4 
   m64    a   0/32          0/32            0.5 
   m64    b   0/32          0/32            0.5 

thinker: capacity 11547 blocks (16.915 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 47302 blocks (14.435 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

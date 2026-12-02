## E6 record (written up on 11-17)

E6 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `load: N=1 CONC=0 BURSTS=a48 a64 b16 b32 b48 m48 m64 GAP=10 LONG=150 MAX_TOKENS=512 MAX_TOKENS_B=64 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
   a48    a  34/48         14/0            79.3    73.9    77.6    79.3
   a64    a  51/64         13/0           127.9    90.6   126.3   127.8
   b16    b   0/16          0/16            1.3 
   b32    b   0/32          0/32            0.2 
   b48    b   0/48          0/48            0.4 
   m48    a   0/24          0/24            0.3 
   m48    b   0/24          0/24            0.3 
   m64    a   0/32          0/32            0.4 
   m64    b   0/32          0/32            0.4
```

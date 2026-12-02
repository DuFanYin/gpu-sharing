E5 (report/4-elastic-memory.md). The exit=1 at the end of output.txt is the return value of the script's last-line grep not matching OOM (`|| true` has since been added); not a failure.

```
burst      ok  wall s   p50 s   p90 s   max s audio MB/req
   32  32/32     64.8    62.1    64.6    64.8         7.18
   48  35/48    102.3    81.5    83.3   102.3         7.04
   64  50/64    122.0    89.6   120.9   122.0         7.19
```

## E6 record (written up on 11-17)

E5 static control (no controller injected).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 0  utils: 0.75,0.15,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `load: N=1 CONC=0 BURSTS=32 48 64 GAP=10 LONG=150 MAX_TOKENS=512 MEMTRACE=1 ELASTIC=0`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
    32    a  32/32          0/0            64.8    62.1    64.6    64.8
    48    a  35/48         13/0           102.3    81.5    83.3   102.3
    64    a  50/64         14/0           122.0    89.6   120.9   122.0
```

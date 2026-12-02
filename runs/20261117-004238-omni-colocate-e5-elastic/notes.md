E5 (report/4-elastic-memory.md). The exit=1 at the end of output.txt is the return value of the script's last-line grep not matching OOM (`|| true` has since been added); not a failure.

```
burst      ok  wall s   p50 s   p90 s   max s audio MB/req
   32  32/32     64.5    62.2    63.7    64.5         7.16
   48  48/48     97.1    92.9    96.0    97.1         7.36
   64  64/64    111.3   107.3   110.1   111.3         7.17

thinker: capacity 5038 blocks (7.38 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 50416 blocks (15.386 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks

Events (relative to the start of the first burst):
   -122.13 s thinker  start           {"stage": "thinker", "cap": 5038, "bpb": 1572864, "base": 5038, "floor": 503, "segments": 48, "kv_gib": 7.38, "chunk_mib": 8, "mode": "elastic"}
    -49.20 s talker   start           {"stage": "talker", "cap": 50416, "bpb": 327680, "base": 19103, "floor": 1910, "segments": 20, "kv_gib": 15.386, "chunk_mib": 8, "mode": "elastic"}
    -49.13 s talker   startup_shrunk  {"to_blocks": 19103, "freed_gib": 9.406, "unmap_ms": 67.9, "drain_s": 0.004}
    +32.77 s talker   demand          {"usage": 0.851, "need_gib": 1.0, "free_gib": 2.37}
    +32.80 s thinker  shrink_begin    {"usage": 0.0, "from": 5038, "to": 4654, "ask_gib": 0.127, "will_free_gib": 0.188, "pending": 0, "reclaim": false}
    +32.85 s thinker  shrunk          {"to_blocks": 4654, "freed_gib": 0.188, "unmap_ms": 1.9, "drain_s": 0.051}
    +32.89 s talker   grew            {"usage": 0.851, "free_gib": 2.56, "to_blocks": 22379, "mapped_gib": 1.0, "map_ms": 10.7}
    +80.29 s talker   demand          {"usage": 0.886, "need_gib": 1.008, "free_gib": 1.56}
    +80.32 s thinker  shrink_begin    {"usage": 0.171, "from": 4654, "to": 3950, "ask_gib": 0.949, "will_free_gib": 1.039, "pending": 0, "reclaim": false}
    +80.42 s thinker  shrunk          {"to_blocks": 3950, "freed_gib": 1.039, "unmap_ms": 37.8, "drain_s": 0.062}
    +80.48 s thinker  shrink_begin    {"usage": 0.206, "from": 3950, "to": 3246, "ask_gib": 0.949, "will_free_gib": 1.031, "pending": 0, "reclaim": false}
    +80.59 s thinker  shrunk          {"to_blocks": 3246, "freed_gib": 1.031, "unmap_ms": 63.5, "drain_s": 0.053}
    +80.65 s thinker  shrink_begin    {"usage": 0.26, "from": 3246, "to": 2542, "ask_gib": 0.949, "will_free_gib": 1.031, "pending": 0, "reclaim": false}
    +80.77 s thinker  shrunk          {"to_blocks": 2542, "freed_gib": 1.031, "unmap_ms": 65.6, "drain_s": 0.054}
    +80.98 s talker   grew            {"usage": 0.978, "free_gib": 4.66, "to_blocks": 25655, "mapped_gib": 1.008, "map_ms": 41.1}
    +81.35 s talker   grew            {"usage": 0.864, "free_gib": 3.65, "to_blocks": 28931, "mapped_gib": 0.992, "map_ms": 46.4}
   +123.95 s talker   grew            {"usage": 0.85, "free_gib": 2.63, "to_blocks": 32207, "mapped_gib": 0.992, "map_ms": 17.8}
   +190.32 s talker   demand          {"usage": 0.885, "need_gib": 1.008, "free_gib": 1.63}
   +201.08 s thinker  demand          {"usage": 0.861, "need_gib": 1.0, "free_gib": 1.6}
   +205.36 s thinker  shrink_begin    {"usage": 0.0, "from": 2542, "to": 1902, "ask_gib": 0.906, "will_free_gib": 0.938, "pending": 0, "reclaim": false}
   +205.42 s thinker  shrunk          {"to_blocks": 1902, "freed_gib": 0.938, "unmap_ms": 7.8, "drain_s": 0.051}
   +205.47 s thinker  shrink_begin    {"usage": 0.0, "from": 1902, "to": 1262, "ask_gib": 0.906, "will_free_gib": 0.938, "pending": 0, "reclaim": false}
   +205.50 s talker   grew            {"usage": 0.926, "free_gib": 2.54, "to_blocks": 35483, "mapped_gib": 1.008, "map_ms": 16.6}
   +205.53 s thinker  shrunk          {"to_blocks": 1262, "freed_gib": 0.938, "unmap_ms": 7.6, "drain_s": 0.051}
   +209.51 s talker   demand          {"usage": 0.85, "need_gib": 1.0, "free_gib": 2.47}
   +209.52 s thinker  shrink_begin    {"usage": 0.0, "from": 1262, "to": 1198, "ask_gib": 0.031, "will_free_gib": 0.094, "pending": 0, "reclaim": false}
   +209.58 s thinker  shrunk          {"to_blocks": 1198, "freed_gib": 0.094, "unmap_ms": 1.2, "drain_s": 0.05}
   +209.63 s thinker  shrink_begin    {"usage": 0.0, "from": 1198, "to": 1134, "ask_gib": 0.031, "will_free_gib": 0.094, "pending": 0, "reclaim": false}
   +209.66 s talker   grew            {"usage": 0.85, "free_gib": 2.56, "to_blocks": 38759, "mapped_gib": 1.0, "map_ms": 30.4}
   +209.68 s thinker  shrunk          {"to_blocks": 1134, "freed_gib": 0.094, "unmap_ms": 1.5, "drain_s": 0.05}
   +241.64 s talker   demand          {"usage": 0.85, "need_gib": 1.008, "free_gib": 1.66}
   +241.69 s thinker  shrink_begin    {"usage": 0.0, "from": 1134, "to": 503, "ask_gib": 0.851, "will_free_gib": 0.922, "pending": 0, "reclaim": false}
   +241.75 s thinker  shrunk          {"to_blocks": 503, "freed_gib": 0.922, "unmap_ms": 8.2, "drain_s": 0.052}
   +241.81 s talker   grew            {"usage": 0.85, "free_gib": 2.58, "to_blocks": 42035, "mapped_gib": 1.008, "map_ms": 37.0}
   +274.28 s talker   demand          {"usage": 0.85, "need_gib": 0.984, "free_gib": 1.57}

        ---------------- talker ----------------  ---------------- thinker ----------------
burst   blocks max/min         used max  preempt  blocks max/min          used max  preempt
   32      22379/19103            18240        0       5038/4654              1484        0
   48      32207/22379            26976        0       4654/2542              2011        0
   64      42035/32207            36093        0       2542/503               2444        0
```

## E6 record (written up on 11-17)

E5: controller v0 (commit everything at the large budget first, then shrink to the base; reserve 1.5 GiB; Talker base 5.83 GiB).

- `image: omni-dev:v0.33.0  src: <src>/vllm-omni @ d64649c41  model: Qwen/Qwen3-Omni-30B-A3B-Instruct  gpu: 2  utils: 0.75,0.25,0.05  deploy: bench/omni/deploy/qwen3-omni-pr9584.yaml  extra:`
- `load: N=1 CONC=0 BURSTS=32 48 64 GAP=10 LONG=150 MAX_TOKENS=512 MEMTRACE=1 ELASTIC=1 ELASTIC_BASE=talker=5.83`

```
 burst kind      ok fail(preempt/other)  wall s   p50 s   p90 s   max s
    32    a  32/32          0/0            64.5    62.2    63.7    64.5
    48    a  48/48          0/0            97.1    92.9    96.0    97.1
    64    a  64/64          0/0           111.3   107.3   110.1   111.3

thinker: capacity 5038 blocks (7.38 GiB), 1536 KiB per block, base 5038 blocks, floor 503 blocks, 48 segments, 8 MiB physical chunks

talker: capacity 50416 blocks (15.386 GiB), 320 KiB per block, base 19103 blocks, floor 1910 blocks, 20 segments, 8 MiB physical chunks
```

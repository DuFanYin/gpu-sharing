## Record

Follow-up experiment for the second-round review (r15): final Ebb, `ELASTIC_HI=0.75` (default 0.85). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbh75, load=orig).

```
 burst r15-eh75 ok r15-eh75 wall s
   a48    48/48              92–92
   a64    64/64            114–114
   b32    32/32              34–34
   b48    48/48              46–46
   t32    32/32              40–40
   t64    64/64              77–77
   m64    64/64            105–105
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 10, 'a64': 52, 'b32': 0, 'b48': 0, 't32': 1, 't64': 3, 'm64': 171}.

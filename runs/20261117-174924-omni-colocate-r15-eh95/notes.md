## Record

Follow-up experiment for the second-round review (r15): final Ebb, `ELASTIC_HI=0.95` (default 0.85). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbh95, load=orig).

```
 burst r15-eh95 ok r15-eh95 wall s
   a48    48/48              93–93
   a64    64/64            115–115
   b32    32/32              34–34
   b48    48/48              48–48
   t32    32/32              39–39
   t64    64/64              73–73
   m64    64/64            119–119
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 11, 'a64': 144, 'b32': 0, 'b48': 0, 't32': 2, 't64': 3, 'm64': 174}.

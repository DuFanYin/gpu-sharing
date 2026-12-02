## Record

Follow-up experiment for the second-round review (r15). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbrcp, load=orig).

```
 burst r15-ercc ok r15-ercc wall s
   a48    48/48              97–97
   a64    64/64            109–109
   b32    32/32              31–31
   b48    48/48              45–45
   t32    32/32              39–39
   t64    64/64              77–77
   m64    64/64              98–98
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 2, 't64': 7, 'm64': 37}.

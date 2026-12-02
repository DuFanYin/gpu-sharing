## Record

Follow-up experiment for the second-round review (r15): final Ebb, `ELASTIC_RESERVE_GIB=2` (default 3). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbr2, load=orig).

```
 burst r15-er2 ok   r15-er2 wall s
   a48    48/48              92–92
   a64    64/64            118–118
   b32    32/32              33–33
   b48    48/48              47–47
   t32    32/32              39–39
   t64    64/64              72–72
   m64    64/64            104–104
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 0, 'a64': 105, 'b32': 0, 'b48': 0, 't32': 2, 't64': 4, 'm64': 42}.

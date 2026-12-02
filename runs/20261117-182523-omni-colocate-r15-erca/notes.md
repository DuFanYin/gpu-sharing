## Record

Follow-up experiment for the second-round review (r15). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbrcp, load=orig).

```
 burst r15-erca ok r15-erca wall s
   a48    48/48              92–92
   a64    64/64              99–99
   b32    32/32              32–32
   b48    48/48              47–47
   t32    32/32              39–39
   t64    64/64              76–76
   m64    64/64            103–103
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 1, 't64': 3, 'm64': 40}.

## Record

Follow-up experiment for the second-round review (r15): final Ebb without Talker admission (`ELASTIC_ADMIT` unset, otherwise same as v10). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbna, load=orig).

```
 burst r15-dna ok   r15-dna wall s
   a48    48/48              95–95
   a64    64/64            113–113
   b32    32/32              35–35
   b48    48/48              47–47
   t32    32/32              39–39
   t64    64/64              77–77
   m64    64/64            100–100
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 2, 'a64': 117, 'b32': 0, 'b48': 0, 't32': 1, 't64': 4, 'm64': 36}.

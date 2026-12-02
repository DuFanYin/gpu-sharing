## Record

Follow-up experiment for the review rounds (r15 / r16): final Ebb: v10 + Code2Wav re-captures once after startup, base = the S1\* KV (Thinker 7.41 / Talker 5.88 GiB, i.e. the vLLM-Omni default split). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=ebbs1, load=orig).

```
 burst r16-eb1b ok r16-eb1b wall s
   a48    48/48              94–94
   a64    64/64            119–119
   b32    32/32              29–29
   b48    48/48              41–41
   t32    32/32              38–38
   t64    64/64              77–77
   m64    64/64            100–100
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 1, 't64': 3, 'm64': 112}.

## Record

Follow-up experiment for the second-round review (r15): static S1 (0.75/0.15/0.05, the vLLM-Omni single-GPU default) + final admission + Code2Wav re-captures once after startup. vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=s1rcp, load=orig).

```
 burst r15-s1b ok   r15-s1b wall s
   a48    48/48            114–114
   a64    64/64            138–138
   b32    32/32              29–29
   b48    48/48              43–43
   t32    32/32              48–48
   t64    64/64              93–93
   m64    64/64            106–106
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}.

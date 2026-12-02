## Record

Follow-up experiment for the second-round review (r15): static 0.72/0.20/0.05 + final admission + Code2Wav re-captures once after startup (giving about 1.9 GiB of the roughly 2.9 GiB saved by the re-capture to the Thinker). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=rcp72, load=orig).

```
 burst r15-a2a ok   r15-a2a wall s
   a48    48/48              94–94
   a64    64/64            133–133
   b32    32/32              31–31
   b48    48/48              46–46
   t32    32/32              57–57
   t64    64/64            109–109
   m64    64/64            102–102
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 1}.

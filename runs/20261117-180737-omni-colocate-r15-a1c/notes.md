## Record

Follow-up experiment for the second-round review (r15): static S3 (0.70/0.20/0.05) + final Talker admission + Code2Wav drops its graphs after startup and captures once more (`ELASTIC_GRAPH_RECAPTURE_AT_START=1`, which clears the roughly 3 GiB of cache left by warmup; Code2Wav 2.21 GiB, staying at 2.36 GiB for the whole run, against 5.25 GiB under S3). vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=rcp, load=orig).

```
 burst r15-a1c ok   r15-a1c wall s
   a48    48/48              91–91
   a64    64/64            134–134
   b32    32/32              36–36
   b48    48/48              53–53
   t32    32/32              75–75
   t64    64/64            155–155
   m64    64/64            108–108
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'a48': 0, 'a64': 0, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}; thinker {'a48': 3, 'a64': 121, 'b32': 0, 'b48': 0, 't32': 0, 't64': 0, 'm64': 0}.

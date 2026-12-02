## Record

Follow-up experiment for the review rounds (r15 / r16): final Ebb: v10 + Code2Wav re-captures once after startup, base = the S1\* KV (Thinker 7.41 / Talker 5.88 GiB, i.e. the vLLM-Omni default split). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=ebbs1, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r16-eb1u  P300r0p4         b        33        33     330.8     330.8       7.1       9.2       0.9      1.52      1.56      2.69
 r16-eb1u  P300r0p4         t        37        37     330.8     330.8      23.5      34.8      0.86       1.1                    
 r16-eb1u  P300r0p4         u        53        53     330.8     330.8      46.9      57.8      0.66      1.24      0.98      2.05
 r16-eb1u       t64         t        64        64      76.0      76.0      47.2      75.9      26.7     64.96                    
 r16-eb1u       u48         u        48        48     107.1     107.1      94.4     102.9      7.54     36.62      8.28     43.63
 r16-eb1u       u64         u        64        64     139.5     139.5     118.5     135.0     16.15     49.06      16.7     61.12
ate-r16-eb1u P300r0p4   n=123 fail=0 | Q1 ttft  0.76 ttfa  1.07 | Q2 ttft  0.85 ttfa  1.60 | Q3 ttft  0.86 ttfa  1.12 | Q4 ttft  0.91 ttfa  1.25
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 30, 'u64': 62, 't64': 3, 'P300r0p4': 0}.

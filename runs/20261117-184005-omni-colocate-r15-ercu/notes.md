## Record

Follow-up experiment for the second-round review (r15). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=ebbrcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ercu  P300r0p4         b        33        33     329.7     329.7       7.0      13.8      0.92      5.38      1.45      5.68
 r15-ercu  P300r0p4         t        37        37     329.7     329.7      22.2      35.2      0.87      6.29                    
 r15-ercu  P300r0p4         u        53        53     329.7     329.7      41.8      54.4      0.65      1.31      0.99      2.46
 r15-ercu       t64         t        64        64      76.7      76.7      51.1      71.3     28.37     54.18                    
 r15-ercu       u48         u        48        48     100.1     100.1      92.7      97.4     10.95     37.77     13.72      39.5
 r15-ercu       u64         u        64        64     134.5     134.5     112.2     133.2     27.35     47.22     27.98     77.15
ate-r15-ercu P300r0p4   n=123 fail=0 | Q1 ttft  0.83 ttfa  1.12 | Q2 ttft  0.85 ttfa  1.36 | Q3 ttft  0.88 ttfa  1.19 | Q4 ttft  0.92 ttfa  1.40
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 69, 't64': 4, 'P300r0p4': 1}.

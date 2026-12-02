## Record

Follow-up experiment for the second-round review (r15). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=ebbrcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ercv  P300r0p4         b        33        33     332.3     332.3       7.0      12.7      0.92      4.47      1.67      6.46
 r15-ercv  P300r0p4         t        37        37     332.3     332.3      22.9      33.9      0.89      4.16                    
 r15-ercv  P300r0p4         u        53        53     332.3     332.3      44.6      57.9      0.65      1.34       1.0      2.35
 r15-ercv       t64         t        64        64      76.9      76.9      48.6      76.7     27.53     66.53                    
 r15-ercv       u48         u        48        48     107.2     107.2      94.8     106.1      9.77     37.88     10.62     38.79
 r15-ercv       u64         u        64        64     140.7     140.7     113.7     139.3     15.98     59.95      23.2     77.37
ate-r15-ercv P300r0p4   n=123 fail=0 | Q1 ttft  0.81 ttfa  1.14 | Q2 ttft  0.83 ttfa  1.51 | Q3 ttft  0.89 ttfa  1.24 | Q4 ttft  0.92 ttfa  1.39
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 37, 'u64': 68, 't64': 7, 'P300r0p4': 1}.

## Record

Follow-up experiment for the second-round review (r15). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=ebbrcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ercw  P300r0p4         b        33        33     334.6     334.6       7.0      11.2       0.9      3.26      1.54      5.17
 r15-ercw  P300r0p4         t        37        37     334.6     334.6      22.2      32.4      0.86       3.1                    
 r15-ercw  P300r0p4         u        53        53     334.6     334.6      44.2      54.9      0.64      1.31      0.97      1.97
 r15-ercw       t64         t        64        64      75.2      75.2      48.5      69.6     27.39     52.39                    
 r15-ercw       u48         u        48        48     102.0     102.0      90.1      98.6     10.21      36.6     11.33     37.33
 r15-ercw       u64         u        64        64     140.8     140.8     120.0     135.9      30.7     51.77     31.44     52.66
ate-r15-ercw P300r0p4   n=123 fail=0 | Q1 ttft  0.79 ttfa  1.14 | Q2 ttft  0.83 ttfa  1.38 | Q3 ttft  0.87 ttfa  1.19 | Q4 ttft  0.88 ttfa  1.35
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 15, 't64': 3, 'P300r0p4': 0}.

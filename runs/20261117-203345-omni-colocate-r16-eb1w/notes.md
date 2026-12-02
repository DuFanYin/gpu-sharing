## Record

Follow-up experiment for the review rounds (r15 / r16): final Ebb: v10 + Code2Wav re-captures once after startup, base = the S1\* KV (Thinker 7.41 / Talker 5.88 GiB, i.e. the vLLM-Omni default split). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=ebbs1, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r16-eb1w  P300r0p4         b        33        33     331.8     331.8       7.1       9.1      0.91       1.8      1.67      2.97
 r16-eb1w  P300r0p4         t        37        37     331.8     331.8      22.6      34.6      0.88       1.2                    
 r16-eb1w  P300r0p4         u        53        53     331.8     331.8      41.0      59.5      0.66      1.25       1.0       2.1
 r16-eb1w       t64         t        64        64      77.2      77.2      48.4      77.0     27.52     66.02                    
 r16-eb1w       u48         u        48        48     106.9     106.9      92.4      96.8     10.56      36.4     11.57     39.77
 r16-eb1w       u64         u        64        64     136.3     136.3     116.3     133.6      28.2     65.01     28.94     71.24
ate-r16-eb1w P300r0p4   n=123 fail=0 | Q1 ttft  0.83 ttfa  1.13 | Q2 ttft  0.86 ttfa  1.57 | Q3 ttft  0.86 ttfa  1.14 | Q4 ttft  0.91 ttfa  1.33
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 1, 'u64': 19, 't64': 3, 'P300r0p4': 0}.

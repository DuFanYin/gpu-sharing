## Record

Follow-up experiment for the review rounds (r15 / r16): final Ebb: v10 + Code2Wav re-captures once after startup, base = the S1\* KV (Thinker 7.41 / Talker 5.88 GiB, i.e. the vLLM-Omni default split). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=ebbs1, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r16-eb1v  P300r0p4         b        33        33     332.6     332.6       7.2       9.4       0.9      1.55      1.49      2.42
 r16-eb1v  P300r0p4         t        37        37     332.6     332.6      22.4      34.3      0.87      1.07                    
 r16-eb1v  P300r0p4         u        53        53     332.6     332.6      44.3      62.4      0.65      1.22      0.99      2.18
 r16-eb1v       t64         t        64        64      75.0      75.0      46.8      74.9     26.42     63.93                    
 r16-eb1v       u48         u        48        48      99.2      99.2      92.7      96.7     11.02     36.45     12.05      37.6
 r16-eb1v       u64         u        64        64     139.3     139.3     117.3     134.9     28.76     64.84     29.45     67.05
ate-r16-eb1v P300r0p4   n=123 fail=0 | Q1 ttft  0.75 ttfa  1.10 | Q2 ttft  0.85 ttfa  1.49 | Q3 ttft  0.86 ttfa  1.09 | Q4 ttft  0.90 ttfa  1.27
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 4, 't64': 3, 'P300r0p4': 0}.

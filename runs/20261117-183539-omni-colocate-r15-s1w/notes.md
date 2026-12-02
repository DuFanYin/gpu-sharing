## Record

Follow-up experiment for the second-round review (r15): static S1 (0.75/0.15/0.05, the vLLM-Omni single-GPU default) + final admission + Code2Wav re-captures once after startup. vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=s1rcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-s1w  P300r0p4         b        33        33     330.4     330.4       7.2       9.7      0.91      2.47      1.71      2.81
  r15-s1w  P300r0p4         t        37        37     330.4     330.4      23.0      32.0      0.87      1.34                    
  r15-s1w  P300r0p4         u        53        53     330.4     330.4      40.3      58.3      0.68       1.9      1.02      3.06
  r15-s1w       t64         t        64        64      91.9      91.9      55.4      83.8     43.54     72.84                    
  r15-s1w       u48         u        48        48     103.8     103.8      90.4     101.7     24.02     38.58     24.45     39.25
  r15-s1w       u64         u        64        64     136.7     136.7     118.3     132.3     28.56     65.13      29.1     67.09
cate-r15-s1w P300r0p4   n=123 fail=0 | Q1 ttft  0.79 ttfa  1.10 | Q2 ttft  0.85 ttfa  1.61 | Q3 ttft  0.87 ttfa  1.14 | Q4 ttft  1.31 ttfa  2.20
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 4, 'u64': 5, 't64': 0, 'P300r0p4': 1}.

## Record

Follow-up experiment for the second-round review (r15): static S1 (0.75/0.15/0.05, the vLLM-Omni single-GPU default) + final admission + Code2Wav re-captures once after startup. vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=s1rcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-s1v  P300r0p4         b        33        33     330.2     330.2       7.2       9.4      0.93      2.48      1.75      2.84
  r15-s1v  P300r0p4         t        37        37     330.2     330.2      23.0      32.8      0.89      1.44                    
  r15-s1v  P300r0p4         u        53        53     330.2     330.2      44.9      59.3       0.7      1.98      1.01      2.56
  r15-s1v       t64         t        64        64      92.8      92.8      56.3      84.8     44.18     73.82                    
  r15-s1v       u48         u        48        48     101.3     101.3      89.3      99.7     25.22     37.63     28.23     38.72
  r15-s1v       u64         u        64        64     135.1     135.1     115.0     132.8     28.63     64.88     29.09      67.9
cate-r15-s1v P300r0p4   n=123 fail=0 | Q1 ttft  0.82 ttfa  1.15 | Q2 ttft  0.87 ttfa  1.58 | Q3 ttft  0.88 ttfa  1.09 | Q4 ttft  1.20 ttfa  2.34
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 5, 't64': 0, 'P300r0p4': 1}.

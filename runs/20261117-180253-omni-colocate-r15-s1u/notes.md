## Record

Follow-up experiment for the second-round review (r15): static S1 (0.75/0.15/0.05, the vLLM-Omni single-GPU default) + final admission + Code2Wav re-captures once after startup. vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=s1rcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-s1u  P300r0p4         b        33        33     329.5     329.5       7.2       9.3      0.92      2.57      1.65      2.91
  r15-s1u  P300r0p4         t        37        37     329.5     329.5      22.5      32.0      0.88      1.44                    
  r15-s1u  P300r0p4         u        53        53     329.5     329.5      44.9      61.1       0.7      1.82      1.01      2.72
  r15-s1u       t64         t        64        64      91.7      91.7      55.4      83.7     43.52     72.78                    
  r15-s1u       u48         u        48        48     106.3     106.3      96.3     105.8     11.64      42.2     13.31     43.69
  r15-s1u       u64         u        64        64     134.8     134.8     115.3     132.5     28.45     63.44     29.34     64.14
cate-r15-s1u P300r0p4   n=123 fail=0 | Q1 ttft  0.79 ttfa  1.11 | Q2 ttft  0.87 ttfa  1.51 | Q3 ttft  0.87 ttfa  1.10 | Q4 ttft  1.26 ttfa  2.23
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 4, 'u64': 4, 't64': 0, 'P300r0p4': 1}.

## Record

Follow-up experiment for the second-round review (r15): static 0.72/0.20/0.05 + final admission + Code2Wav re-captures once after startup (giving about 1.9 GiB of the roughly 2.9 GiB saved by the re-capture to the Thinker). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=rcp72, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-a2u  P300r0p4         b        33        33     330.1     330.1       7.6      18.7      1.69     11.69      2.48     12.79
  r15-a2u  P300r0p4         t        37        37     330.1     330.1      22.8      29.5      0.92      7.48                    
  r15-a2u  P300r0p4         u        53        53     330.1     330.1      42.8      57.0      0.92     11.53      1.65      11.8
  r15-a2u       t64         t        64        64     110.1     110.1      60.8     101.8      52.6     93.44                    
  r15-a2u       u48         u        48        48     117.3     117.3      97.9     116.4     26.32     58.66     27.57     59.23
  r15-a2u       u64         u        64        64     156.1     156.1     127.7     149.0     42.33     90.44      42.7     91.13
cate-r15-a2u P300r0p4   n=123 fail=0 | Q1 ttft  1.46 ttfa  2.25 | Q2 ttft  0.88 ttfa  1.70 | Q3 ttft  0.89 ttfa  1.23 | Q4 ttft  6.67 ttfa 11.09
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 2, 't64': 0, 'P300r0p4': 1}.

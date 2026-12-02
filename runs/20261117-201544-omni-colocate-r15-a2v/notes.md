## Record

Follow-up experiment for the review rounds (r15 / r16): static 0.72/0.20/0.05 + final admission + Code2Wav re-captures once after startup (giving about 1.9 GiB of the roughly 2.9 GiB saved by the re-capture to the Thinker). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=rcp72, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-a2v  P300r0p4         b        33        33     330.4     330.4       7.7      18.3      1.62     11.67      2.14      12.8
  r15-a2v  P300r0p4         t        37        37     330.4     330.4      23.5      29.3      0.93      8.07                    
  r15-a2v  P300r0p4         u        53        53     330.4     330.4      41.4      64.6      0.89     10.21      1.56     11.22
  r15-a2v       t64         t        64        64     109.0     109.0      60.2     100.6     52.12      92.4                    
  r15-a2v       u48         u        48        48     117.4     117.4      97.7     113.3     26.58     64.63     26.97     65.17
  r15-a2v       u64         u        64        64     153.9     153.9     125.8     150.7     42.56     90.27     44.83     91.36
cate-r15-a2v P300r0p4   n=123 fail=0 | Q1 ttft  1.60 ttfa  2.18 | Q2 ttft  0.91 ttfa  1.80 | Q3 ttft  0.90 ttfa  1.27 | Q4 ttft  6.78 ttfa  9.86
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 2, 't64': 0, 'P300r0p4': 1}.

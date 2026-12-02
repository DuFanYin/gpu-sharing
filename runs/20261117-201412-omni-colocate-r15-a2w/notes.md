## Record

Follow-up experiment for the review rounds (r15 / r16): static 0.72/0.20/0.05 + final admission + Code2Wav re-captures once after startup (giving about 1.9 GiB of the roughly 2.9 GiB saved by the re-capture to the Thinker). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=rcp72, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-a2w  P300r0p4         b        33        33     333.3     333.3       7.2      18.8      2.05     12.05      2.49     13.12
  r15-a2w  P300r0p4         t        37        37     333.3     333.3      23.2      29.4       1.1      7.17                    
  r15-a2w  P300r0p4         u        53        53     333.3     333.3      46.6      61.3      1.24     11.23       1.7     11.49
  r15-a2w       t64         t        64        64     108.9     108.9      60.0     100.5     51.78     92.27                    
  r15-a2w       u48         u        48        48     121.6     121.6      98.8     116.5     29.02     65.74     29.41     66.16
  r15-a2w       u64         u        64        64     155.8     155.8     125.9     151.9     42.33     89.75     42.82     90.38
cate-r15-a2w P300r0p4   n=123 fail=0 | Q1 ttft  1.43 ttfa  2.27 | Q2 ttft  0.88 ttfa  1.70 | Q3 ttft  1.15 ttfa  1.79 | Q4 ttft  6.92 ttfa 11.35
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 5, 'u64': 5, 't64': 0, 'P300r0p4': 3}.

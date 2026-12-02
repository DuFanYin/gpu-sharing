## Record

Follow-up experiment for the second-round review (r15): static S3 + final admission (same as -r11-s*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.1` (300 s, 0.1 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=adm, load=p0.1).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ps01  P300r0p1         b         6         6     310.3     310.3       3.6       4.2      0.68      0.73      0.94      0.96
 r15-ps01  P300r0p1         t         6         6     310.3     310.3       9.2       9.6      0.73      0.77                    
 r15-ps01  P300r0p1         u        18        18     310.3     310.3      27.3      32.9       0.3       0.5      0.51       0.7
ate-r15-ps01 P300r0p1   n= 30 fail=0 | Q1 ttft  0.16 ttfa  0.50 | Q2 ttft  0.38 ttfa  0.62 | Q3 ttft  0.30 ttfa  0.51 | Q4 ttft  0.47 ttfa  0.66
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p1': 0}; thinker {'P300r0p1': 0}.

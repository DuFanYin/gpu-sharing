## Record

Follow-up experiment for the second-round review (r15): final Ebb (v10 config, same as -100854-r10-e*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.1` (300 s, 0.1 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=ebb, load=p0.1).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-pe01  P300r0p1         b         6         6     310.3     310.3       3.8       4.0      0.59      0.72      0.85      0.98
 r15-pe01  P300r0p1         t         6         6     310.3     310.3       9.3       9.9      0.67      0.77                    
 r15-pe01  P300r0p1         u        18        18     310.3     310.3      29.4      34.7       0.3      0.48      0.54      0.69
ate-r15-pe01 P300r0p1   n= 30 fail=0 | Q1 ttft  0.17 ttfa  0.46 | Q2 ttft  0.46 ttfa  0.62 | Q3 ttft  0.32 ttfa  0.58 | Q4 ttft  0.48 ttfa  0.66
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p1': 0}; thinker {'P300r0p1': 0}.

## Record

Follow-up experiment for the second-round review (r15): static S3 + final admission (same as -r11-s*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.2` (300 s, 0.2 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=adm, load=p0.2).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ps02  P300r0p2         b        16        16     315.2     315.2       4.0       5.2      0.77      0.85      1.03      1.48
 r15-ps02  P300r0p2         t        13        13     315.2     315.2      10.9      14.6      0.75      0.83                    
 r15-ps02  P300r0p2         u        34        34     315.2     315.2      29.7      40.6      0.34      0.58      0.57      0.85
ate-r15-ps02 P300r0p2   n= 63 fail=0 | Q1 ttft  0.57 ttfa  0.78 | Q2 ttft  0.49 ttfa  0.81 | Q3 ttft  0.38 ttfa  0.57 | Q4 ttft  0.73 ttfa  0.97
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p2': 0}; thinker {'P300r0p2': 0}.

## Record

Follow-up experiment for the second-round review (r15): static S3 + final admission (same as -r11-s*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.3` (300 s, 0.3 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=adm, load=p0.3).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ps03  P300r0p3         b        25        25     323.1     323.1       5.2       9.1      0.87      3.98      1.18      4.37
 r15-ps03  P300r0p3         t        24        24     323.1     323.1      15.3      18.7      0.85      3.75                    
 r15-ps03  P300r0p3         u        44        44     323.1     323.1      35.2      45.2      0.52      2.92      0.77      3.14
ate-r15-ps03 P300r0p3   n= 93 fail=0 | Q1 ttft  0.65 ttfa  0.94 | Q2 ttft  0.62 ttfa  0.68 | Q3 ttft  0.84 ttfa  1.19 | Q4 ttft  0.97 ttfa  1.53
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p3': 0}; thinker {'P300r0p3': 3}.

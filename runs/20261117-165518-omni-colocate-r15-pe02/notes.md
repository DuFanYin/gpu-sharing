## Record

Follow-up experiment for the second-round review (r15): final Ebb (v10 config, same as -100854-r10-e*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.2` (300 s, 0.2 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=ebb, load=p0.2).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-pe02  P300r0p2         b        16        16     316.2     316.2       4.2       5.9      0.79      0.86      1.06      1.47
 r15-pe02  P300r0p2         t        13        13     316.2     316.2      11.4      15.5      0.75      0.82                    
 r15-pe02  P300r0p2         u        34        34     316.2     316.2      29.6      40.1      0.34      0.58      0.56      0.85
ate-r15-pe02 P300r0p2   n= 63 fail=0 | Q1 ttft  0.52 ttfa  0.80 | Q2 ttft  0.51 ttfa  0.81 | Q3 ttft  0.38 ttfa  0.56 | Q4 ttft  0.75 ttfa  1.03
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p2': 0}; thinker {'P300r0p2': 0}.

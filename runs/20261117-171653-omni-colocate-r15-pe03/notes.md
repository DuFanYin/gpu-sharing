## Record

Follow-up experiment for the second-round review (r15): final Ebb (v10 config, same as -100854-r10-e*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.3` (300 s, 0.3 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=ebb, load=p0.3).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-pe03  P300r0p3         b        25        25     325.4     325.4       4.9       6.0      0.84      1.37      1.14      1.79
 r15-pe03  P300r0p3         t        24        24     325.4     325.4      15.1      19.1      0.82      0.93                    
 r15-pe03  P300r0p3         u        44        44     325.4     325.4      36.9      44.1      0.46      0.69      0.72      1.37
ate-r15-pe03 P300r0p3   n= 93 fail=0 | Q1 ttft  0.61 ttfa  0.84 | Q2 ttft  0.44 ttfa  0.68 | Q3 ttft  0.81 ttfa  0.97 | Q4 ttft  0.83 ttfa  1.14
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p3': 0}; thinker {'P300r0p3': 0}.

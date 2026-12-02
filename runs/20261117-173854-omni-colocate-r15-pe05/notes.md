## Record

Follow-up experiment for the second-round review (r15): final Ebb (v10 config, same as -100854-r10-e*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.5` (300 s, 0.5 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=ebb, load=p0.5).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-pe05  P300r0p5         b        39        39     339.0     339.0       8.5      11.1      1.01      2.29      1.97      3.12
 r15-pe05  P300r0p5         t        40        40     339.0     339.0      26.2      35.6      0.93      3.25                    
 r15-pe05  P300r0p5         u        72        72     339.0     339.0      57.6      70.8      0.67      2.07      1.09      3.04
ate-r15-pe05 P300r0p5   n=151 fail=0 | Q1 ttft  0.52 ttfa  0.89 | Q2 ttft  1.07 ttfa  1.87 | Q3 ttft  0.96 ttfa  1.55 | Q4 ttft  0.94 ttfa  1.88
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p5': 0}; thinker {'P300r0p5': 0}.

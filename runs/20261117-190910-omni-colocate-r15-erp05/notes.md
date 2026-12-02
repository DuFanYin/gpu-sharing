## Record

Follow-up experiment for the second-round review (r15). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.5` (300 s, 0.5 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=ebbrcp, load=p0.5).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
r15-erp05  P300r0p5         b        39        39     337.1     337.1       8.3      12.8      0.96      2.29      1.64      2.78
r15-erp05  P300r0p5         t        40        40     337.1     337.1      26.5      34.7      0.94      1.51                    
r15-erp05  P300r0p5         u        72        72     337.1     337.1      54.1      72.3      0.67       1.3      1.12       2.6
te-r15-erp05 P300r0p5   n=151 fail=0 | Q1 ttft  0.58 ttfa  0.96 | Q2 ttft  0.93 ttfa  1.44 | Q3 ttft  0.95 ttfa  1.34 | Q4 ttft  0.95 ttfa  2.29
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p5': 0}; thinker {'P300r0p5': 0}.

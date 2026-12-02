## Record

Follow-up experiment for the second-round review (r15): static S3 + final admission (same as -r11-s*). vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.5` (300 s, 0.5 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=adm, load=p0.5).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
 r15-ps05  P300r0p5         b        39        39     407.7     407.7      38.0      80.0     32.95     73.37     33.24     73.83
 r15-ps05  P300r0p5         t        40        40     407.7     407.7      62.0      90.0     44.87     71.08                    
 r15-ps05  P300r0p5         u        72        72     407.7     407.7      69.7     116.0     27.67     73.09     27.95     73.48
ate-r15-ps05 P300r0p5   n=151 fail=0 | Q1 ttft  5.36 ttfa  5.72 | Q2 ttft 24.53 ttfa 25.62 | Q3 ttft 52.66 ttfa 55.65 | Q4 ttft 72.25 ttfa 73.78
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p5': 0}; thinker {'P300r0p5': 8}.

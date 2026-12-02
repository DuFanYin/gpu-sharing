## Record

Follow-up experiment for the second-round review (r15): static S1 (0.75/0.15/0.05, the vLLM-Omni single-GPU default) + final admission + Code2Wav re-captures once after startup. vLLM-Omni `d64649c41`; the load is the Poisson phase only: `LOAD_SPEC=P300r0.5` (300 s, 0.5 req/s), MIX=u:0.4,t:0.3,b:0.3, SEED=7, LONG_MIN=50 (the same request sequence as r13). Queue script `bench/scripts/review-queue.sh` (kind=s1rcp, load=p0.5).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
r15-s1p05  P300r0p5         b        39        39     335.3     335.3       8.3      11.7      0.97      2.55      1.62      2.96
r15-s1p05  P300r0p5         t        40        40     335.3     335.3      27.3      32.6      0.93      1.69                    
r15-s1p05  P300r0p5         u        72        72     335.3     335.3      56.2      70.4      0.71      2.06       1.2      3.28
te-r15-s1p05 P300r0p5   n=151 fail=0 | Q1 ttft  0.59 ttfa  0.93 | Q2 ttft  0.92 ttfa  1.33 | Q3 ttft  1.23 ttfa  2.65 | Q4 ttft  0.94 ttfa  2.01
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'P300r0p5': 0}; thinker {'P300r0p5': 2}.

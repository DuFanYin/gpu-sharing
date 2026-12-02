## Record

Experiment 3 for review comment W2 (unrealistic load): static S3 + final admission (same as -r11-s*), vLLM-Omni `d64649c41`. Load from `bench/scripts/lib/omni_load.py` (streaming, records TTFT / TTFA): `LOAD_SPEC=u48 u64 t64 P300r0.4`; u = a different prompt per request (starting with a unique number, 50–150 repeats of a paragraph, i.e. 2.5k–7.4k tokens, three kinds of question); Poisson phase 0.4 req/s, u:t:b = 0.4:0.3:0.3, SEED=7.

```
P300r0p4 b ok 33/33 wall 368.5 e2e p50/p90 25.8/48.2 ttft 19.68/43.15 ttfa 20.87/43.46
P300r0p4 t ok 37/37 wall 368.5 e2e p50/p90 30.2/55.1 ttft 13.34/40.07 ttfa /
P300r0p4 u ok 53/53 wall 368.5 e2e p50/p90 55.5/82.8 ttft 14.53/45.48 ttfa 14.89/45.68
t64 t ok 64/64 wall 153.2 e2e p50/p90 77.7/142.0 ttft 71.72/135.39 ttfa /
u48 u ok 48/48 wall 137.9 e2e p50/p90 110.6/133.4 ttft 38.49/86.16 ttfa 38.89/86.59
u64 u ok 64/64 wall 178.9 e2e p50/p90 138.3/174.0 ttft 60.44/126.52 ttfa 60.88/126.91
```

0 failed, Talker 0 preemptions. Summary script `bench/scripts/lib/e7_load.py`, paper data `paper/data/e7_load.csv`.

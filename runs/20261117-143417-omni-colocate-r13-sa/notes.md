## Record

Experiment 3 for review comment W2 (unrealistic load): static S3 + final admission (same as -r11-s*), vLLM-Omni `d64649c41`. Load from `bench/scripts/lib/omni_load.py` (streaming, records TTFT / TTFA): `LOAD_SPEC=u48 u64 t64 P300r0.4`; u = a different prompt per request (starting with a unique number, 50–150 repeats of a paragraph, i.e. 2.5k–7.4k tokens, three kinds of question); Poisson phase 0.4 req/s, u:t:b = 0.4:0.3:0.3, SEED=7.

```
P300r0p4 b ok 33/33 wall 368.4 e2e p50/p90 22.5/46.7 ttft 16.45/41.7 ttfa 16.76/41.99
P300r0p4 t ok 37/37 wall 368.4 e2e p50/p90 29.6/52.6 ttft 11.85/37.08 ttfa /
P300r0p4 u ok 53/53 wall 368.4 e2e p50/p90 54.0/77.3 ttft 13.09/42.62 ttfa 13.85/42.81
t64 t ok 64/64 wall 151.5 e2e p50/p90 76.7/140.3 ttft 70.87/133.76 ttfa /
u48 u ok 48/48 wall 142.0 e2e p50/p90 109.0/134.7 ttft 47.82/89.13 ttfa 48.11/90.12
u64 u ok 64/64 wall 178.7 e2e p50/p90 134.1/170.2 ttft 60.71/122.51 ttfa 61.17/122.96
```

0 failed, Talker 0 preemptions. Summary script `bench/scripts/lib/e7_load.py`, paper data `paper/data/e7_load.csv`.

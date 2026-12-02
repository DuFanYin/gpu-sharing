## Record

Experiment 3 for review comment W2 (unrealistic load): static S3 + final admission (same as -r11-s*), vLLM-Omni `d64649c41`. Load from `bench/scripts/lib/omni_load.py` (streaming, records TTFT / TTFA): `LOAD_SPEC=u48 u64 t64 P300r0.4`; u = a different prompt per request (starting with a unique number, 50–150 repeats of a paragraph, i.e. 2.5k–7.4k tokens, three kinds of question); Poisson phase 0.4 req/s, u:t:b = 0.4:0.3:0.3, SEED=7.

```
P300r0p4 b ok 33/33 wall 368.2 e2e p50/p90 25.3/46.8 ttft 19.23/42.76 ttfa 19.53/43.06
P300r0p4 t ok 37/37 wall 368.2 e2e p50/p90 29.1/53.7 ttft 12.62/39.18 ttfa /
P300r0p4 u ok 53/53 wall 368.2 e2e p50/p90 55.7/79.4 ttft 14.06/44.35 ttfa 14.63/44.57
t64 t ok 64/64 wall 151.0 e2e p50/p90 76.8/139.7 ttft 70.92/133.1 ttfa /
u48 u ok 48/48 wall 142.4 e2e p50/p90 112.7/138.2 ttft 40.63/89.0 ttfa 40.98/89.38
u64 u ok 64/64 wall 180.1 e2e p50/p90 136.1/173.5 ttft 59.33/125.29 ttfa 59.73/125.71
```

0 failed, Talker 0 preemptions. Summary script `bench/scripts/lib/e7_load.py`, paper data `paper/data/e7_load.csv`.

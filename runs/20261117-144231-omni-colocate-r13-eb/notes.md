## Record

Experiment 3 for review comment W2 (unrealistic load): Ebb (v10 config, same as -100854-r10-e*), vLLM-Omni `d64649c41`. Load from `bench/scripts/lib/omni_load.py` (streaming, records TTFT / TTFA): `LOAD_SPEC=u48 u64 t64 P300r0.4`; u = a different prompt per request (starting with a unique number, 50–150 repeats of a paragraph, i.e. 2.5k–7.4k tokens, three kinds of question); Poisson phase 0.4 req/s, u:t:b = 0.4:0.3:0.3, SEED=7.

```
P300r0p4 b ok 33/33 wall 329.8 e2e p50/p90 7.0/13.4 ttft 0.92/5.08 ttfa 1.85/5.43
P300r0p4 t ok 37/37 wall 329.8 e2e p50/p90 22.6/35.4 ttft 0.89/5.83 ttfa /
P300r0p4 u ok 53/53 wall 329.8 e2e p50/p90 39.0/57.9 ttft 0.68/1.5 ttfa 1.0/2.67
t64 t ok 64/64 wall 75.4 e2e p50/p90 49.3/69.7 ttft 27.53/52.45 ttfa /
u48 u ok 48/48 wall 111.1 e2e p50/p90 94.7/107.3 ttft 11.52/36.75 ttfa 12.04/50.38
u64 u ok 64/64 wall 141.6 e2e p50/p90 117.8/139.1 ttft 31.43/66.02 ttfa 31.97/82.83
```

0 failed, Talker 0 preemptions. Summary script `bench/scripts/lib/e7_load.py`, paper data `paper/data/e7_load.csv`.

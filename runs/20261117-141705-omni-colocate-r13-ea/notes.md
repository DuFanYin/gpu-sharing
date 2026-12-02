## Record

Experiment 3 for review comment W2 (unrealistic load): Ebb (v10 config, same as -100854-r10-e*), vLLM-Omni `d64649c41`. Load from `bench/scripts/lib/omni_load.py` (streaming, records TTFT / TTFA): `LOAD_SPEC=u48 u64 t64 P300r0.4`; u = a different prompt per request (starting with a unique number, 50–150 repeats of a paragraph, i.e. 2.5k–7.4k tokens, three kinds of question); Poisson phase 0.4 req/s, u:t:b = 0.4:0.3:0.3, SEED=7.

```
P300r0p4 b ok 33/33 wall 330.2 e2e p50/p90 7.3/12.6 ttft 0.91/4.18 ttfa 1.65/6.24
P300r0p4 t ok 37/37 wall 330.2 e2e p50/p90 22.9/33.7 ttft 0.89/3.92 ttfa /
P300r0p4 u ok 53/53 wall 330.2 e2e p50/p90 44.8/56.7 ttft 0.7/1.25 ttfa 1.04/2.4
t64 t ok 64/64 wall 77.5 e2e p50/p90 49.0/77.3 ttft 27.94/66.88 ttfa /
u48 u ok 48/48 wall 111.3 e2e p50/p90 96.0/108.0 ttft 13.4/37.39 ttfa 14.08/43.11
u64 u ok 64/64 wall 150.3 e2e p50/p90 124.4/146.1 ttft 31.58/66.06 ttfa 33.01/85.21
```

0 failed, Talker 0 preemptions. Summary script `bench/scripts/lib/e7_load.py`, paper data `paper/data/e7_load.csv`.

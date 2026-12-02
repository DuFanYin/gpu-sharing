## Record

Experiment 3 for review comment W2 (unrealistic load): Ebb (v10 config, same as -100854-r10-e*), vLLM-Omni `d64649c41`. Load from `bench/scripts/lib/omni_load.py` (streaming, records TTFT / TTFA): `LOAD_SPEC=u48 u64 t64 P300r0.4`; u = a different prompt per request (starting with a unique number, 50–150 repeats of a paragraph, i.e. 2.5k–7.4k tokens, three kinds of question); Poisson phase 0.4 req/s, u:t:b = 0.4:0.3:0.3, SEED=7.

```
P300r0p4 b ok 33/33 wall 331.8 e2e p50/p90 7.0/9.3 ttft 0.92/1.58 ttfa 1.51/2.64
P300r0p4 t ok 37/37 wall 331.8 e2e p50/p90 22.7/34.8 ttft 0.9/1.17 ttfa /
P300r0p4 u ok 53/53 wall 331.8 e2e p50/p90 41.6/59.0 ttft 0.64/1.3 ttfa 0.95/2.33
t64 t ok 64/64 wall 76.4 e2e p50/p90 50.2/70.8 ttft 27.95/53.51 ttfa /
u48 u ok 48/48 wall 114.9 e2e p50/p90 94.6/113.0 ttft 11.49/37.68 ttfa 16.26/53.25
u64 u ok 64/64 wall 147.9 e2e p50/p90 119.4/142.9 ttft 31.74/78.69 ttfa 32.74/79.26
```

0 failed, Talker 0 preemptions. Summary script `bench/scripts/lib/e7_load.py`, paper data `paper/data/e7_load.csv`.

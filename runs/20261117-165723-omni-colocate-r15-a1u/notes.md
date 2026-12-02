## Record

Follow-up experiment for the second-round review (r15): static S3 (0.70/0.20/0.05) + final Talker admission + Code2Wav drops its graphs after startup and captures once more (`ELASTIC_GRAPH_RECAPTURE_AT_START=1`, which clears the roughly 3 GiB of cache left by warmup; Code2Wav 2.21 GiB, staying at 2.36 GiB for the whole run, against 5.25 GiB under S3). vLLM-Omni `d64649c41`, same load as experiment 3 (r13): `LOAD_SPEC=u48 u64 t64 P300r0.4`, MIX=u:0.4,t:0.3,b:0.3, SEED=7. Queue script `bench/scripts/review-queue.sh` (kind=rcp, load=r13).

```
    group     phase      kind         n        ok  wall_min  wall_max   e2e_p50   e2e_p90  ttft_p50  ttft_p90  ttfa_p50  ttfa_p90
  r15-a1u  P300r0p4         b        33        33     368.6     368.6      23.2      44.5     16.93     40.49     17.25     40.76
  r15-a1u  P300r0p4         t        37        37     368.6     368.6      28.5      51.9     11.89     37.29                    
  r15-a1u  P300r0p4         u        53        53     368.6     368.6      52.1      76.2      12.9     42.53     13.16     42.75
  r15-a1u       t64         t        64        64     151.6     151.6      77.1     140.4     71.17    133.85                    
  r15-a1u       u48         u        48        48     139.9     139.9     106.8     132.1      47.8     87.36     48.17     87.83
  r15-a1u       u64         u        64        64     175.3     175.3     136.1     172.5     58.94    126.25     59.35    126.62
cate-r15-a1u P300r0p4   n=123 fail=0 | Q1 ttft 12.07 ttfa 13.07 | Q2 ttft  5.58 ttfa  6.47 | Q3 ttft 15.14 ttfa 16.36 | Q4 ttft 38.88 ttfa 39.87
```

0 failed, 0 OOMs in the service log. Preemptions: talker {'u48': 0, 'u64': 0, 't64': 0, 'P300r0p4': 0}; thinker {'u48': 2, 'u64': 6, 't64': 0, 'P300r0p4': 8}.

## Record

Paper (paper/) TODO: the cost of running Code2Wav eager. Static S3 (0.70 / 0.20 / 0.05, Thinker max_model_len 16384), vLLM-Omni `d64649c41`, the #9584 deploy; Code2Wav with CUDA graphs on (control: `-paper-c2w-eager`, run at the same time on GPU 0 / GPU 2).

| Burst | OK | p50 / p90 / max s | Audio per request |
|---|---|---|---|
| a8 | 8/8 | 32.2 / 33.3 / 33.3 | 6.80 MB |
| a32 | 32/32 | 55.2 / 59.7 / 61.1 | 6.36 MB |

Whole card after startup 92.6 GB (eager set 88.0 GB; the 4.6 GB difference is Code2Wav's graph pool).

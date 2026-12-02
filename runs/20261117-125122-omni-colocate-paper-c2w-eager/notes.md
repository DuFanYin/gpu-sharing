## Record

Paper TODO: the cost of running Code2Wav eager. Same config as `-paper-c2w-graph`, except that the deploy uses `bench/omni/deploy/qwen3-omni-pr9584-c2w-eager.yaml` (stage 2 `enforce_eager: true`; the service log has no "Captured CUDA Graph" for Code2Wav).

| Burst | OK | p50 / p90 / max s | Audio per request |
|---|---|---|---|
| a8 | 8/8 | 33.3 / 36.1 / 36.1 | 7.48 MB |
| a32 | 32/32 | 62.5 / 64.4 / 66.0 | 7.21 MB |

Latency is 3–13% higher, but this set also produced 10–13% more audio per request (random sampling); a32's median latency per MB of audio is 8.67 s, against 8.68 s with graphs. Under this load eager Code2Wav shows no cost; the latency is set by how long the Talker generates. One run each.

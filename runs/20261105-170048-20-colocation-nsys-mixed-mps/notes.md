# Observations (2026-11-05)
- mixed + nsys, unlimited MPS. e1 (1.7B, decode-heavy) has no kernel running in 52.4% of the window, and 93% of that time overlaps e0 kernels longer than 100 µs (prefill GEMMs); e1 gap p99 0.71 ms. e1 kernel count 75k (shared 143k, mps50 170k). → Direct evidence: without a limit, prefill's large kernels fill the SMs and decode's small kernels cannot start (head-of-line blocking in block scheduling).
- Throughput 454 / 922 tok/s, 1.7B TPOT p50 18.36 (consistent with mixed mps in the main matrix).

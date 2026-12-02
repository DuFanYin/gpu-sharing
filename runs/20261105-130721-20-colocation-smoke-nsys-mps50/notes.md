# Observations (2026-11-05)
- Smoke test: MPS + CUDA_MPS_ACTIVE_THREAD_PERCENTAGE=50 per engine, + nsys, light, 80 requests. Rough look only; not in the summary.
- Timeline: fine-grained interleaving (25 µs per segment on average); total kernel time 90.9% / 88.9% of the window.
- Throughput: 4B 312 tok/s, TPOT 11.82, TTFT 149; 1.7B 550 tok/s, TPOT 6.39, TTFT 69. Against the 11-04 split light: about 57% / 53%, sum about 1.10. The two sides are more balanced than with unlimited MPS; TTFT goes back up (prefill can use only half).

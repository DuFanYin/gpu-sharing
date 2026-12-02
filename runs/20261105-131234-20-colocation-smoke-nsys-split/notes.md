# Observations (2026-11-05)
- Smoke test: split (one GPU each) + nsys, light, 80 requests, as the no-contention baseline for the timeline.
- Each engine's total kernel time is 97.8% / 97.7% of the window (the GPU is kept fed). Kernels longer than 500 µs: 4B 38 (about 0.65 ms, real long kernels), 1.7B 0. So the roughly 650 kernels >500 µs per engine under shared come from time-slice switching.
- Throughput 499 / 847 tok/s, 9% / 19% below the 11-04 split light (546 / 1040, no nsys, 160 requests): nsys has a visible overhead on launch-heavy engines. So throughput from nsys runs is not compared with runs without nsys.

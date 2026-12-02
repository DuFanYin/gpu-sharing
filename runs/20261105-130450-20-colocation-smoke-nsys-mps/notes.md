# Observations (2026-11-05)
- Smoke test: MPS=1 shared + nsys, light load, 80 requests per engine. nsys has overhead and the request count differs, so the throughput is only a rough look and does not go into the summary.
- MPS really is on: output has MPS on, nvidia-smi shows only the MPS server (3793403, 52 MiB) and two clients, and get_client_list lists both engines.
- Timeline (positive control): the two engines' kernel start events interleave finely, 186122 segments, 16 µs per segment on average (2.2 ms under time-slicing); only 180 / 1 kernels are longer than 500 µs. Excluding long kernels, total kernel time is 86.9% / 77.5% of the window; the sum is >100%, i.e. truly concurrent. Each kernel gets slower: duration p50 5.0 / 5.3 µs (2.2 / 2.4 µs under time-slicing).
- Throughput: 4B 340 tok/s, TPOT p50 10.93, TTFT p50 90; 1.7B 480 tok/s, TPOT p50 7.61, TTFT p50 49. Against the 11-04 split light (546 / 1040): about 62% / 46%, sum about 1.08.

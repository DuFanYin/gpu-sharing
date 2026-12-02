# Code2Wav memory after startup, split by pool (main e63fe7792, default qwen3_omni_moe.yaml, 0.75/0.15/0.05, GPU 0)

Controller switch ELASTIC_STARTUP_PROBE=1 (`_pools` in the elastic controller, bench/scripts/lib/elastic_omni/): after startup completes
- graph private pool (0,1): 4090 MiB / 113 segments, only 35 MiB in use; main pool 754 MiB (746 in use).
- empty_cache alone: not a single byte returned (the private pool is referenced by live graphs, and empty_cache does not touch it).
- drop the 11 graphs: 3.99 GiB returned; re-capture with the original shapes (0.2 s): private pool 1510 MiB / 24 segments.
Finding: the roughly 2.6 GiB extra from warmup sits in the graph private pool, not in the main pool; the empty_cache call that main has in qwen3_omni_code2wav.py does nothing to it.
With the same shapes in a separate process (lib/c2w_pool_probe.py, random weights), the first capture takes only 1510 MiB, so something in the server process makes the first capture's pool larger; the root cause is still to be found.

The fork adds `--pool 8g` (daemon side only: the per-process limit is min(device-limit, pool), and the free memory in the swap-in plan subtracts `keep_free`). The daemon log shows a VRAM limit of 8192 MB per client; vLLM has a dozen or so child processes, each registered as a client.

Still no swap-out: SHM and HostMem at 0 throughout; all 13 migration plans say "requires 0.00 B of data to migrate in / No migration needed". Request times same as 02 (0.25–0.32 s after switching engines, 0.066 s back-to-back), all output correct.

From the code: the sidecar's `populate_entry` asks the daemon to swap out other processes (`pause_then_require_memory`) only when `cuMemCreate` really returns OOM. The card actually has 21 GB free, so allocation never fails and nothing is ever swapped out; the daemon-side pool only affects swap-in.

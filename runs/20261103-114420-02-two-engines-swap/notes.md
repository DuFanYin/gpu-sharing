Rerun with the fork (`ours`, dirty). The daemon came up; engine A failed at vLLM's startup check: `Free memory on device cuda:0 (9.97/95.01 GiB) on startup is less than desired GPU memory utilization (0.92, 87.41 GiB)`. The script only set `--kv-cache-memory-bytes 3g`, not `--gpu-memory-utilization`, so the default 0.92 still takes part in the startup check.

Under Nixie, vLLM reads 9.97 GiB of free memory, which matches the daemon's `--device-limit g:10g`; the total is still 95.01 GiB.

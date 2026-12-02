Both engines came up (A and B each `--kv-cache-memory-bytes 3g --gpu-memory-utilization 0.06`), and all 14 requests gave correct output. nvidia-smi shows 5938 MiB for each of the two processes.

`nixie status`: Device 0 at 79.45 / 95.59 GiB after A and 85.27 GiB after B; it counts the whole card (including other people's processes). SHM, HostMem and Disk stayed at 0 throughout; nothing was swapped out.

Request times: the first request after switching engines 0.264–0.316 s; a following request to the same engine 0.065–0.071 s (A→A, B→B). The first request (A, no switch before it) 0.071 s. vLLM measured CUDA graph at 0.06 GiB (both engines).

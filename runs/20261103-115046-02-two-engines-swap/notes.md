`KV_BYTES=4g UTIL=0.04`, to force a swap-out. Both engines came up, all output correct. `nixie status` Device 0 went from 80.39 (after A) to 87.14 GiB (after B); minus the 74.8 GB of other processes before the run, the two engines use about 12.3 GB, above `--device-limit g:10g`. SHM, HostMem and Disk still stayed at 0 throughout; nothing was swapped out.

Request times same as 114541: the first request after switching engines 0.255–0.321 s, back-to-back requests to the same engine 0.066 s. `gpu-both.txt` does not list the two engines' processes (the 114541 run did); not investigated.

From the code: `get_allowed_devices_mem` converts device-limit into each card's capacity; why going over the capacity still does not swap anything out is not yet understood.

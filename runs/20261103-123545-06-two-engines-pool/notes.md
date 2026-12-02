`POOL=8g`; the daemon now "resumes the requester as usual when the migration cannot be done". When B allocated KV: part of A was swapped out first; the second request of 3,087,007,744 B (including 2×128 MiB of margin) still could not be met, and the daemon logged `Memory request from 358735 cannot be met ...; resuming it to fail its allocation`; once released, B's retried allocation succeeded and B came up normally (no hang, no OOM).

`nixie status`: after B, Device 0 80.71 GiB (other processes before the run 74,803 MiB ≈ 73.05 GiB, so the managed processes use about 7.66 GiB), SHM 4.57 GiB; at the end SHM 3.89 GiB. All 14 requests correct, no crash. Times: requests after switching engines 0.424–0.473 s; back-to-back requests to the same engine 0.064–0.065 s; the first request 0.250 s.

The `POOL=10g` run that came next in the same command did not run: the command's `pkill -f 'vllm serve Qwen'` matched the background shell itself, and the whole command was killed (exit code 144).

# Void (2026-11-05)
- Meant to be the MPS=1 shared smoke test, but **MPS was not actually on**: we passed the arguments in zsh with `env $e …`; zsh does not word-split unquoted variables, so `env` received a single argument `ARM=shared MPS=1`, i.e. ARM was "shared MPS=1" and MPS was unset. The env line in meta.txt shows `ARM=shared MPS=1`, which looks the same as the correct form. Evidence: output.txt has no "MPS on", there is no mps-log directory, and nvidia-smi shows two vLLM processes rather than an MPS server.
- In effect another shared (default time slice) + nsys smoke test: 4B 246 tok/s, 1.7B 436 tok/s, consistent with 125741. Not used.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.

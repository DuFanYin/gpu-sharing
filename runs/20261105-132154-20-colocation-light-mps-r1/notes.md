# Observations (2026-11-05)
- The first batch of cells of the main matrix (ARMS="split shared mps mps50 mpssm"). The script had a bug: adding TIMESLICE accidentally deleted the definition of mpsc() (the run's script.sh, not kept in this repo, reports 'mpsc: command not found' at lines 176–177 and in the trap).
- MPS really is on: mps-log/control.log records two clients (3818662, 3819774) connecting to server 3818785; nvidia-smi shows the MPS server + two processes. The measurement itself is valid: 4B 352 tok/s, TPOT p50 11.09, TTFT p50 92; 1.7B 515 tok/s, TPOT p50 7.66, TTFT p50 45.
- But at exit `mpsc quit` failed, the MPS control daemon and server stayed behind, and the matrix stopped at the machine check of the next cell (exit 1). We then could not connect with echo quit (only the PIPE directory was set, not the LOG directory, and the pipe directory had already been deleted), and in the end stopped 3818287 / 3818785 with SIGTERM (no clients at the time).
- After the script was fixed, the matrix was rerun in full; this cell is kept as one extra repeat.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.

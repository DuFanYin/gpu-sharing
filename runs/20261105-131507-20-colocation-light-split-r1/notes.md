# Observations (2026-11-05)
- The first batch of cells of the main matrix (ARMS="split shared mps mps50 mpssm"). The script had a bug: adding TIMESLICE accidentally deleted the definition of mpsc() (the run's script.sh, not kept in this repo, reports 'mpsc: command not found' at lines 176–177 and in the trap). split does not use MPS and is unaffected: 4B 548 / 1.7B 1040 tok/s, consistent with 11-04.
- The matrix stopped because of a problem in the next cell and was then rerun in full with the fixed script. This cell is kept as one extra repeat; the summary picks the rerun batch by start time.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.

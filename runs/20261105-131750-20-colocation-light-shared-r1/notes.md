# Observations (2026-11-05)
- The first batch of cells of the main matrix (ARMS="split shared mps mps50 mpssm"). The script had a bug: adding TIMESLICE accidentally deleted the definition of mpsc() (the run's script.sh, not kept in this repo, reports 'mpsc: command not found' at lines 176–177 and in the trap). shared does not use MPS and is unaffected: 4B 255 / 1.7B 478 tok/s, consistent with 11-04.
- The matrix was then rerun in full; this cell is kept as one extra repeat.

The raw local artifacts were deleted by mistake during the 12-01 cleanup; only this committed record is left.

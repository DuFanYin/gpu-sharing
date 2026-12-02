# Parallel PR + V2, serial

KV 2.86 / 6.03 GiB, exactly the same as parallel mode (process usage within 2 MiB); whole card 87666 MiB (+372 MiB over main). The code was a frozen snapshot (a detached worktree in a scratch directory, unaffected by later worktree edits); the V1 / V2 patches are local:patches/20261118-blas-v1.diff and 20261118-blas-v2-experiment.diff (not in this repo), and the parallel-PR part = the working tree of the parallel-stage-init worktree as of 11-18 07:30.

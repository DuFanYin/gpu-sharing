# Parallel PR + V1, serial start

KV 2.79 / 5.96 GiB (main 2.66 / 5.83; the extra 0.13 = handles and the modules loaded by the first kernels, moved into the baseline); exactly the same as main + V1 serial. The code was a frozen snapshot (a detached worktree in a scratch directory, unaffected by later worktree edits); the V1 / V2 patches are local:patches/20261118-blas-v1.diff and 20261118-blas-v2-experiment.diff (not in this repo), and the parallel-PR part = the working tree of the parallel-stage-init worktree as of 11-18 07:30.

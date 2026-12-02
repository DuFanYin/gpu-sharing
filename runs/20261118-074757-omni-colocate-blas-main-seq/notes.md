# Control: main (e63fe7792) serial, run at the same time as the two below

KV 2.66 / 5.83 GiB, whole card 87294 MiB after startup; consistent with the earlier main serial runs. The code was a frozen snapshot (a detached worktree in a scratch directory, unaffected by later worktree edits); the V1 / V2 patches are local:patches/20261118-blas-v1.diff and 20261118-blas-v2-experiment.diff (not in this repo), and the parallel-PR part = the working tree of the parallel-stage-init worktree as of 11-18 07:30.

# Parallel PR + V2 (V1 plus creating the stream pool early with torch.Stream; experiment only), --parallel-stage-init

KV 2.86 / 6.03 GiB, same as V1 parallel; ready 260 s; 8/8, 32/32. The code was a frozen snapshot (a detached worktree in a scratch directory, unaffected by later worktree edits); the V1 / V2 patches are local:patches/20261118-blas-v1.diff and 20261118-blas-v2-experiment.diff (not in this repo), and the parallel-PR part = the working tree of the parallel-stage-init worktree as of 11-18 07:30.

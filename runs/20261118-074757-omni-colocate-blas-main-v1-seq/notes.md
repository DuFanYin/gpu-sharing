# main + V1 serial (what V1 looks like as a PR on its own)

KV 2.79 / 5.96 GiB, whole card 87530 MiB (+236 MiB over main); 8/8, 32/32, latency same as main. The code was a frozen snapshot (a detached worktree in a scratch directory, unaffected by later worktree edits); the V1 / V2 patches are local:patches/20261118-blas-v1.diff and 20261118-blas-v2-experiment.diff (not in this repo), and the parallel-PR part = the working tree of the parallel-stage-init worktree as of 11-18 07:30.

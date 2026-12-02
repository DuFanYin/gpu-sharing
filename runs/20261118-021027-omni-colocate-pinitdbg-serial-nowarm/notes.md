# The part the parallel-start fix missed: non-torch memory a stage adds itself before its profiling window (measured serially, with nobody else active on the same GPU)

Temporary worktree omni-pinitdbg with extra logging. Thinker and Talker both: pre_window 0.188 GiB, 0.012 GiB inside the window.

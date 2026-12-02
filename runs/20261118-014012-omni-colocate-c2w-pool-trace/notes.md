# Graph pool size after each capture during Code2Wav warmup (main + debug logs, temporary worktree omni-c2wdbg), 0.75/0.15/0.05, GPU 3

The private pool opens new segments for every shape it captures: 498 MiB / 25 segments after 1x2, …, 4090 MiB / 113 segments after 1x325; blocks freed earlier are not reused later. After the eager warmup the main pool is 3602 MiB; it drops back to 460 MiB when capture starts.

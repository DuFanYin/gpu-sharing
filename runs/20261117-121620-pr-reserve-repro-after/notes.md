## Record

The reproduction from the vLLM-Omni preempt-reserve PR, run exactly as posted; after = worktree `draft-preempt-reserve` (on main `0781f0f9a`, uncommitted; the final version after code review, change hash 7a54fd4ccb23: `git diff` + new files). Ran at the same time as `-before` (GPU 2 / GPU 0).

```
48 concurrent, 108.9 s: ok 48
64 concurrent, 129.2 s: ok 64
```

Service log: 0 "Preempting request" lines; 5 "admission held" lines, held when 26–32 requests had been admitted (requests of the first wave still running, reserved by max_tokens; holding starts at 26).

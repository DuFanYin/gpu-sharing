# Parallel start (--parallel-stage-init added to serve.py locally; the source is a scratch worktree, with 4 more SM12x gate changes that do not affect this path), 0.70/0.15/0.05, GPU 2

- Admission passed: capacity 95.01, required 93.51 (kv 85.51 + graph 6 + ext 1 + margin 1).
- All three stages load at the same time; the Talker's Available KV = 60.99 GiB (budget 0.15 ≈ 14.25 GiB; 5.83 when serial); the Thinker then gets Available KV 0.0 GiB, ValueError: No available memory for the cache blocks, and fails to start (it fails after about 3.6 min).
- Guess: in parallel, device-level profiling takes the difference of whole-card free memory, so either the Talker's budget is not capped by its own requested_memory, or the concurrently loading Thinker weights are counted the wrong way; to be confirmed by reading worker/base.py and stage_phase_lock.

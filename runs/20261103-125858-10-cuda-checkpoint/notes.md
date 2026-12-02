Qwen3-0.6B, KV 2g. From another process, ctypes calls libcuda's `cuCheckpointProcessLock/Checkpoint` (suspend) and `Restore/Unlock` (resume) on EngineCore (pid 498625).

- Suspend while awake: 1.078 s, state=checkpointed, process group memory 0 MiB; resume 0.542 s, back to 4986 MiB; a request afterwards 0.066 s, correct output.
- `/sleep?level=1&mode=wait` first (1216 MiB), then suspend: 0.413 s, 0 MiB; resume 0.341 s, back to 1216 MiB; 4986 MiB after `/wake_up`; request 0.066 s, correct output.

Driver 610.43.02; the `cuda-checkpoint` tool is not installed.

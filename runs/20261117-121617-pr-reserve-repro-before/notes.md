## Record

The reproduction from the vLLM-Omni preempt-reserve PR, run exactly as posted in the issue and PR description (deploy.yaml + `vllm serve` + `client.py`); before = main `0781f0f9a`. Ran at the same time as `-after` (GPU 0 / GPU 2).

```
48 concurrent, 83.1 s: ok 34, preempted 14
64 concurrent, 117.5 s: ok 50, preempted 14
```

Service log: 28 "Preempting request" lines; the preempted requests had computed 7,380–8,800 tokens (10 had just finished a ≈7.4k-token prefill). The script's exit=1 is only the last grep finding no "Preemption reserve" log line on main; it does not affect the result.

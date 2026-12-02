Qwen3-1.7B, L2 + checkpoint repeated for 20 rounds. Each round: park 0.404–0.425 s, restore (restore + wake_up + reload_weights) 0.573–0.631 s, 0 GPU memory while parked; the request after each round matched the baseline exactly, 20/20.

In even rounds a request was sent while parked: 2 s later it was still waiting; after restore it completed, but all 10 differed from the baseline, all with the same unrelated text ("!!:\n\nI'm trying to use the `@types/express` package ..."), and HTTP returned success.

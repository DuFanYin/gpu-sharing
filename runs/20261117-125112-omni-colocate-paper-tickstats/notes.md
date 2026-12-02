## Record

Paper TODO: the controller's overhead per tick. The config is exactly the same as v10 (`-100854-r10-e*`) (vLLM-Omni `d64649c41`), plus only `ELASTIC_TICK_STATS=1`: every 500 ticks, each agent records the distribution of tick times and the share of wall time spent in ticks (which changes the controller-code (elastic-lib) hash to 1cc5761b5fb6).

Result: 0 failed, Talker 0 preemptions; whole bursts a48 97.7, a64 118.6, b32 34.5, b48 47.5, t32 39.3, t64 72.7, m64 107.6 s (m64 is slower than v10's three runs at 97.9–102.9 s; the rest are within range). Code2Wav released its graphs once and re-captured once (same as the three v10 runs).

| Process | Median tick (median of per-window medians) | p99 (median window) | Longest | Tick share of wall time: mean / highest window |
|---|---|---|---|---|
| thinker | 0.98 ms | 13.6 ms | 981 ms | 2.5% / 5.0% |
| talker | 0.90 ms | 13.7 ms | 377 ms | 2.5% / 4.6% |
| code2wav | 0.68 ms | 1.9 ms | 896 ms | 2.4% / 6.4% |

The longest ticks are the lend / return actions themselves (clearing the allocator cache 0.3–0.7 s, Code2Wav re-capture about 0.85 s).

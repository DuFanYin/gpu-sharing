The summary in output.txt is empty (the script's `cp` copied ready, which set its mtime to the end of the run, so every sample counted as "before ready"). Rerun of `bench/scripts/lib/memtrace_summary.py` with the mtime of the original mt-llm/ready:

```
process                                  base alloc  max alloc  max peak max reserved  KV max KV mean  (GiB, after ready)
VLLM::EngineCore:llm-605                      40.65      41.44     41.79        42.26   0.294   0.100
python3:dit-1                                 30.23      32.35     33.62        37.07       -       -

Sum of per-process peaks 75.41 GiB; peak of the simultaneous total 74.30 GiB; difference 1.11 GiB
Dynamic part (peak minus minimum): sum over processes 4.50 GiB; simultaneous total 3.39 GiB
```

Per-phase numbers are in the E1b section of `report/4-elastic-memory.md`. vLLM log: KV 12.02 GiB / 157,821 tokens, prefix cache hit rate about 80%.

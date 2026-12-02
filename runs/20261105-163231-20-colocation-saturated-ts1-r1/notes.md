# Observations (2026-11-05)
- One cell of the time-slice confirmation set (`ARMS="shared ts1 ts3" REPEATS=1`, saturated / mixed). During the run, GPU 0: Timeslice Short. Result: 4B 1273 tok/s TPOT 21.79; 1.7B 2405 tok/s TPOT 12.70.
- At the same load, throughput differs by <1% and TPOT by ≤5% across the three settings; the time slice is Default after the run.

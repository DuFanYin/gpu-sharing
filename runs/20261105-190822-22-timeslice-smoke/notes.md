Smoke test: only p2 (2 processes, 1 block each, 2 s). Both processes' libcuda request SET_TIMESLICE 2048 µs, and GET reads back 2048.
On-card slices p10/p50/p90 all 2091 µs, each process on the card 47.8% of the time; whole card idle 4.47%, 912 switches, switch gap 98 µs (p10–p90 all 98).

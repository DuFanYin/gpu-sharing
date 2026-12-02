All 10 cells exit 0; after the run, GPU 0's time slice is back to Default.
- In every cell (including p2-pol3 with compute-policy=Long), libcuda requests SET_TIMESLICE 2048 µs; after the shim rewrites it, GET reads back the rewritten value.
- On-card slices: requested 1024 / 2048 / 4096 / 8192 µs → 1042 / 2091 / 4188 / 8382 µs. Switch gap: 98 µs with 1 block (the same in every cell),
  135 µs with 188 blocks × 1024 threads (p2-full), slice 2077 µs.
- p3: three processes take turns, 2091 µs each, each on the card 31.9%, whole card idle 4.46%.
- p2-ts8192-2048: p0 on the card 78.6% (slice 8382), p1 19.7% (slice 2091).
- p2-pol3 same as p2 (2091 / 98 µs).
- The p2-short20 numbers are unusable: when spin.cu's spin_until is switched back in after `until` has already passed, it leaves the loop at once without recording that gap, so every gap where a short kernel was swapped out near its end goes unrecorded
  (the analysis shows each process "on the card 99.7%", slice 4396 µs = the whole cycle). In the long-kernel cells this affects only the last gap, so they are unaffected. spin.cu is fixed, and this cell was rerun on its own.

Rerun of p2-short20 (2 processes, each launching 20 µs kernels back to back, 188 blocks × 256 threads) with the fixed spin.cu (after being switched back in, it records the gap first and then checks whether to stop). exit 0.
Each process on the card 47.1%; slice p90 2077 µs, plus about half the slices at 0–1 µs (a swapped-out kernel ends less than 1 µs after being switched back in and is recorded as a separate slice);
switch gap between slices of different processes p10–p90 114–116 µs; whole card idle 5.75%.

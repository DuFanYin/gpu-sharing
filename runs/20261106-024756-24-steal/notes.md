Sentinel validation + pickup latency (chain9 step 1, GPU 0). In continuous mode the sentinel reading = spin's true value (p2 52.3%, p3 68.2%, w2x8 80.4%);
when the process's own time slice (8 ms) is longer than the window (5 ms), it reads low (13.2% vs 21.4%, coverage holes 19%); interval sampling always reads 0. With a continuous sentinel attached to an idle process, the neighbor drops from 100% to 47.8%.
Pickup latency: alone p50 49 µs; 2 processes 3.2 ms (same for high / normal priority); 3 processes 6.4 ms; 1.8 ms with a 1024 µs time slice. Findings in report/3-controlling-the-share.md.

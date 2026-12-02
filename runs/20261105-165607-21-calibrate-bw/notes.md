# Observations (2026-11-05)
- GPU 0 calibration, 20 s each. Copy (two 4 GiB blocks copied back and forth with copy_): read + write 1466 GB/s; GPM DRAM BW 81.7% (peak 82.1%), SM active 99.9%, SM 2295 MHz, 265 W, no sw-power-cap. → GPM's DRAM BW% really tops out at about 82%.
- GEMM (bf16 8192³): 262 TFLOP/s; SM 1403 MHz, 300 W, sw-power-cap 100% of the time; DRAM 10.9%. → What hits 300 W is compute-bound load, not bandwidth-bound load.

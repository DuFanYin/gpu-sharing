# Observations (2026-11-05)
- Smoke test: MPS static SM partitions (daemon -S; sm_partition add 12 and 10 chunks = 96 / 92 SMs; this card has 22 chunks, 188 SMs in all; 11 / 11 failed to create, error 915) + nsys, light, 80 requests. Rough look only; not in the summary.
- The partitions really were applied: the two clients' CUDA_MPS_SM_PARTITION values are the two partition IDs.
- Timeline and throughput almost the same as mps50: 4B 315 tok/s, TPOT 11.71, TTFT 148; 1.7B 552 tok/s, TPOT 6.40, TTFT 68; total kernel time 91.0% / 88.8%.

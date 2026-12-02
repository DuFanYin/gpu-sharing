# Observations (2026-11-05)
- Check after fixing mpsc(): mpssm, light, 40 requests per engine. Partitions of 12 / 10 chunks (96 / 92 SMs) were created, each client used one partition, and 0 MPS processes were left at the end. 4B 335 / 1.7B 614 tok/s (few requests; rough look).

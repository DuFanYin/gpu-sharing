## Record

Follow-up experiment for the third review round (r16): static 0.75/0.18/0.05 (total 0.98) + final Talker admission + Code2Wav re-captures once after startup, so that the memory saved by the re-capture goes to the Talker statically. vLLM-Omni `d64649c41`, same load as v10 (a48 a64 b32 b48 t32 t64 m64). Queue script `bench/scripts/review-queue.sh` (kind=s1t).

**Service crashed**: Thinker OOM (Tried to allocate 232.00 MiB. GPU 0 has a total capacity of 95.01 GiB of which 164.38 MiB is free); the first failed request is `req b32-10b`, and everything failed after that, 236 failures. Same in all three runs (s1ta / s1tb / s1tc).

Finding: the roughly 2.9 GiB saved by the re-capture cannot all be handed out statically. 0.72/0.20 + re-capture (r15-a2*), total 0.97, did not crash in three runs, so the static limit lies between 0.97 and 0.98. Next we ran 0.75/0.17 + re-capture (r16-s17*).

# Thinker with online FP8 weights + FP8 KV, upstream default split 0.5/0.25/0.1 (GPU 3)

- Thinker weights 31.69 GiB (59.5 in bf16), KV 11.1 GiB = 242,400 tokens (about 80k in bf16 at 0.75); Talker KV 15.33 GiB. Startup 296 s.
- 4 sequential requests 2.2–2.3 s, with audio; 8 / 32 / 64 concurrent all succeed (3.0–3.3 / 6.0–7.4 / 9.0–11.6 s), health stays at 200; whole-card peak 91.4 GB.
- Code2Wav (budget 0.1 ≈ 9.5 GiB; the default config has no multi-row batches): 7.3 GiB after 8 concurrent, 11.5 GiB at 32, 17.1 GiB at 64: still not bound by its budget (Direction C).
- Note: the 63834 MiB row in the apps list is the thinker of another run on GPU 0. Audio quality was not compared objectively.

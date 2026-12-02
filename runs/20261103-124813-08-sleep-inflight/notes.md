Qwen3-0.6B, L1, KV 2g. For each mode: first send one request with `max_tokens=3000, ignore_eos, temperature=0`, call `/sleep` 1 s later, wait another 2 s, then `/wake_up`.

- abort: `/sleep` returns in 0.66 s; the request ends quickly, HTTP 200, `finish_reason=abort`, 572 tokens; the text is a prefix of the wait result.
- wait: `/sleep` blocks for 4.48 s and returns only after the request finishes (3000 tokens, `length`).
- keep: `/sleep` returns in 0.06 s; 2 s into sleep the request is still waiting; after wake it runs to the end, 3000 tokens, `length`, with text identical to wait, character for character (9961 characters).

In all three cases wake takes 0.06 s, and new requests afterwards take 0.066 s, as normal. Log: L1 sleep frees 3.68 GiB, of which 1.82 GiB is backed up to CPU and 1.86 GiB is discarded; the log never mentions preempt / recompute.

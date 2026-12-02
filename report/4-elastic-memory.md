# 4. Lending memory between the stages of one pipeline

## The question

Chapters 1–3 were about compute: whether two engines take turns or run together, and how the card's time is divided between them. Memory was the easy part, because each engine simply received a fixed fraction of the card at startup. This chapter is about what happens when that fixed division is itself the problem.

Serving systems give each engine, and each stage of a multi-stage model, a fixed slice of GPU memory when they start, and the slice never changes. That is fine when a stage's demand is steady. It is wasteful when several stages share one card and their demand moves: one stage runs out of KV cache and starts preempting requests while the stage next to it has gigabytes of KV cache sitting empty. The natural idea is to let the stages lend memory to each other at run time, so that whichever stage is short can borrow from whichever is idle.

This chapter asks whether that idea holds up, in four steps: whether there is memory to lend at all; whether lending can be done fast enough and safely inside vLLM; how lending compares with simply choosing a better fixed split; and how much of the gain survives a hard look. The last step changed the conclusion more than once, and the chapter records how.

## Setup

The main workload is **Qwen3-Omni-30B-A3B**, served by vLLM-Omni (commit `d64649c41`, on vLLM 0.33.0) with all three of its stages on a single RTX PRO 6000 of machine 2. Qwen3-Omni answers a request in three steps, each a separate stage with its own engine and its own memory:

- the **Thinker** reads the prompt and writes the text answer;
- the **Talker** turns that text into audio codec tokens;
- **Code2Wav**, the vocoder, turns the codec tokens into audio.

A static split gives each stage a fraction of the card, for example 0.75 / 0.15 / 0.05 for Thinker, Talker and Code2Wav. To exercise different parts of the pipeline, one serving session runs a sequence of phases. Each phase is a burst of requests at a given concurrency (a48 means 48 requests at once), and every configuration was run three times:

| Phase | Requests | What it stresses |
|---|---|---|
| a | the same ≈7.4k-token prompt, 512-token spoken answers | the Talker's KV cache |
| b | a different long prompt each, 64-token answers | the Thinker's prefill compute |
| t | different long prompts, text-only answers of 512 tokens | the Thinker's KV cache |
| m | a and b alternating | both stages |
| u | a different prompt each, with audio, so no prefix-cache hits | both stages, more realistically |
| Poisson | 300 s of mixed random arrivals, streaming | time to first token and to first audio |

We report each phase's wall time, the time until the slowest request of the burst finishes, and next to it the per-request median, because the two can disagree: a configuration can finish a burst sooner while making the typical request slower.

Two other setups appear. The cost of the memory operations themselves is also measured on a DGX Spark (GB10), whose CPU and GPU share memory. And a second pairing, Qwen3.8-27B-FP8 with the image model Qwen-Image-2.1 on one card, tests whether a different kind of pipeline shows the same pattern.

## Results

### Is there memory to lend?

Lending only helps if, at the moment one stage is short, another has memory it is not using. We measured this directly, with all three stages at 0.75 / 0.15 / 0.05 and a sampler in each process recording KV usage and allocated memory every 20 ms ([memtrace](../bench/scripts/lib/memtrace/)):

| Load | Thinker KV (7.38 GiB) max / mean | Talker KV (5.83 GiB) max / mean | Code2Wav used / held |
|---|---|---|---|
| short prompts, 256 tokens, bursts 1→8→32→64→8→1 | 6.4% / 0.1% | 5.2% / 0.7% | ≤1.0 / 6.0 GiB |
| ≈7.5k-token prompt, 512-token answers, bursts 1→4→16→32 | 27.6% / 3.8% | **92.9% / 37.2%** | ≤0.9 / 5.6 GiB |

Under short requests every stage has plenty of room, but under long spoken answers the Talker's KV cache fills up, reaching 93%. At exactly those moments the Thinker's cache is empty: at all 1799 samples where the Talker's KV usage is above 80%, the Thinker's is 0. This is a direct consequence of the pipeline. The Thinker finishes writing its text and its requests leave, while the Talker is still turning that text into audio codes. So the stage that is short and the stage that is idle are different stages, at the same moment. Later, with distinct prompts instead of a shared one, we found the opposite: the Thinker is the one that fills up. Which stage runs short depends on the workload.

Two further observations shaped the design. Code2Wav holds about 5 GiB that it does not use (less than 1 GiB is in use at any time); that memory is its CUDA-graph pool and its allocator's cache. And activations, the temporary memory of a forward pass, are not where the room is: the activation peaks of all three processes add up to only 2.2–2.5 GiB.

The LLM-plus-image pairing shows slack but no shortage. While the image model generates, the LLM's 12 GiB KV cache sits completely empty; two 1024² images need only 3.4 GiB more for the diffusion model; and the two sides' peaks barely overlap (the sum of their separate peaks is 75.4 GiB, the peak of their combined use 74.3 GiB). Both fit on the card anyway, so lending could not show a gain there. That is why the rest of the chapter concentrates on Qwen3-Omni, where memory really is tight.

### Can memory be lent quickly and safely?

Lending at run time requires memory that can be released by one process and claimed by another while both are serving. CUDA's virtual-memory API allows exactly that: a process reserves an address range once, and maps physical memory into it (`cuMemCreate`, `cuMemMap`, `cuMemSetAccess`) or unmaps it as needed. We measured what lending and returning 1 GiB this way costs:

| Physical chunk size | SM120 grow | SM120 shrink | GB10 grow | GB10 shrink |
|---|---|---|---|---|
| 2 MiB (512 chunks) | 16.0 ms | 15.4 ms | 56 ms | 33 ms |
| 32 MiB (32 chunks) | 1.9 ms | 1.5 ms | 42 ms | 14 ms |
| 1 GiB (1 chunk) | 2.0 ms | 0.6 ms | 41 ms | 11 ms |

On the RTX PRO 6000 (SM120), chunks of 32 MiB or more cost about 2 ms per GiB; small 2 MiB pages cost eight times as much, mostly in `cuMemSetAccess`, at about 24 µs per page. Moving 16 GiB in 32 MiB chunks takes 31 ms to grow and 24 ms to shrink, fast enough to adjust memory between bursts of requests. The GB10 is an order of magnitude slower whatever the chunk size; the bottleneck there is `cuMemCreate`, which we infer is allocating and zeroing pages. Mapping also disturbs work already running: a bandwidth-bound copy slowed by 1.7% with 2 MiB pages and 13.8% with 1 GiB chunks on SM120, but by 20–47% on GB10, where the CPU and GPU share the same memory.

The next question was whether vLLM's KV cache can be resized this way while it serves. We built a prototype that patches vLLM at run time (no source changes) and resized the KV cache of a Qwen3-4B engine with a 36.5 GiB pool:

| Chunk size | Chunks | Returned when shrunk to 25% | Shrink | Grow |
|---|---|---|---|---|
| none (vLLM as is: one chunk per layer's K or V) | 72 | **0** | — | — |
| 2 MiB | 18684 | 27.35 GiB | 718 ms | 686 ms |
| 32 MiB | 1224 | 26.4 GiB | 99–112 ms | 64–65 ms |
| 256 MiB | 216 | 22.18 GiB | 61 ms | 26 ms |

vLLM's own expandable KV cache maps each of its 72 segments as a single physical chunk, so it can grow but cannot return anything; committing memory in smaller chunks is what makes shrinking possible at all. The chunk size is a trade-off between time and waste, since each segment can only be cut at a chunk boundary: 32 MiB returns 1 GiB less than 2 MiB but is seven times faster, so we used it.

Resizing did not disturb the engine's results. The same 32 requests gave output identical token for token before a shrink, after it, and after growing back. Shrinking while 6 long requests were running freed 26.4 GiB at once, and the requests finished with the same output. When the load no longer fit after the shrink, the prototype waited for the requests holding the end of the pool to finish (235 steps, 3.0 s) rather than preempting anyone; 3 of 24 outputs then differed, but all 24 matched once vLLM's batch-invariant mode was turned on, which shows the difference came from requests being batched differently, not from corrupted memory.

Finally, the memory held by CUDA graphs, which is a large part of what Code2Wav keeps, can also be lent and taken back. A graph replays correctly after its memory pool has been unmapped, lent to someone else, and mapped back at the same address; returning 1 GiB took 0.7–1.8 ms on SM120 and taking it back 2.0–2.8 ms. Three conditions apply. A graph must never be replayed while its memory is unmapped, because that corrupts the whole CUDA context, so replay needs a gate. Libraries allocate workspaces lazily during the first capture, so two graphs can share memory without anyone knowing: cuBLAS's workspace landed in one graph's pool and a second graph used it, until we disabled the workspace with `CUBLAS_WORKSPACE_CONFIG=:0:0`. And vLLM's existing sleep path is too slow for this, taking about 165 ms where the mapping itself takes about 2 ms.

So the mechanism exists, is fast on SM120, and works inside vLLM without changing its source. Before building on it, we needed a fair baseline: the best that a fixed split can do.

### Static splits fail in two ways, and both have simple fixes

We tried a range of static splits with a total budget of 0.95. One constraint shapes all of them: at the default context length of 65536 tokens a single request needs 6 GiB of Thinker KV cache, and the Thinker will not start below about 0.74 of the card, so we capped its context at 16384 tokens.

| Split (Thinker / Talker) | What happens |
|---|---|
| 0.75 / 0.15 | 13–15 requests lost per run in a48 and a64; then the whole service dies with out-of-memory in the b phase, in 3 of 3 runs |
| 0.72 / 0.18 | 13–14 requests lost per run in a64; the service dies in the b phase in 2 of 3 runs |
| 0.70 / 0.20 (called S3) | 2 requests lost per run in a64; the Thinker has only 2.66 GiB of KV cache, so text answers are slow |

No split works: giving the Talker more memory starves the Thinker, and giving the Thinker more loses requests and eventually crashes. Before concluding that only lending can fix this, we looked at why each failure happens, and both turned out to have causes that have nothing to do with how memory is divided.

**The first failure is lost requests, and its cause is that the Talker cannot recover from preemption.** When an engine runs out of KV cache, vLLM preempts a request and recomputes it later. That works for the Thinker, but the Talker is a stage that vLLM-Omni declares cannot replay a preempted request (`recompute_preemption: fail`), so a preempted Talker request simply fails. The fix is admission control for stages that cannot recover from preemption: such a stage reserves room for the requests it is already running (the rest of their prompt plus their expected growth) and queues new requests that would not fit, instead of admitting them and preempting later. We contributed this to vLLM-Omni as vllm-omni#10508 (for issue #10507). It applies only to stages that declare `recompute_preemption: fail`, which covers 14 stages in 11 pipelines, and reuses vLLM's existing `reserved_blocks`.

| On one card at 0.75 / 0.15 / 0.05 | a48 | a64 |
|---|---|---|
| before | 35/48 succeed (100.6 s) | 49/64 succeed (110.8 s) |
| after | 48/48 (114.6 s) | 64/64 (124.1 s) |

Before the change, 28 requests failed because of preemption; after it, none did, and admission started holding requests back once 30–33 were running. The cost is that requests queue, so the burst takes longer. The reproduction posted in the PR, run exactly as written, gives the same picture (34/48 and 50/64 before, 48/48 and 64/64 after), and so does vLLM 0.34 with vllm-omni#11031 (35/48 and 49/64 before, 48/48 and 64/64 after). Under normal load the change costs nothing measurable: with 24 concurrent requests and enough KV cache, bursts took the same time before and after. Only when we fixed the Talker's KV cache deliberately tight did it hold requests back, 2 per burst, and bursts then took 58.1–72.5 s instead of 52.2–57.6 s.

**The second failure is the crash, and its cause is memory that Code2Wav never gives back.** Before capturing its CUDA graphs, vLLM-Omni runs every shape eagerly once to warm up, and the allocator cache left by that warm-up run, about 3 GiB, is never returned. It is this cache, not the Thinker's or Talker's share, that fills the card and makes Thinker-heavy splits crash. The fix is to drop the graphs once after startup and capture them again: Code2Wav then shrinks from 5.3 GiB to 2.2 GiB and stays at or below 2.6 GiB for the rest of the run. With this recapture, the 0.75 / 0.15 / 0.05 split plus admission control, which we call **S1\***, ran without a crash or a lost request in all 7 of its runs, where the same split without recapture had crashed every time. (We also tried `expandable_segments:True`, the usual remedy for fragmentation; it made things worse, because Code2Wav took 10 GiB while warming up and failed to start.)

These two fixes are worth stating on their own, because they need no lending at all: one is a scheduling rule and the other a one-time recapture. With both in place, the static baseline that lending has to beat is much stronger than the one we started from.

### Even with both fixes, no single split is best everywhere

The memory freed by recapture cannot simply be handed to the Thinker. A 0.75 / 0.18 / 0.05 split died of out-of-memory in the first b phase in 3 of 3 runs, and 0.72 / 0.20 survived only with the card at 97.1–97.2 GB of its 97.9 GB. We could have predicted this from runs we already had, because the stages hold 6–7 GB more while serving than right after startup.

Among the splits that survive, none is best in every phase: 0.72 / 0.20 is fastest in the a and m phases, and S1\* in the b and t phases. That is the situation lending is meant for, where the best division of memory depends on what the requests are doing. To make the comparison as hard as possible, we compared lending not with one split but with **the best static split for each phase separately**, a target that no single fixed split can actually reach.

The elastic version starts each stage from S1\*'s split and lends memory at run time. In its final form, over three runs of each load and with no lost requests:

| Phase | Best static split for the phase (s) | Elastic (s) | |
|---|---|---|---|
| a48 | 88.9 | 92.7 | within the static side's own range of 85.8–93.8 |
| a64 | 124.6 | 116.0 | 7% faster |
| b32 | 28.7 | 28.8 | |
| b48 | 43.2 | 41.9 | |
| t32 | 48.2 | 37.9 | 21% faster |
| t64 | 93.8 | 78.1 | 17% faster |
| m64 | 100.2 | 100.0 | |

Lending wins where demand moves within the run: on bursts of text answers, where the Thinker borrows the Talker's idle memory, and on the largest spoken burst, where the Talker borrows the Thinker's. Elsewhere it ties.

On the more realistic load, where every request has its own prompt, the u phases tie with S1\*. The median time to first audio in u48 is 11.1 s against 23.6 s; t64 takes 75–77 s against 92–93 s; under Poisson arrivals the time to first audio is 1.0 / 2.1 s (median / p90) against S1\*'s 1.0 / 2.7 s, and the p90 time to first token for short and text-only requests is 1.6 / 1.2 s against 2.5 / 1.9 s. This load also confirmed that the pressure moves with the workload: with no shared prompt, the Thinker's KV cache averages 66–81% full while the Talker's stays at or below 32%, the reverse of the shared-prompt case above.

The gains have costs, and they should be read together:

- **The Thinker recomputes more.** To give memory back quickly, the elastic version lets vLLM preempt Thinker requests, which are then recomputed: 27–112 times per run in m64 (S1\* never does), and up to 62 times in the u phases (S1\* 2–5).
- **Typical requests in the a phases are slower.** Their per-request median is 6–9 s slower than with 0.72 / 0.20, because more requests run at once; what improves is the time to finish the whole burst.
- **A single request on an idle system is 15% slower per MB of audio.** We did not find the cause; the controller itself takes only about 2.5% of each process.
- **Reclaiming is not instant.** A stage waiting to get its own base memory back waits 4–7 s (Talker) or 1.5–15 s (Thinker), and the Talker posts demand 3–13 times per run, for up to 26 s.

### How the controller works

The elastic version is a controller injected into each stage process ([`bench/scripts/lib/elastic_omni/`](../bench/scripts/lib/elastic_omni/)); it only patches vLLM 0.33 and vLLM-Omni at run time. Each part of its design answers a problem found while building it:

1. **The KV cache lives in virtual memory.** The address range is reserved once, the base size is committed at startup, and physical memory is committed and returned in 8 MiB chunks. Positions that are not committed point to one shared filler page, because vLLM's warm-up touches blocks beyond the base. The pool shrinks by draining, grows in place, and puts borrowed (high-numbered) blocks at the back of the free queue, so that they are the first to drain when they must be returned. New chunks are zeroed on a side stream, off the critical path.
2. **The controller runs before each engine step**, on the engine's main thread, and on a background thread when the engine is idle. A background thread alone would not work, because it cannot take the engine's lock while the engine is busy. The stages exchange their usage, demand and priority through a shared ledger in a directory they all can read.
3. **Each stage starts from the best static split.** This guarantees that no stage ever has less than it would have statically: it lends what it is not using and reclaims it when it needs it.
4. **Only a real shortage counts as demand**: usage above 85%, or a request at the head of the queue that cannot be admitted for lack of free blocks. Queueing caused by compute does not count; otherwise a stage that is merely busy would keep growing its KV cache and squeeze out the memory its activations need. The controller also keeps 3 GiB of headroom before growing, roughly the amount by which the stages' combined working memory rises while serving.
5. **Admission control** protects stages that cannot recover from preemption. This is the part that went upstream.
6. **Memory is reclaimed in order of the cost of preemption.** The Talker and Code2Wav get memory back first, because preempting them loses requests. When they need it, the Thinker, whose requests can be recomputed, holds back its free blocks and lets vLLM preempt its newest request through the normal path. Draining this way takes 0.16 s, against 30–90 s of waiting for requests to finish.
7. **CUDA-graph memory is lent too.** When Code2Wav has been idle for 5 s and another stage is waiting for memory, it drops its 25 graphs (4.4 GiB, in 32 ms) and captures them again when the Talker next has a request (0.85 s, running eagerly meanwhile).
8. **Allocator caches are cleared only when another stage is really short**, and at most once every 5 s per process, because each clear stalls the process for 0.3–0.7 s and the memory is often reallocated right after.

With vLLM's batch-invariant mode on, every one of these mechanisms produced output identical token for token to the unmodified engine, on both SM120 and GB10.

### How the conclusion changed under review

We had the work reviewed four times by an independent reviewer, as one would a paper, and each of the first three reviews changed the comparison:

| Round | Verdict | What changed |
|---|---|---|
| 1 | weak reject | The static baseline received the final admission control, as the elastic version had. A stronger static split (Code2Wav running eagerly, its savings given to the Thinker) and a realistic streaming load were added. |
| 2 | — | We found the cause of the static splits' fragility, Code2Wav's warm-up cache, and fixed it with recapture, which made S1\* the strongest static baseline. Against it, the elastic gain shrank from about 2× on text bursts (against S3) to about 20% where demand moves. A sweep of arrival rates showed S3 becoming unstable between 0.3 and 0.4 requests per second, while S1\* and the elastic version stayed stable up to 0.5. Without admission control, the elastic version still lost no requests, because the Talker could borrow 12.1 GiB. |
| 3 | weak reject | The comparison moved to the best static split per phase, and the elastic version took S1\*'s split as its base. |
| 4 | reject; this round tried to refute the work at its root | see below; the paper draft was paused |

The fourth review raised points we checked and could not dismiss:

- **A quantized KV cache would probably remove the shortage.** In the elastic runs, the Thinker used at most 13.4 GiB (t32) and the Talker at most 11.0 GiB (a64), about 1.8–1.9 times the size of S1\*'s pools. FP8 KV cache doubles the capacity of both pools, so a single static split with FP8 KV might match the elastic gains. The experiment that would decide this, S1\* with `kv_cache_dtype=fp8` on both loads, was not run.
- **0.75 / 0.15 / 0.05 is not vLLM-Omni's default single-card split**, although the draft says so in places. We chose it ourselves, after 0.5 / 0.25 / 0.1 failed to start. Upstream's only single-card configuration is 0.60 / 0.22 / 0.10, and it requires MPS.
- **The gains depend on the load.** The a64 gain relies on the shared prompt hitting the prefix cache; in the t phases the Talker is idle anyway; and the load is artificial (repeated text, temperature 0, no audio or image input, 10 s idle between phases). By per-request median, the elastic version is 17% slower than S1\* in a64. The amount of audio produced per phase also varies by about ±8% between configurations, which is the same order as some of the gains.
- **What holds up**: bursts of text answers are consistently about 21% faster, and under Poisson arrivals the time to first audio at p99 is 3.4–3.5 s for the elastic version against 7.4–8.2 s for S1\*.

## Why

A fixed split has to cover each stage's own peak, and the stages' peaks do not coincide: the Talker peaks after the Thinker has finished, and which stage peaks at all depends on whether the prompts are shared. The sum of the stages' separate peaks is therefore much larger than the peak of their combined use (in one run, the stages' individual rises added up to about 8 GiB while their combined rise was only about 2.6 GiB), so lending can serve both peaks from the same memory.

But the two hard failures we started from were not about dividing memory at all. One was a stage that must not be preempted, the other a cache that nobody returned. Once both were fixed without any lending, what lending adds is only what remains: the part of a moving demand that the best fixed split cannot cover.

## What it means

- **Anyone putting a multi-stage pipeline on one card should apply the two static fixes first**: admission control for stages that cannot recompute a preempted request, and recapturing CUDA graphs after the warm-up. They turn lost requests and crashes into queueing, and need no change to how memory is divided.
- **Lending memory at run time is cheap on SM120**, a few milliseconds per GiB in 32 MiB chunks, and it can be done inside vLLM by patching it at run time. It pays off, by about 20%, only where demand moves between stages within a run, and it costs extra recomputation.
- **A quantized KV cache should be tried before building elasticity.** It may remove the shortage that elasticity exists to solve.

## Limits and open questions

- One card type, one model family and synthetic loads. On GB10, lending is ten times slower and disturbs running work.
- The quality of the generated speech (word error rate, voice) was not measured.
- Growing a pool checks the free memory and then maps it, with no lock between processes; the 3 GiB headroom is the only safeguard against two stages growing at once.
- Admission control estimates growth with a half-life of 30 minutes, while a run lasts about 10, so in practice the estimate never decays; a request that grows more than past ones can still be preempted.
- The compute and energy cost of the extra Thinker recomputation was not quantified. There is no comparison against an existing elastic KV system combined with the two static fixes, and MPS was not considered.
- Since vLLM-Omni moved to vLLM 0.34 (vllm-omni#10365), the controller's virtual-memory KV pool could be replaced by vLLM's own expandable KV cache. This was not done.
- Runs before strategy version 9 did not save the controller code they used; only their notes describe it.

## Evidence

| Claim | Runs |
|---|---|
| Memory to lend between stages | `20261116-231432`, `20261116-233735` |
| An LLM with an image model | `20261116-235151` |
| Cost of virtual-memory operations | `20261116-232835` (SM120), `20261116-232944` (GB10) |
| Graph memory returned and taken back in place | `20261116-233251` (SM120), `20261116-233545` (GB10) |
| Resizing a KV cache while serving | `20261116-234100`, `20261116-234506`, `20261116-234730`, `20261116-234955`; chunk sizes `20261116-235140` |
| Static splits failing; S3; the first elastic comparison | `20261117-082257`, `20261117-083835`, `20261117-083853`; elastic v10 `20261117-100854` |
| Admission control, before and after | `20261117-110947` (before3 / after3); the PR's reproduction `20261117-121617`, `20261117-121620`; on vLLM 0.34 `20261124-005617`, `20261124-005618`; normal load `20261126-231709` … `20261127-001750` |
| Round 1 additions | `20261117-133828`, `20261117-133832`, `20261117-134831`; stronger static `20261117-133836`, `20261117-135516`, `20261117-135545`, `20261117-140556`, `20261117-140606`, `20261117-140624`; realistic load `20261117-141705` … `20261117-144231` |
| Round 2 additions: recapture, S1\*, rate sweep, ablation, sensitivity | the 38 `r15-` runs, `20261117-163346` … `20261117-201544` |
| Round 3 and the final comparison | static `20261117-194036`, `20261117-194051`, `20261117-194106`; final elastic `20261117-195918`, `20261117-201645`, `20261117-203215` (original load), `20261117-195933`, `20261117-203130`, `20261117-203345` (unique prompts) |
| The split is not upstream's default | `20261116-032739` |

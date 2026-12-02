# 1. Taking turns

## The question

The simplest way for several models to share one GPU is not to run them at the same time at all. Only one engine is awake and serving; the others are parked somewhere cheaper, and when a request arrives for a parked model, the current engine steps aside and the parked one comes back. This is how most people would first try to fit many rarely used models onto one card, and it avoids the compute contention that chapter 2 measures. It raises three practical questions, which this chapter answers:

1. **Where should an idle engine be parked?** Parking can mean keeping the engine's process alive with its memory released, moving the whole process off the GPU, or killing it. Each option leaves something behind (GPU memory, host memory, page cache) and costs something to undo.
2. **What does a switch cost?** How long it takes to bring a parked engine back decides whether switching can happen per request, per minute, or only rarely.
3. **What goes wrong?** Mechanisms that are rarely used in production tend to have sharp edges, and we found several.

There are four ways to park an engine, and we tried all of them:

- **vLLM's sleep mode.** At level 1 (L1), the engine copies its weights to host memory and frees its KV cache, then copies the weights back on wake. At level 2 (L2), it drops the weights entirely and reloads them from disk (in practice from the page cache) on wake.
- **CUDA checkpoint.** libcuda's `cuCheckpointProcess*` calls, made from outside the engine through ctypes, move a whole GPU process, including its CUDA context, out of GPU memory, and restore it later.
- **Transparent swapping with Nixie** (OSDI '26). An `LD_PRELOAD` shim intercepts the application's CUDA allocations and kernel launches, and a daemon swaps processes' memory in and out behind their backs. vLLM was not on Nixie's list of supported applications, so part of this chapter is simply finding out whether it works.
- **Stopping** the process and starting it again from scratch, the baseline every other option must beat.

## Setup

All measurements in this chapter ran on machine 1 with vLLM 0.33.0 ([method](0-method.md)). The main models are Qwen3 0.6B, 1.7B and 4B, each with its KV cache fixed at 2 GB and with caches warm; only one is awake at a time, and requests rotate between them. Qwen3-8B-FP8 shows how the costs grow with a larger model, and Qwen3-Embedding-0.6B checks that the same mechanisms work for a model that returns embeddings instead of text.

Two terms are used throughout: to **park** an engine is to move it out of GPU memory, and to **restore** it is to bring it back to the point where it can serve again. Restore times never include the request itself.

## Results

### What a switch costs

The first measurement compares the three native ways of bringing a model back: restarting the process, waking from sleep L1, and waking from sleep L2 (which reloads the weights).

| Model | Weights | Restart | Sleep L1 wake | Sleep L2 wake + reload | GPU memory awake / asleep |
|---|---|---|---|---|---|
| 0.6B | 1.12 GiB | 22–25 s | 0.06 s | 0.16 s | 4986 / 1216 MiB |
| 1.7B | 3.22 GiB | 25–27 s (first time 45 s) | 0.11 s | 0.33 s | 7634 / 1730 MiB |
| 4B | 7.56 GiB | 26–28 s (first time 45 s) | 0.22 s | 0.78 s | 12302 / 1998 MiB |

The difference between the columns is two orders of magnitude. A restart costs 22–28 s whatever the model size, while waking from sleep costs tenths of a second. Swapping between two engines that take turns with L1 takes about 0.16 s in total: putting one to sleep takes 0.05–0.11 s and waking the other 0.06–0.12 s. Sleeping at L2 is almost free (0.02 s), because nothing is copied, but the wake is slower because the weights must be reloaded.

The last column already shows the catch, which the next sections return to: a sleeping engine does not release all of its GPU memory.

### Where to park an idle engine

Sleep alone leaves memory on the card, and CUDA checkpoint can remove it. Combining the two gives four tiers, from fast and expensive to slow and free:

| Tier | How | GPU memory left (0.6B / 1.7B / 4B) | Extra host memory | Restore (0.6B / 1.7B / 4B) |
|---|---|---|---|---|
| Warm | sleep L1 | 1.2 / 1.3 / 1.4 GB | about 1.6× the weights (3.0 / 5.7 / 11.4 GB) | 0.06 / 0.11 / 0.22–0.26 s |
| Cold | sleep L1, then checkpoint | 0 | warm + 1.2–1.4 GB | 0.41–0.64 / 0.53–0.67 / 0.80–0.96 s |
| Cold, low memory | sleep L2, then checkpoint | 0 | 1.2–1.4 GB | 0.39–0.44 / 0.56–0.60 / 0.96–1.00 s |
| Stopped | kill the process | 0 | 0 | 22–28 s |

The larger Qwen3-8B-FP8, with 8.85 GiB of weights, follows the same pattern: the warm tier restores it in 0.25 s but holds 13.9 GB of host memory, and the cold low-memory tier restores it in 1.19 s (2.07 s the first time, while the page cache was still cold) with only 2.4 GB of host memory.

Several conclusions follow from this table and the experiments around it.

**A checkpointed engine holds no GPU memory at all**, and serves normally after it is restored. Checkpointing does not even require the engine to be asleep: an awake 0.6B was parked in 1.08 s and restored in 0.54 s. It is also robust: 30 rounds of L2 sleep plus checkpoint on the 1.7B gave output identical to the baseline every time, and requests that arrived while the engine was checkpointed simply waited and were answered correctly after the restore.

**The two cold tiers restore equally fast, but L2 uses an order of magnitude less host memory.** L1 keeps a full copy of the weights in host memory; L2 keeps nothing and reloads the weights from the page cache. That makes L2 plus checkpoint the better cold tier in almost every case. Its one dependency is the page cache: when we evicted the 4B's model files from it, restore went from about 1.2 s to 3.2–5.7 s, because the weights then had to come from NVMe. Even that is 5–8× faster than a restart.

**Restoring two engines at once saves almost nothing.** From the warm tier, restoring the 0.6B and the 1.7B together took 0.15–0.17 s, the same as one after the other (0.16–0.17 s), because a single L1 wake already uses all the PCIe bandwidth. From the cold low-memory tier, parallel restore saved 15–20% in total but made each engine individually slower (the 0.6B took 0.61–0.71 s instead of 0.40–0.44 s). When several parked models are needed at once, it is better to restore them one at a time, most urgent first.

**The same mechanisms work for an embedding model.** Qwen3-Embedding-0.6B woke from L1 in 0.05 s and from L2 (in steps, see below) in 0.22 s, and restored from L2 plus checkpoint in 0.52 s, with output vectors bit-identical to the ones before it slept. One oddity is worth knowing: vLLM still gives an embedding model a KV cache sized as a fraction of the card (2.94 GiB at a utilization of 0.05), which it can never use; `--kv-cache-memory-bytes` shrinks it.

### A sleeping engine is not empty

Even after sleeping, each engine kept 1.2–2.0 GB on the card, more for larger models. We broke this down. About 0.7 GB is the CUDA context itself: an empty process that does nothing but create a context holds 676 MiB. The rest is memory that torch allocated and that sleep mode does not manage, including about 0.25 GB of CUDA graphs: a sleeping 0.6B holds 1234 MiB, but only 980 MiB in eager mode, where there are no graphs. Calling `empty_cache` changes nothing, because sleep frees its memory directly, behind torch's allocator, so torch's own counters never see a change.

vLLM has a flag, `--sleep-mode-offload-cudagraph`, intended to move the graphs off the card too. In our runs it did not lower the memory a sleeping engine held, while upstream reports savings of 0.3–9 GB, so we may have used it incorrectly; we leave this as unresolved. What we did measure is a side effect: the flag invalidates the compile cache, so startup goes from about 4 s to about 21 s.

In practice, this residue means that with one process per engine, ten sleeping models cost 12–20 GB of GPU memory before any of them does any work, and only checkpointing removes it.

### Transparent swapping with Nixie

Sleep mode requires the engine's cooperation: someone has to call `/sleep` and `/wake_up`. Nixie promises the same result without cooperation, by swapping memory underneath an unmodified application. We first checked whether vLLM survives this at all.

It does. vLLM served correctly under Nixie on its own, and also while being swapped: two rounds of strict alternation between two engines (28 requests) were all correct, and two engines with 4 concurrent requests each stayed correct while 1.9–2.75 GiB of memory moved back and forth between them. With `VLLM_BATCH_INVARIANT=1`, all 80 answers were identical to the baseline. Without it, 71 of 80 matched, against 78 of 80 for a control run without Nixie; every mismatch was a fluent alternative answer, caused by time-sharing changing how requests were batched, not by corrupted memory. A single engine under Nixie showed no measurable steady-state overhead (66.7 ms against 66.4 ms per 32-token request), though it took twice as long to start: 15.3 s against 7.6 s, with warm caches in both cases.

What matters for taking turns is the cost of a switch:

| Case | Data swapped out | First request after switching engines | Next request to the same engine |
|---|---|---|---|
| No Nixie | — | 0.066 s | 0.066 s |
| Nixie, everything fits | 0 | 0.26–0.32 s | 0.066 s |
| Nixie, `--pool 10g` | 2.0–2.9 GiB | 0.34–0.40 s | 0.064 s |
| Nixie, `--pool 8g` | 3.9–4.6 GiB | 0.42–0.47 s | 0.065 s |

Even when no data has to move, the first request after a switch takes about 0.2 s longer. That cost comes from Nixie's time-sharing itself: noticing that one application is idle, switching it out, and switching the other in. Moving data adds to it. So Nixie's best case, about 0.26 s, is slower than vLLM's own L1 swap of about 0.16 s.

Getting this far required four fixes to Nixie, all in our fork in [`third_party/nixie/`](../third_party/nixie/) and none yet sent upstream:

1. **It never swapped anything out on a shared card.** Its `--device-limit` is a cap on each process separately, not a budget for all of them together, and an application only asks the daemon to swap others out when one of its own allocations actually fails. With 21 GB still free on the card, nothing ever failed, so Nixie kept handing out memory until the card was full. Our fork adds a global pool, `--pool`, that caps all managed processes together; under an 8 GB pool they used 7.66 GiB (9.35–10.23 GiB under a 10 GB pool, slightly over, most likely because of small allocations below its tracking threshold and the CUDA contexts).
2. **An impossible migration left the application hanging forever.** When the daemon could not make room, it logged `Cannot create migration task` and never answered; the waiting application was killed after 13 minutes. The fork resumes the requester and lets its allocation retry and succeed or fail on its own.
3. **`nixie run` did not forward signals.** It spawned the application and waited, so killing `nixie run` left the application orphaned, still holding 7.8 GB of GPU memory. The fork replaces itself with the application (`exec`).
4. **The daemon left its socket behind when killed with SIGTERM**, and the next daemon's failure to bind surfaced later as an unrelated panic. The fork handles SIGTERM, binds before starting work, removes stale sockets, and exits with an error code.

Three smaller problems remain upstream: `--shmem` must be a multiple of 128 MiB although the documentation says 2 MiB, and it panics otherwise; the default build needs `nvcc`; and the shim does not intercept the driver-level `cuLaunchKernel` that Triton kernels use. We saw no corruption from the last one at our scale, but that does not prove it safe.

### Traps in sleep mode

Using sleep mode in earnest exposed three behaviors that are easy to get wrong.

**Waking from L2 in one call serves garbage.** Requests that arrive while an engine is asleep wait in its queue, which is the right behavior. But `/wake_up` without arguments resumes scheduling as soon as it returns, and after an L2 sleep the weights are not back yet at that point. The queued requests therefore run on weights that are not there, and come back as unrelated text, with HTTP 200 and no error. In our test, all 10 of 10 queued requests were wrong. Waking in steps avoids it: `wake_up?tags=weights`, then `reload_weights`, then `wake_up?tags=kv_cache`. The engine then schedules nothing until it is whole, and all 5 of 5 queued requests were right. An earlier upstream report of garbage after L2 sleep had been closed as a user error (no reload); in our case the reload did happen, and the problem is the window between the two steps. We reported it as vllm#65325, with a fix proposed in vllm#65326 (chapter 5).

**`/sleep` cuts off running requests by default.** Its default `mode=abort` ends requests that are in flight and still returns HTTP 200; the client receives a partial answer with `finish_reason=abort` and, unless it checks, treats it as complete. `mode=wait` blocks until the requests finish. `mode=keep` pauses them, and after the wake they run to completion with output identical to an uninterrupted run. An arbiter that puts engines to sleep therefore does not need to track in-flight requests itself, as long as it never uses the default.

**Waking without enough free memory fails cleanly.** We hit this once by accident: with the 4B awake, waking an 8B-FP8 needed more than the free memory, and `/wake_up` failed with `CUDA Error: out of memory` instead of hanging. What state the engine is in afterwards, and whether it can be woken again, we did not test.

### Keeping two engines awake instead

If switching costs too much, the alternative is to keep both engines resident and serving. That avoids the switch but brings back the contention that taking turns avoids: memory can be divided by ratio, compute cannot. With the 1.7B serving 16 concurrent long generations, short 32-token requests to the 0.6B went from 0.065 s to 0.134 s at the median. Chapter 2 measures this case properly.

## Why the numbers look like this

The switch costs follow directly from what each mechanism has to move:

- **An L1 wake is a copy over PCIe** at about 34 GB/s, close to the bandwidth of PCIe 5.0 x16. It therefore scales with the size of the weights: 16 GB of weights would take about 0.5 s. The price is keeping that much host memory per sleeping model.
- **An L2 wake reloads the weights from the page cache** at about 10 GB/s and needs no host memory of its own. From NVMe, when the page cache has been evicted, it drops to 1.3–2.4 GB/s.
- **A checkpoint restore has a fixed cost of about 0.3–0.5 s**, whatever the size of the data. For small models the cold tier is therefore several times slower than the warm tier, and the gap shrinks as models grow. The cold low-memory tier's restore is roughly 0.4 s plus the weights at about 8 GB/s.
- **A restart is almost entirely fixed startup cost**: loading the framework, compiling, capturing graphs. It barely depends on model size.
- **Nixie's switch costs about 0.2 s even with nothing to move**, because of its own scheduling: deciding that one application is idle, switching it out and switching the next in.

## What it means

For each idle model, the choice of tier comes down to how soon it will be needed and what memory is available:

| An idle model that… | Park it | It holds | It restores in |
|---|---|---|---|
| is likely needed again within seconds to tens of seconds, and fits on the card | warm (sleep L1) | 1.2–1.7 GB GPU, about 1.6× its weights in host memory | 0.1–0.25 s |
| is anything else, as long as its files stay in the page cache | cold low-memory (sleep L2 + checkpoint) | no GPU memory, 1.2–2.4 GB host | 0.4–1.2 s |
| cannot keep host memory or page cache either | stopped | nothing | over 20 s |

The cold tier with L1 has no use: it restores no faster than the L2 version and holds ten times the host memory. In the cold tier, the number of models one card can host is limited by host memory and the page cache, not by GPU memory, which changes what "fits on one card" means.

For a component that switches engines on demand, the measurements suggest a design:

- **Use the engines' own sleep and wake as the main path**, and keep transparent swapping as the fallback for applications that cannot be told to sleep. L1 swaps in about 0.16 s; Nixie never does better than 0.26 s and needed four fixes to work at all.
- **Wake the target first, and park the previous engine after serving**, when memory allows. Parking is then off the request's critical path.
- **When several parked models are needed at once, restore them one at a time**, in order of priority.
- **Always wake from L2 in steps, and never call `/sleep` with its default mode**: `keep` when speed matters, `wait` to drain first.

## Limits and open questions

- Machine 1 was shared with other work, and every number in this chapter comes from one day.
- The state of an engine after a wake that ran out of memory, and whether it can be woken again, were not tested.
- Whether `--sleep-mode-offload-cudagraph` saves memory when used as intended remains unresolved.
- Nixie's gap for driver-level launches (Triton) is neither proven safe nor shown to cause harm.

## Evidence

| Claim | Runs |
|---|---|
| Switch costs; memory of a sleeping engine | `20261103-114649`, `20261103-115143`, `20261103-115423`; `20261103-124424`, `20261103-124520`, `20261103-124617`, `20261103-125636`, `20261103-125735` |
| Parking tiers | `20261103-124424`, `20261103-130214`, `20261103-130011`, `20261103-130413`, `20261103-125858`; 8B-FP8 `20261103-133337`, `20261103-133550`; page cache evicted `20261103-134522` |
| Parallel restore | `20261103-142736`, `20261103-142609` |
| Repeated checkpoint; requests arriving while parked | `20261103-131035`, `20261103-131425` |
| Embedding model | `20261103-133808` |
| L2 wake garbage and the stepwise fix | `20261103-131258`; `20261103-131035` (one call, 10/10 wrong); `20261103-131425` (in steps, 5/5 right) |
| `/sleep` modes | `20261103-124813` |
| Wake out of memory | `20261103-140651` |
| Two resident engines contending | `20261103-131800` |
| Nixie correctness and overhead | `20261103-112634`, `20261103-112804`; `20261103-123545`, `20261103-123715`, `20261103-133935`, `20261103-134038`, `20261103-134147`, `20261103-134300` |
| Nixie switch cost | `20261103-114952`, `20261103-114541`, `20261103-115046`, `20261103-123715`, `20261103-123545` |
| Nixie issues and fixes | no swap-out: `20261103-115046`, `20261103-120551`; hang: `20261103-120828` (fixed in `20261103-123545`); signals: `20261103-112634` (fixed in `20261103-113710`); socket: `20261103-112853` (fixed in `20261103-113710`); `--shmem`: `20261103-113540` |

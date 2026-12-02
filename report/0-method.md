# 0. Method

This chapter describes how every measurement in the report was made: on which machines, with which software, against which references, under which loads, what was sampled while the experiments ran, how often each experiment was repeated, and which measurement mistakes we made and corrected along the way. The later chapters state their own setup briefly and refer back here for the details, so that the same definitions are not repeated five times.

## The question, and how the report is divided

Running several inference engines on one GPU is common in practice. Teams put a chat model, an embedding model and a document parser on the same card because buying a card per model is expensive, and because most models are idle most of the time. vLLM supports this only loosely: each `vllm serve` process takes a fraction of the card with `--gpu-memory-utilization`, and everything else, from how the processes share compute to what happens when one of them needs more memory, is left to the GPU driver and to whoever deploys the system. There is no upstream guidance on how to do it well ([vllm#60599](https://github.com/vllm-project/vllm/issues/60599) asks exactly this question).

We wanted to know, with measurements rather than intuition, what sharing a card actually costs, where the cost comes from, and what can be done about it. A card can be shared in three fundamentally different ways, and the report takes them one at a time:

| Part | How the card is shared | Chapters |
|---|---|---|
| Taking turns | only one engine is awake and serving at any moment; the others are parked somewhere cheaper and brought back when needed | [1](1-taking-turns.md) |
| Running at the same time | two engines are both resident in GPU memory and both serving requests, so they compete for compute | [2](2-sharing-the-card.md), [3](3-controlling-the-share.md) |
| Lending memory at run time | the stages of one multi-stage pipeline sit on one card and borrow memory from each other as their demand changes | [4](4-elastic-memory.md) |

Chapter 5 lists what these experiments led us to send upstream to vLLM and vLLM-Omni.

## Machines

Three machines were used. They differ in ways that matter for the results, so each chapter names the one it ran on.

| | Hardware | Used in |
|---|---|---|
| **Machine 1** | a workstation with one RTX PRO 6000 Blackwell, shared with other work while we measured | chapter 1 |
| **Machine 2** | 4× RTX PRO 6000 Blackwell Max-Q: 96 GB of memory each, compute capability SM120 with 188 SMs, a 300 W power cap; NVIDIA driver 610.43.02, in which the GSP firmware on the card does the scheduling; CUDA 13.0 | chapters 2, 3 and 4 |
| **DGX Spark** | GB10 (SM121), whose CPU and GPU share one pool of LPDDR memory | chapter 4, where the cost of virtual-memory operations is compared |

The Max-Q edition's 300 W power cap turns out to shape several results in chapter 2: a single inference engine is already enough to drive the card to its cap, so anything that adds concurrent work on the card also lowers its clock.

Machine 2's cards are on NVIDIA's list of MIG-capable GPUs, but only after being switched into compute mode with the DisplayModeSelector tool. That is a firmware-level change that needs a reboot and a tool NVIDIA provides on request, and the cards were not switched (`nvidia-smi -q` reports MIG Mode as N/A). **MIG is therefore not measured anywhere in this report**, even though it is the strongest form of isolation NVIDIA offers.

## Software and models

- **vLLM 0.33.0** with torch 2.14.0+cu130 is the engine in every experiment unless a section says otherwise. The one exception in chapter 4 is the experiment that resizes a KV cache while it serves, which needed the expandable KV cache of the vLLM nightly `0.34.0rc1.dev302`; the admission-control reproduction in chapter 4 was also repeated on vLLM 0.34 after it was released.
- **vLLM-Omni** at commit `d64649c41`, running on vLLM 0.33, serves the Qwen3-Omni pipeline in chapter 4.
- **Models.** Chapter 1 uses Qwen3 0.6B, 1.7B and 4B, Qwen3-8B-FP8 for a larger model, and Qwen3-Embedding-0.6B for a model that produces embeddings instead of text. Chapters 2 and 3 use one fixed pair, Qwen3-4B and Qwen3-1.7B, so that every placement is compared on the same engines. Chapter 4 uses Qwen3-Omni-30B-A3B, and also pairs Qwen3.8-27B-FP8 with the image model Qwen-Image-2.1.
- **Nixie** is a research system for transparent GPU swapping (OSDI '26). We use our fork of XOR-op/Nixie at `eebf583`, which is in [`third_party/nixie/`](../third_party/nixie/) together with the four fixes chapter 1 describes.

## Comparing co-location against a reference

A co-location result means nothing without a reference. "The 4B engine runs at 255 tokens per second when it shares a card" is not informative until we know what it would have done without sharing. Chapters 2 and 3 therefore compare every placement against the same two references:

- **Solo**: one engine alone on the whole machine.
- **Split**: two engines on one machine, one GPU each, running at the same time. This is the best case for two engines: nothing on the GPU is shared, but the host (CPU, memory bus, PCIe root) is.
- **Co-located**: two engines on the same GPU, running at the same time.

The difference between solo and split is the share of the loss that comes from the host; the difference between split and co-located is the share that comes from the GPU. We measured both, so that a GPU effect is not mistaken for a host effect.

Two quantities are reported throughout:

- **Retained**: an engine's throughput when co-located, as a fraction of its throughput in split, where split is measured on the same machine on the same day.
- **Sum of retained ratios**: the two engines' retained fractions added together. A sum of 1.0 is what two engines would get if they took perfectly clean turns owning the whole card, with no time lost when switching; split, with a card each, is 2.0 by definition. A sum below 1.0 means sharing wastes part of the card; a sum above 1.0 means the engines genuinely use the card at the same time.

The two engines in chapters 2 and 3 are **Qwen3-4B and Qwen3-1.7B**, each started with `--kv-cache-memory-bytes 8g` and `--max-num-seqs 64`. They are started one after the other, not together. When engines size their KV cache as a fraction of the card and start at the same moment, each one's memory probe sees the memory the other is still allocating, and they all fail: three Qwen3-0.6B engines started together computed their available KV memory as −1.6 to −4.2 GiB (`20261103-130827`). Starting them one at a time (`20261103-130708`), or starting them together with an absolute KV size (`20261103-130907`), both work.

### Loads

Three loads are used throughout chapters 2 and 3, chosen to cover the cases a shared card actually sees: two lightly used engines, two engines that are both saturated, and a prefill-heavy engine next to a decode-heavy one.

| Name | 4B (engine 0) | 1.7B (engine 1) |
|---|---|---|
| light | 512 input / 256 output tokens, concurrency 4 | the same |
| saturated | 512 / 256, concurrency 32 | the same |
| mixed | 2048 / 64, concurrency 16 (prefill-heavy) | 128 / 512, concurrency 16 (decode-heavy) |
| pp | prefill-heavy | prefill-heavy |
| dd | decode-heavy | decode-heavy |

The pp and dd loads appear only in the power measurements of chapter 2, where we needed to compare all three pairings of prefill and decode.

### Symmetric measurement

If two engines are measured at the same time, one of them always finishes first, and from that moment the other runs alone on the card and looks better than it really is. To keep both engines under load for their whole measurement window, both start measuring at the same moment, and whichever finishes first is immediately followed by a filler client that was started in advance and is waiting ([`bench/scripts/lib/filler.py`](../bench/scripts/lib/filler.py)). The filler keeps sending the same load until the other engine is done. This sounds like a detail, but the first version of the experiment got it wrong and underestimated the loss by a large margin (see the mistakes at the end of this chapter).

## What was sampled while the experiments ran

| Source | Rate | What it records |
|---|---|---|
| `nvidia-smi`, written to `gpu.csv` | every 100 ms per GPU | utilization, SM and memory clocks, power draw, throttle reasons, temperature |
| NVML GPM, written to `gpm.csv` | continuously | SM activity, SM occupancy, DRAM bandwidth; unlike nsys's hardware metrics, it needs no root |
| nsys | a 3 s window, when `NSYS=1` | kernel timelines of both engines; its GPU hardware metrics need root (`RmProfilingAdminOnly=1`), so hardware counters come from GPM only |
| the GPU global timer (`%globaltimer`) | inside our own probes | when a process is on the GPU and when it is switched out, on a clock the whole GPU shares, so readings from different processes can be compared directly |
| memtrace ([`bench/scripts/lib/memtrace/`](../bench/scripts/lib/memtrace/)) | every 20 ms per process | torch's allocated and reserved memory and vLLM's KV block usage, inside each vLLM-Omni stage (chapter 4) |

## Probes below vLLM

Some questions in chapters 2 and 3 cannot be answered by watching vLLM, because they are about how the GPU itself schedules processes. For those we wrote small probes that run without any inference engine:

- [`spin.cu`](../bench/scripts/lib/spin.cu) is a kernel that spins and records, by the global timer, every gap in which it was not running. Several processes running it at once show exactly how the GPU hands out time.
- [`rmtrace.c`](../bench/scripts/lib/rmtrace.c) is an `LD_PRELOAD` shim that records the time-slice requests libcuda sends to the driver, and can rewrite the requested value.
- [`rmctl.c`](../bench/scripts/lib/rmctl.c) is an `LD_PRELOAD` shim that keeps a handle to the process's own channel group (the TSG, the unit the GPU schedules) and takes pause, preempt and time-slice commands from a named pipe.
- [`sentinel.cu`](../bench/scripts/lib/sentinel.cu) and [`pickup.cu`](../bench/scripts/lib/pickup.cu) are the steal-time sentinel and the pickup-latency probe of chapter 3.

## Repeats and noise

| Experiment | Repeats per cell | Spread between repeats |
|---|---|---|
| Co-location main matrix (split, time-sliced, MPS and its variants, × 3 loads) | 3, with the placement order rotated on each repeat | at most 1% in throughput |
| CUDA graph and eager matrix | 3 for graph and eager, 1 for no-graph | at most 2% |
| Splitting the card between engines with time slices | 2 | at most 1% |
| Power pairing and power caps | 1 (3–4 for mixed at 300 W) | not checked for pp and dd |
| Qwen3-Omni elastic memory | 3 per configuration; rate sweeps and sensitivity checks 1 | large: one configuration's phase wall time varied by about 20% between two sets of runs |

Where a result rests on a single run, the chapter says so. Throughput from runs recorded with nsys is never used in any table: nsys adds 9–19% overhead to engines that launch many small kernels (`20261105-131234`), so those runs serve only to show timelines.

The co-location numbers are stable enough that differences of a few percent are real. The elastic-memory numbers in chapter 4 are not: the same configuration could finish a burst in 82 s in one set of runs and 100 s in another, which is why chapter 4 only compares configurations that ran side by side in the same set, and why its review history pays so much attention to whether a gain is larger than this noise.

## Measurement mistakes we made, and how they were fixed

Several early results were wrong because of the measurement itself rather than the system. They are listed here because each one would be easy to repeat.

- **A filler that starts late hides the loss.** The first version used `vllm bench serve` as the filler. It generates all of its prompts before sending any, which left gaps of 12–28 s in which the second engine ran alone on the card. During those gaps the engine under test looked faster than it was: a co-located 4B under saturated load measured −38% when the real loss was −54% (`20261104-145345`). The filler client now waits, ready, and starts sending 29 ms after the other engine's measurement ends (`20261104-161531`), and every affected cell was measured again (`20261104-161750` … `20261104-171927`).
- **CUPTI counts a suspended kernel as running.** Under time-slicing, a kernel that is switched out keeps its interval open in the trace, so two engines' kernel intervals appeared to overlap 90% of the time even though the two never ran at once. Whether kernels really run concurrently has to be judged by whether their start events interleave, not by whether their intervals overlap (`20261105-125741`, `20261105-130450`).
- **The host clock is not a GPU clock.** `CLOCK_REALTIME` is adjusted by NTP and drifted 47 µs per second against the GPU global timer; even `CLOCK_MONOTONIC_RAW` drifted 10 µs per second. Probes that compare times on the GPU use only GPU clocks.
- **Nothing else may touch a GPU while a matrix runs.** [`bench/matrix-20`](../bench/matrix-20) checks that the whole machine is clean before each cell. A quick test we ran on another GPU of the same machine once stopped a matrix in the middle.
- **Shell traps.** zsh does not split `env $e` on spaces, so MPS was silently off in the first MPS smoke test. `wait "${arr[@]}"` on an empty array waits for every background job, including the samplers that run until the end, and hangs. Samplers stopped with SIGTERM return 143, which once became the exit status of an otherwise successful run.
- **Compute before you run.** In chapter 4, a static memory split that was certain to overflow the card could have been predicted from runs we already had, because the stages hold 6–7 GB more while serving than right after startup. We ran it three times before noticing.

## From a number to its evidence

Every number in the report names the runs it rests on, by run ID, which is the date and time the run started (`20261105-133032`), or by a range of IDs (`20261105-133032` … `20261105-161300`) when the number comes from a whole matrix. Each run has a directory in [`runs/`](../runs/), and [`runs/INDEX.md`](../runs/INDEX.md) lists every run with its script, its label and the chapters that cite it. A run's directory holds its command and environment, the notes written right after it, and its small result files. The raw output (console logs, GPU samples, nsys timelines, about 1.5 GB in all) was not published, so some analyses, those that read raw GPU samples, cannot be repeated from the repository alone; the notes record what they showed.

To run an experiment yourself, use `tools/record bench/scripts/<NN>-<name>.sh`. It writes the run's record to `runs/<run ID>/` and keeps the raw output in `local/runs/<run ID>/`. All experiments are listed in [`bench/README.md`](../bench/README.md).

# gpu-sharing: several LLM inference engines on one GPU

A measurement study of what it costs to put several inference engines on one GPU, where the cost comes from, and what helps. Measured on RTX PRO 6000 Blackwell (SM120) and DGX Spark (GB10, SM121), with vLLM 0.33 and vLLM-Omni, in November 2026.

## Why this exists

Putting several models on one GPU is common: a chat model, an embedding model and a document parser often share a card, because a card per model is expensive and most models are idle most of the time. vLLM supports this only loosely. Each `vllm serve` process takes a fraction of the card with `--gpu-memory-utilization`, and everything else, from how the processes share compute to what happens when one of them needs more memory, is left to the GPU driver and to whoever deploys the system. Upstream has no guidance on how to do it well ([vllm#60599](https://github.com/vllm-project/vllm/issues/60599) asks exactly that).

This report answers the question with measurements. A card can be shared in three fundamentally different ways, and the report takes each in turn: **taking turns**, where only one engine is awake at a time; **running at the same time**, where two engines are both busy on one card; and **lending memory at run time**, where the stages of one pipeline borrow memory from each other as their demand changes.

## What we found

### Taking turns ([chapter 1](report/1-taking-turns.md))

If only one engine serves at a time, the question is where to park the others and how fast they come back. vLLM's sleep mode brings an idle 0.6B–4B model back in 0.06–0.26 s, two orders of magnitude faster than restarting it (22–28 s), but a sleeping engine still holds 1.2–2.0 GB of GPU memory: its CUDA context and memory that sleep mode does not manage. CUDA checkpoint removes even that, taking an engine to zero GPU memory and back in 0.4–1.2 s. Parked with sleep level 2 plus checkpoint, an engine holds no GPU memory and little host memory, so the number of models one card can host is set by host memory and the page cache rather than by GPU memory. Transparent swapping with Nixie works for vLLM after four fixes to Nixie, but never switches faster than 0.26 s, so the engines' own sleep and wake should be the main path. Along the way we found that waking from sleep level 2 in one call serves garbage to queued requests with HTTP 200, which we reported upstream.

### Two engines busy on one card ([chapter 2](report/2-sharing-the-card.md))

When both engines serve at once, each keeps only 46–48% of its throughput, under every load we tried, and its time per token doubles. The reason is that the GPU runs one process at a time: it gives each process the whole card in turns of about 2 ms, a value libcuda requests for itself (2048 µs) and that `nvidia-smi` cannot change, plus about 0.1 ms of idle card at each switch. Each engine uses only a few SMs during its turn, and the other may not use the rest. MPS lets both engines run at once, but wins back only 5–17% more, because the 300 W card lowers its clock as soon as more SMs are busy; without a limit, MPS also lets a prefill-heavy engine starve a decode-heavy one (TPOT 4.08 → 18.6 ms), which a 50% thread limit fixes. Under co-location, CUDA graphs and torch.compile barely matter, because the neighbor fills the gaps that eager mode leaves.

### Controlling the share ([chapter 3](report/3-controlling-the-share.md))

The same mechanism can be used on purpose. A process can set its own time slice without privileges: giving one vLLM engine 8 ms and the other 2 ms splits their throughput about 0.78 : 0.20, enough to protect an interactive engine next to a batch engine, and a slice of 0 pauses a process. A one-warp sentinel inside a process measures how much of the card time-slicing takes from it, accurate to 0.1 percentage points. On a shared card, new work also waits for its process's next turn before starting, 3.2 ms at the median with one neighbor.

### Lending memory between stages ([chapter 4](report/4-elastic-memory.md))

Qwen3-Omni runs as three stages, and on one card they run short of memory at different times: under long spoken answers the Talker's KV cache is 93% full while the Thinker's is empty. Lending memory between them through CUDA virtual memory costs about 2 ms per GiB on SM120 and works inside vLLM without changing its source. But the static splits we wanted to beat turned out to fail for two other reasons, each with a simple fix that needs no lending: a Talker that cannot recover from preemption loses requests, which admission control prevents (contributed upstream), and about 3 GiB of cache left behind by CUDA-graph warm-up crashes the service, which one recapture after startup removes. With both fixes, lending at run time still beats the best static split for each phase on bursts of text answers (17–21% faster) and on the largest spoken burst (7%), and ties elsewhere. A quantized KV cache may remove the shortage altogether; that experiment was not run, and the paper draft on this part is paused.

## Read the report

| | |
|---|---|
| [0. Method](report/0-method.md) | machines, software, the references every result is compared with, loads, sampling, repeats, and the measurement mistakes we made and corrected |
| [1. Taking turns](report/1-taking-turns.md) | sleep mode, CUDA checkpoint and transparent swapping: what a switch costs and where to park an idle engine |
| [2. Two engines busy on one card](report/2-sharing-the-card.md) | the loss, the time slices behind it, MPS, CUDA graphs and power |
| [3. Controlling the share](report/3-controlling-the-share.md) | user-space time slices, the steal-time sentinel, pickup latency |
| [4. Lending memory between stages](report/4-elastic-memory.md) | elastic memory for Qwen3-Omni on one card, and how review changed the conclusion |
| [5. What went upstream](report/5-upstream.md) | the bugs and fixes sent to vLLM and vLLM-Omni, with their evidence |
| [Related work](report/related/) | a survey of how memory and compute are shared, a prior-art search, and a survey for chapter 4 |

Every number in the report names the runs it rests on, by run ID; [`runs/INDEX.md`](runs/INDEX.md) lists every run and the chapters that cite it.

## Upstream

| | |
|---|---|
| [vllm#65325](https://github.com/vllm-project/vllm/issues/65325), [vllm#65326](https://github.com/vllm-project/vllm/pull/65326) | waking from sleep level 2 serves garbage to queued requests |
| [vllm-omni#10507](https://github.com/vllm-project/vllm-omni/issues/10507), [vllm-omni#10508](https://github.com/vllm-project/vllm-omni/pull/10508) | admission control for stages that cannot replay a preemption |
| [vllm-omni#10593](https://github.com/vllm-project/vllm-omni/pull/10593) | Code2Wav's CUDA graphs captured after loading |
| [vllm-omni#10589](https://github.com/vllm-project/vllm-omni/issues/10589), [vllm-omni#10594](https://github.com/vllm-project/vllm-omni/pull/10594) | `--parallel-stage-init` usable on one card |

## Repository

| | |
|---|---|
| [`report/`](report/) | the report, chapters 0–5, and related work |
| [`bench/`](bench/) | the experiments, listed by chapter in [`bench/README.md`](bench/README.md); their analysis scripts; the GPU probes and `LD_PRELOAD` shims; the elastic-memory controller; the vLLM-Omni container and deploy configurations |
| [`runs/`](runs/) | one record per run: command, environment, notes and small result files ([index](runs/INDEX.md), [format](runs/README.md)) |
| [`paper/`](paper/) | the paused paper draft for chapter 4, with the data behind its figures |
| [`third_party/nixie/`](third_party/nixie/) | our fork of Nixie, used in chapter 1 |
| [`examples/`](examples/) | a minimal program that shows two processes taking turns on one GPU |
| [`tools/`](tools/) | `record`, which runs an experiment and writes its record, and `runs-index.py`, which rebuilds the run index |

## Running an experiment

You need Linux with an NVIDIA GPU and vLLM for chapters 1–3, Docker and a vLLM-Omni checkout (passed as `SRC=`) for chapter 4, and Rust to build Nixie for chapter 1.

```bash
tools/record bench/scripts/24-steal.sh            # writes runs/<run ID>/, and the raw output to local/runs/<run ID>/
python3 bench/analysis/steal-24.py <run ID>       # analyze the run
python3 tools/runs-index.py                       # rebuild runs/INDEX.md
```

Each script's header lists the environment variables it takes. Models are read from `cache/hf`, which is not part of the repository. The raw output of our own runs is not published, so analyses that read raw GPU samples can only be repeated on new runs.

## License

Apache 2.0 ([`LICENSE`](LICENSE)). The Nixie fork keeps its upstream Apache 2.0 license.

# Experiments

This folder holds every experiment behind the report, the scripts that analyze their results, and the small programs and shims they depend on. It is organized as follows:

| | |
|---|---|
| `scripts/` | the experiments, one script each, numbered roughly in the order they were run |
| `scripts/lib/` | what the experiments share: engine start and stop helpers, samplers, the filler client, GPU probes, `LD_PRELOAD` shims, the memory sampler and the elastic-memory controller injected into vLLM-Omni, and the analysis scripts for the vLLM-Omni runs |
| `analysis/` | analysis scripts for the experiments of chapters 2 and 3 |
| `matrix-20` | the driver that runs the co-location matrix of chapter 2, one cell at a time |
| `omni/` | the container image for vLLM-Omni (`Dockerfile`) and its deploy configurations (`deploy/`) |

## How to run an experiment

Every experiment is run through `tools/record`, which gives the run an ID, writes the run's record to `runs/<run ID>/` (the command, the environment, the notes and the small result files listed in `runs/KEEP`), and keeps the raw output in `local/runs/<run ID>/`:

```bash
LABEL=light-shared tools/record bench/scripts/20-colocation.sh   # LABEL names a matrix cell
python3 bench/analysis/steal-24.py <run ID>                      # analysis scripts take a run ID or a path
```

Each script's header lists the environment variables it reads, with their defaults. Scripts 00–28 run vLLM, or bare CUDA programs, directly on the host. The vLLM-Omni scripts run the server in a container built from [`omni/Dockerfile`](omni/Dockerfile) and need `SRC=` pointing at a vLLM-Omni checkout, which is mounted read-only. Models are read from `cache/hf` at the root of the repository.

Most analysis scripts read the raw output in `local/runs/`, such as the GPU samples in `gpu.csv`, which was not published for our own runs. They therefore work on runs you record yourself; for our runs, their results are in each run's notes and in the report. A few, such as `analysis/modes-20.py`, read only the small result files and also work on the published records.

## Chapter 1: taking turns

These experiments ask how fast a parked engine comes back, what it leaves behind, and whether transparent swapping with Nixie works for vLLM. Scripts 01, 02, 03, 06 and 17 use the Nixie fork in `third_party/nixie/`, which must be built first.

| Script | What it measures |
|---|---|
| `00-baseline.sh` | plain vLLM with no Nixie, the control for the rest of this chapter |
| `01-under-nixie.sh` | the same server started under `nixie run`, with nothing to swap |
| `02-two-engines-swap.sh` | two engines that together exceed Nixie's memory limit, with requests alternating between them |
| `03-daemon-lifecycle.sh` | the Nixie daemon's lifecycle: stale sockets, a second start, cleanup after SIGTERM, whether signals reach the application |
| `04-switch-latency.sh` | how long an idle model takes to serve again: restart, sleep level 1, sleep level 2 |
| `05-two-engines-plain.sh` | the control for 02: the same two engines and request order, without Nixie |
| `06-two-engines-pool.sh` | two engines that together exceed the fork's global memory pool (`--pool`) |
| `07-sleep-swap.sh` | several engines, one awake at a time, with requests rotating between models |
| `08-sleep-inflight.sh` | putting an engine to sleep with a request in flight, in each `/sleep` mode (abort, wait, keep) |
| `09-sleep-residual.sh` | what a sleeping engine still holds, broken down by kind |
| `10-cuda-checkpoint.sh` | checkpointing an engine's GPU process from outside, to reach zero GPU memory |
| `11-cold-park.sh` | requests rotating across engines parked in the cold tier |
| `12-concurrent-start.sh` | several engines starting at once, against one after another |
| `13-checkpoint-robust.sh` | repeated checkpoints, and requests that arrive while an engine is parked |
| `14-l2-queued.sh` | requests queued during a level 2 sleep, woken in one call or in steps |
| `15-colocated-contention.sh` | one resident engine's latency while the other is under load |
| `16-pooling-sleep.sh` | sleep and checkpoint for an embedding model, and whether its vectors survive |
| `17-concurrent-swap.sh` | correctness with concurrent requests while Nixie swaps engines |
| `18-page-cache.sh` | restoring from the cold tier after the model files have left the page cache |
| `19-parallel-restore.sh` | restoring two engines at once against one after another |

## Chapters 2 and 3: two engines busy on one card

These experiments measure what two co-located engines lose, where the loss comes from, and what a process can do about it. The co-location matrix (`20-colocation.sh`, driven by `matrix-20`) covers every placement in chapter 2: split, time-sliced, MPS, MPS with limits, a static SM partition, unequal time slices, the three execution modes and power caps. The other scripts measure the GPU scheduler directly, without vLLM.

| Script | What it measures | Analysis |
|---|---|---|
| `20-colocation.sh` | one cell of the matrix: two engines under one load and one placement | `analysis/summarize-20.py` (repeats aggregated by load, placement and engine), `analysis/modes-20.py` (execution modes compared), `analysis/analyze-20.py` (clocks, power and throttling per window), `analysis/nsys-20.py` (kernel timelines) |
| `21-calibrate.sh` | GPM's bandwidth reading against a copy that saturates memory bandwidth | |
| `22-timeslice.sh` | how processes take turns on the GPU, without vLLM (`lib/spin.cu`, `lib/rmtrace.c`) | `analysis/timeslice-22.py` |
| `23-pause.sh` | pausing, resuming, preempting and changing the time slice from user space (`lib/rmctl.c`, `lib/pausecheck.cu`) | `analysis/pause-23.py` |
| `24-steal.sh` | the steal-time sentinel against ground truth, and pickup latency (`lib/sentinel.cu`, `lib/pickup.cu`) | `analysis/steal-24.py` |
| `colocate-start.sh` | several vLLM instances starting on one card on a schedule, to see whether one counts its neighbor's memory as its own | `lib/colocate_start_summary.py` |

## Chapter 4: lending memory between stages

These experiments first measure the mechanisms (virtual-memory operations, graph memory, resizing a KV cache), then put Qwen3-Omni's three stages on one card and compare static splits with the elastic controller. The admission-control experiments are the evidence for vllm-omni#10508.

| Script | What it measures | Analysis |
|---|---|---|
| `25-vmm.sh` | the cost of CUDA virtual-memory operations (`lib/vmmbench.cu`) | |
| `26-graphremap.sh` | returning a CUDA graph's memory and taking it back at the same address (`lib/graphremap.cu`, `lib/graphremap_torch.py`) | |
| `27-coserve-memtrace.sh` | an LLM and an image model on one card, with each process's memory over time | `lib/memtrace_summary.py` |
| `28-elastic-kv.sh` | shrinking and growing a vLLM KV cache while it serves (`lib/elastic_kv.py`) | |
| `omni-colocate.sh` | Qwen3-Omni's three stages on one card under a given split, optionally with the memory sampler (`MEMTRACE=1`) and the elastic controller (`ELASTIC=1`); the load is given as bursts or as a streaming specification (`lib/omni_load.py`) | `lib/e5_summary.py`, `lib/e6_*.py`, `lib/e7_*.py` |
| `review-queue.sh` | the queue of runs added during review (the `r15` and `r16` runs) | |
| `pr-reserve-repro.sh` | the reproduction from vllm-omni#10508's description, run as posted (`lib/pr_reserve_client.py`) | |
| `pr-reserve-perf.sh` | vllm-omni#10508 under normal load, before and after the change (`lib/pr_reserve_perf.py`) | `lib/pr_reserve_perf_agg.py` |
| `reserve-sched-bench.sh` | the scheduler's cost with and without the reserve, on the CPU (`lib/reserve_sched_bench.py`) | |

`lib/c2w_pool_probe.py` builds Code2Wav on its own to study how its graph pool grows.

## Shared pieces in `scripts/lib/`

| | |
|---|---|
| `common.sh`, `coloc.sh` | starting and stopping engines, the samplers, and the check that the machine is clean before each cell |
| `filler.py` | the filler client that keeps both engines loaded during a symmetric measurement |
| `gpm.py`, `summary.py`, `residual.py`, `cudackpt.py` | GPM sampling, result summaries, the breakdown of a sleeping engine's memory, and CUDA checkpoint through ctypes |
| `rmtrace.c`, `rmctl.c` | `LD_PRELOAD` shims for the time slice: record and rewrite it; pause, preempt or change it on command |
| `spin.cu`, `sentinel.cu`, `pickup.cu`, `pausecheck.cu` | GPU probes |
| `sentinel-py/` | starts the sentinel inside a vLLM process |
| `memtrace/` | the per-process memory sampler injected into vLLM-Omni stages |
| `elastic_omni/` | the elastic-memory controller, injected into each vLLM-Omni stage |

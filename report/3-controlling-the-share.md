# 3. Controlling and measuring the share from inside a process

## The question

Chapter 2 found that two engines on one card take turns, in time slices that libcuda requests for itself, and that the administrator's tool for changing them, `nvidia-smi compute-policy`, has no effect. It also found that the driver accepts a different time slice when a process requests one. That opens two questions that matter for anyone who has to share a card between engines of different importance:

1. **Can a process control its own share of the card?** If an interactive engine and a batch engine share a card, the interactive one should get more of it, or the batch one should be able to step aside when the interactive one has work. Can a process do this for itself, with no special privileges and no change to the driver?
2. **Can a process measure what sharing costs it?** An engine that knows how much of the card it is losing could report it, or adapt to it. Can it find out from inside, without root and without a profiler?

Answering these led to a third finding, about how quickly a shared process can start new work at all.

## Setup

Machine 2, with driver 610.43.02 and the GSP firmware doing the scheduling ([method](0-method.md#machines)). Everything here runs in user space with no extra privileges, through two small `LD_PRELOAD` shims that intercept no CUDA calls:

- [`rmtrace.c`](../bench/scripts/lib/rmtrace.c) rewrites the time slice libcuda requests when it creates its context.
- [`rmctl.c`](../bench/scripts/lib/rmctl.c) records the handle of the process's own channel group (the TSG, class 0xa06c) when it is created, and takes commands (pause, preempt, change the slice) from a named pipe.

The microbenchmarks use [`spin.cu`](../bench/scripts/lib/spin.cu), a kernel that records on the GPU's global timer every gap in which it was switched out, which gives the ground truth for how the card's time was shared. The vLLM experiments use the Qwen3-4B and Qwen3-1.7B pair of chapter 2.

## Results

### A process can set its own share of the card

The GPU's resource manager exposes a few controls on a channel group to the process that owns it. We tried each one:

| Operation | Result |
|---|---|
| Set the time slice to 0 or 1 (`SET_TIMESLICE`, 0xa06c0103) | a pause: the process stops for 997.7 ms in a 1 s pause and for 20 004 ms in a 20 s pause. Meanwhile its neighbor is on the GPU 91.5–91.6% of the time, and the neighbor's longest gap is 193–194 µs |
| How quickly it takes effect | at the paused process's next turn, about 2.6 ms later; the ioctl itself takes 0.3–0.4 ms |
| Resume (set the slice back to 2048) | 0.4–2.6 ms, depending on whose turn it is when the command arrives |
| Time slice 0 with no neighbor | no pause: the scheduler is work-conserving and keeps running a process that has nobody to yield to |
| Neighbor occupying all 188 × 1024 threads | the paused process still gets about 11 µs per round at the median |
| Correctness, pausing during a long kernel and during a ~20 µs kernel | 0 errors in 192 512 checked results |
| `kill -9` while paused | the process exits at once, its memory is reclaimed, and the neighbor is unaffected |
| `PREEMPT` (0xa06c0105) | switched out within 180–210 µs if it is on the GPU; nothing happens if it is not |
| Change the slice while running | takes effect at the next round: a 2091 µs turn becomes 8382 µs |
| `GPFIFO_SCHEDULE` with bEnable=0 | returns success and does nothing |
| `SET_INTERLEAVE_LEVEL`, `MAKE_REALTIME` | refused with status 27; they need CAP_SYS_NICE |

So a process can pause itself, preempt itself, and give itself a longer or shorter turn, all from user space. Two things limit how sharp these controls are. A change only takes effect at the process's next turn, so it lands a few milliseconds after it is requested. And a paused process is still scheduled briefly in every round, so its neighbor gets about 92% of the card rather than all of it.

The same mechanism appears in recent research. XSched (OSDI '25) also pauses processes by changing their time slice, but through its closed-source cuXtra library and with interception of the CUDA API. Valve (arXiv 2604.07874) changes one line of the driver and pauses in under 1 ms by disabling channels; GPreempt (ATC '25) also modifies the driver. What we add is the measurement that, on Blackwell with driver 610 and GSP scheduling, an unprivileged process can do this with a shim of a few dozen lines that only records a handle.

### Dividing the card between two vLLM engines

The practical use is to give two engines unequal shares. We ran the two vLLM engines with different time slices and measured what each kept:

| Load | Slices, 4B : 1.7B | 4B retained (TPOT ms) | 1.7B retained (TPOT ms) | Sum | 1.7B ITL p99 (ms) |
|---|---|---|---|---|---|
| light | 2 : 2 (about the default) | 0.47 (15.2) | 0.46 (8.1) | 0.93 | 9.5 |
| light | 8 : 8 | 0.49 (14.5) | 0.49 (7.7) | **0.98** | 13.0 |
| light | 2 : 8 | 0.20 (36.3) | **0.78 (4.8)** | 0.97 | 6.5 |
| light | 8 : 2 | **0.78 (9.1)** | 0.19 (19.8) | 0.97 | 22.6 |
| mixed | 2 : 2 | 0.47 (42.1) | 0.49 (9.1) | 0.96 | 11.9 |
| mixed | 8 : 8 | 0.49 (41.7) | 0.52 (8.5) | **1.01** | 14.6 |
| mixed | 2 : 8 | 0.19 (102.2) | **0.79 (5.3)** | 0.99 | 7.2 |
| mixed | 8 : 2 | **0.78 (26.9)** | 0.21 (22.0) | 0.99 | 31.7 |

Retained throughput is relative to graph-mode split; each cell ran twice, and the two runs agree within 1%.

**The shares follow the slices almost exactly.** With 2 ms against 8 ms, and about 0.1 ms of switching added to each turn, the expected shares are 2.1 / 10.2 = 0.21 and 8.1 / 10.2 = 0.79. The engines kept 0.19–0.21 and 0.78–0.79, matching the microbenchmark's 19.6% and 78.6%.

**Longer slices waste less.** Both engines at 8 ms beat both at 2 ms by 4–5 points (0.93 to 0.98 under light load, 0.96 to 1.01 under mixed), because there are three-quarters fewer switches per second and therefore less time with the card idle. The cost is tail latency: the 1.7B's inter-token p99 rises from 9.5 to 13.0 ms, because it now waits up to 8 ms for the other engine's turn to end.

**An online engine can be protected at the expense of an offline one.** With the online engine at 8 ms and the offline engine at 2 ms, the online engine's TPOT is 4.8–5.3 ms. For comparison, it is 3.7–4.1 ms on a card of its own, 8.1–9.1 ms under default time-slicing, and 6.5–7.5 ms under MPS with each limited to 50%. The price is the offline engine, which keeps only 0.19–0.20 of its throughput (it keeps 0.53 under the MPS limit). Unequal time slices therefore trade offline throughput for online latency, while MPS limits trade the other way; which is right depends on how much the offline work matters.

One cell is unexplained: the mixed load at 8 : 8 sums to slightly more than 1.0. A likely cause is power. In split, the 4B's prefill alone holds its card at the power cap, at 1694 MHz, while alternating with the 1.7B's decode lets it run at 1923 MHz during its turns. This is a single run, so we offer it as a guess.

### A process can measure what it loses

To measure from inside a process how much of the card time-slicing takes from it, we wrote a sentinel that runs in the process's own CUDA context. Each sentinel kernel is a single warp in which only thread 0 does any work; it spins until it has been on the GPU for 5 ms, not counting time switched out, and two such kernels are always queued on the highest-priority stream so that one takes over as soon as the other ends. The kernel reads the global timer in a loop, and any jump of more than 3 µs between two reads means the process was switched out for that long. The stolen fraction is the total switched-out time divided by the kernel's span. The same loop also gives the SM clock, as the `clock64` delta over the global-timer delta (`clock64` keeps counting while the process is switched out, so the span is the right denominator).

We validated it against the ground truth from `spin.cu`, 6 s per cell:

| Cell | Sentinel: stolen | True time off the GPU | Coverage gap |
|---|---|---|---|
| alone | 0.0% | 0.0% | 0.03% |
| alone, all SMs filled | 0.0% | 0.0% | 0.03% |
| 2 processes | 52.3% | 52.3% | 0.02% |
| 2 processes, both filling all SMs | 53.0% | 53.0% | 0.02% |
| 3 processes | 68.2% | 68.2% | 0.01% |
| this process 2 ms, neighbor 8 ms | 80.4% | 80.4% | 0.01% |
| **this process 8 ms, neighbor 2 ms** | **13.2%** | **21.4%** | **19%** |
| sampling, one 200 µs kernel every 20 ms | 0.0% | 52.2% | 99% |

The sentinel is exact, within 0.1 percentage points, whenever its 5 ms window is longer than the process's own time slice. When the process's slice is longer (8 ms), it reads low: the next sentinel kernel, launched in the middle of the process's turn, does not start until the following turn (see pickup latency below), so for the rest of that turn nothing measures, and time stolen then goes unrecorded. Its own coverage-gap column reveals this (19%), so the sentinel can tell when its reading is unreliable. The rule that follows is simple: the window must be longer than the slice.

The table also shows why the obvious cheaper design fails. Sampling with a short kernel every 20 ms reads 0%, because each small kernel only starts when its process is next on the GPU, so it only ever samples moments when the process is running.

In vLLM the sentinel reads what nsys shows. Under time-slicing both engines read about 53% stolen; it is 53% rather than 50% because of the switching gaps. In split they read 0%.

**It cannot see MPS.** Under MPS the sentinel reads 0% stolen, although the engines' throughput is 17–76% lower. All it notices is the lower clock: the 1.7B's clock falls from 2227 to 1618 MHz. Scaled by the clock, one spinning warp slows by only 2–3%, because a single warp barely feels other processes taking SMs and memory bandwidth inside its own turn. Measuring interference under MPS would need a probe that is memory-bound or spread over many SMs.

**It has an observer effect.** A sentinel that is always runnable keeps its process asking for turns. In a microbenchmark, an otherwise idle process running it took its neighbor from 100% of the GPU down to 47.8%. In vLLM it changed nothing measurable except in one cell, mixed load under time-slicing, where the 1.7B lost 7% (one run): its decode would normally yield the card between the 4B's long prefills, and with the sentinel running it could not.

### Pickup latency: new work waits for the next turn

The sentinel's behavior pointed to a more general effect, which we measured directly. On a shared card, new work submitted by a process does not start until the process's next turn, even if the process is on the GPU at the moment the work is submitted. In the probe, a long kernel on stream A continuously writes the global timer into host-mapped memory, the host launches a small kernel on stream B every 3–7 ms, and only launches made while the process was on the GPU are counted:

| Cell | p10 | p50 | p90 | max |
|---|---|---|---|---|
| alone, high priority | 23 µs | 49 µs | 50 µs | 120 µs |
| alone, normal priority | 21 | 49 | 50 | 103 |
| 2 processes, high priority | 2486 | 3245 | 4170 | 6666 |
| 2 processes, normal priority | 2490 | 3249 | 4164 | 4376 |
| 3 processes, high priority | 6128 | 6360 | 6520 | 11 041 |
| 2 processes, both slices 1024 µs | 1314 | 1799 | 2221 | 3520 |

Alone, new work starts within about 50 µs. With one neighbor it waits 3.2 ms at the median, which is roughly the rest of the current turn plus the neighbor's whole slice; with two neighbors, 6.4 ms. Stream priority makes no difference, because it decides which work runs first on the SMs, not when the process's channel group is scheduled. Shorter slices shorten the wait (1.8 ms at 1024 µs).

For an inference engine, this matters whenever it uses more than one CUDA stream, for asynchronous copies for example: on a time-sliced card, work that arrives on another stream may wait an extra turn before it starts. It is also the reason the sentinel's window has to be longer than the time slice.

## Why

The GPU schedules channel groups, not the intentions of the processes that own them. A process's channel group gets a turn whenever it has work, for as long as its time slice; libcuda asks for 2048 µs, and the resource manager lets the owning process change that value, including to zero. Work submitted in the middle of a turn waits for the next one. A probe inside the context sees exactly when its own channel group is switched out, which is everything time-slicing takes; MPS takes SMs and bandwidth within a turn instead, and a single warp barely notices that.

## What it means

- **An inference server can favor an interactive engine over a batch engine on a shared card today, from user space, on this driver**, either by giving the two unequal time slices or by pausing the batch engine while the interactive one has work.
- **A server can monitor how much of the card time-slicing takes from it**, without privileges, as long as the sentinel's window is longer than the server's time slice and a small observer effect is acceptable.
- **Engines that use several streams pay pickup latency on a time-sliced card**, and it is worth measuring before relying on asynchronous copies there.

## Limits and open questions

- One driver version (610.43.02) on one GSP-scheduled card; other drivers, and cards scheduled without GSP, may behave differently.
- Not measured: time slices of 16 or 32 ms; three or more engines; a controller that changes slices with the load (for example 8 ms while the online engine has requests and 1 ms while it is idle); pausing from inside vLLM rather than in a microbenchmark; a sentinel that runs only while its engine has work, which would remove the observer effect; a probe that can see MPS interference; and how much pickup latency actually costs vLLM.

## Evidence

| Claim | Runs |
|---|---|
| Pause, resume, preempt, correctness | `20261106-024240` (the shim's first two versions, `20261106-020352` and `20261106-023139`, deadlocked on exit because their control thread held the stdio lock inside `fgets`) |
| Dividing the card between vLLM engines | `20261106-025150` … `20261106-042204`; split reference `20261105-133032` … `20261105-161300` |
| Slices in the microbenchmark | `20261106-024756` |
| Sentinel validation and pickup latency | `20261106-024756` |
| Sentinel in vLLM | `20261106-042607` … `20261106-045624`; clocks under time-slicing `20261106-042944` |

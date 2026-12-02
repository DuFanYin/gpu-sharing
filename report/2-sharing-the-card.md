# 2. Two engines busy on one card

## The question

Chapter 1 kept only one engine awake at a time. That avoids contention, but it means every request for a parked model pays a switch, which is too slow for two models that are both in active use. The alternative is to keep both engines resident and serving at the same time. This chapter asks what that costs: how much throughput and latency each engine loses when it shares a card with another busy engine, where exactly the loss comes from, and whether the tools that are usually suggested for this, MPS, CUDA graphs and power limits, change the picture.

The answer turns out to depend on a detail of the GPU's scheduler that is not documented anywhere, so a large part of the chapter is about finding that detail and checking it.

## Setup

Machine 2 ([method](0-method.md#machines)), on GPU 0, with GPU 1 used for the split reference. vLLM 0.33.0 runs in its default execution mode, torch.compile with CUDA graphs, except where execution modes are compared. The engines are Qwen3-4B and Qwen3-1.7B, under the light, saturated and mixed loads, measured symmetrically against split on the same day, with three runs per cell ([method](0-method.md#comparing-co-location-against-a-reference)).

## Results

### How much each engine loses

The first result is the loss itself, under the GPU's default behavior with no special configuration:

| Load | Engine | Split: throughput · TPOT p50 | Co-located: throughput · TPOT p50 | Throughput | TPOT |
|---|---|---|---|---|---|
| light | 4B | 547 tok/s · 7.07 ms | 255 · 15.24 | −53% | ×2.16 |
| light | 1.7B | 1040 · 3.73 | 477 · 8.14 | −54% | ×2.18 |
| saturated | 4B | 2752 · 10.34 | 1275 · 21.91 | −54% | ×2.12 |
| saturated | 1.7B | 5264 · 5.53 | 2400 · 12.29 | −54% | ×2.22 |
| mixed | 4B (prefill-heavy) | 561 · 22.06 | 265 · 41.32 | −53% | ×1.87 |
| mixed | 1.7B (decode-heavy) | 3871 · 4.08 | 1870 · 9.13 | −52% | ×2.24 |

The pattern is strikingly uniform. Under every load, each engine keeps 46–48% of the throughput it had with a card of its own, and its time per output token roughly doubles; time to first token roughly doubles as well. The loss is symmetric: the small model loses as much as the large one, and the decode-heavy engine as much as the prefill-heavy one. Added together, the two engines keep 0.92–0.95 of a card, which is 5–8% less than two engines taking perfectly clean turns would keep.

A loss this regular points at a mechanism rather than at contention for some resource, so before looking for the mechanism we ruled out the usual suspects:

- **The host is not the cause.** Two engines on two separate cards (split) run within 1% of one engine alone on the machine (solo). Whatever is lost, it is lost on the GPU.
- **The clock is not the cause.** Co-located, the SM clock is the same as in split: about 2200 MHz under light load and 1915–1950 MHz under saturated and mixed load. A Max-Q card running a single engine already spends 80–97% of its time at its software power cap, and co-location does not push it further.
- **The card is far from fully used.** GPM shows that, co-located, the card's SM occupancy is 7–10% and its memory bandwidth 42–55%, the same as with one engine alone. Two engines together do not use more of the card than one does.

The last point is the important one. Two engines that each leave most of the card idle should, in principle, fit side by side. Instead, the two of them together use exactly as much of the card as one of them alone, and each runs at half speed. That is what you would see if the GPU ran only one of them at any moment.

### Where the loss goes: the GPU takes turns

That is indeed what happens. An nsys timeline of both engines shows that their kernels never run at the same time. They start in strict alternation, in stretches with a median length of 2.20 ms (2.13–2.29 ms from the 10th to the 90th percentile), 683 stretches per engine in 3 s. Each engine is executing only about 44% of the time, against 98% for an engine on a card of its own.

The GPU is time-slicing between the two processes: each process's channel group (TSG, the unit the GPU schedules) owns the whole card for a turn, then the other one does. Within its turn a process can use all of the SMs, but an inference engine with a small batch uses only a few of them, and the rest sit idle because the other process is not allowed on the card until its own turn comes. The two engines therefore use the card one at a time, and each gets about half of the time. This explains the uniform loss of about half, and why the card's utilization looks like one engine's.

The 2.20 ms turn length needed explaining as well, because NVIDIA does not document it and `nvidia-smi` offers a setting that is supposed to change it. We traced it with two probes that run without vLLM: an `LD_PRELOAD` shim, [`rmtrace.c`](../bench/scripts/lib/rmtrace.c), that records the time-slice requests libcuda makes to the driver, and [`spin.cu`](../bench/scripts/lib/spin.cu), a kernel that records on the GPU's global timer every gap in which it is not running.

- **libcuda sets the time slice itself.** Right after it creates a context, libcuda sends `NVA06C_CTRL_CMD_SET_TIMESLICE` with 2048 µs for its own compute channel group, and reading the value back returns 2048. The open-source kernel module has a default of 1024 µs (`kfifoChannelGroupGetDefaultTimeslice_GV100`), but that is only the value a channel group starts with, and libcuda overwrites it at once. On this card the GSP firmware does the scheduling; the kernel module only forwards the value to it.
- **A turn is 2091 µs on the GPU, followed by 98–135 µs in which the whole card is idle.** With two processes each running one block, a full cycle is 2189 µs, which is exactly the 2.20 ms stretch nsys shows for vLLM. The idle gap at each switch grows with the amount of SM state in use: 115 µs with 188 blocks of 256 threads issuing 20 µs kernels, 135 µs with 188 blocks of 1024 threads. With two processes these gaps take 4.5–6.1% of the time, which is exactly the 5–8% that the sum of retained ratios falls short of 1.0. The waste is the switching itself.
- **Three processes take turns in order**, each getting 2091 µs and 31.9% of the time, with the gaps taking 4.46%.
- **`nvidia-smi compute-policy --set-timeslice` has no effect, because libcuda never reads it.** Under each of its settings, Default, Short, Medium and Long, libcuda still requests 2048 µs, and it never makes the call that would read the compute policy (`GET_COMPUTE_POLICY_CONFIG`). On vLLM all four settings gave 2.20 ms stretches, and throughput and TPOT within 1% of each other.
- **A process can change its own time slice, without privileges.** When the shim rewrites the requested value to 1024, 4096 or 8192 µs, the driver accepts it, and a turn then lasts 1042, 4188 or 8382 µs, about 1.024 times the value. The idle gap stays at 98 µs, so its share of the time falls from 8.6% (1024 µs) to 4.5% (2048), 2.3% (4096) and 1.2% (8192). When two processes set different values, they share the card in proportion: 8192 µs against 2048 µs gives 78.6% and 19.7% of the time. Chapter 3 builds on this.

None of this is in NVIDIA's documentation. It agrees with published measurements of a fixed, non-configurable slice of about 2 ms on earlier cards (Gilman & Walls 2021 on an RTX 3090; Bakita & Anderson 2024 on a GTX 1060).

### Does MPS fix it?

The standard answer to processes taking turns is NVIDIA's Multi-Process Service (MPS), which merges several processes' work into one context so that their kernels can run on the card at the same time. If time-slicing is the cause, MPS should recover most of the loss. It recovers some:

| Load | Default time-slicing | MPS, no limit | MPS, 50% of threads each | MPS, static SM partition (96 / 92 SMs) |
|---|---|---|---|---|
| light | 0.93 | 1.14 | 1.17 | 1.17 |
| saturated | 0.92 | 1.05 | 1.08 | 1.09 |
| mixed | 0.95 | 1.07 | 1.10 | 1.10 |

The table shows the sum of retained ratios, three runs per cell. MPS lifts the sum above 1.0, which means the engines now genuinely use the card at the same time, and an nsys trace confirms it: under MPS the two engines' kernel starts interleave every 16 µs on average, and their shares of execution time add up to more than 100% (87% + 78%). But the gain over time-slicing is only 5–17%, far from the doubling one might expect from two engines that each used a small part of the card.

**The power cap is what stops it.** Under MPS the card spends 92–100% of its time at its software power cap (about 298 W), and its SM clock is 11–18% lower than under time-slicing: from 2225 to 1946–1986 MHz under light load, from 1935 to 1586–1675 MHz under saturated load, and from 1949 to 1597–1659 MHz under mixed load. Under time-slicing the card also sits at 300 W, but only one engine's SMs are busy at any moment, so each MHz costs less power and the clock stays high. Under MPS more SMs work at once, and the only way the firmware can stay within 300 W is to lower the clock, which cancels most of the extra work. Thermal throttling played no part: it was at 0% in every run, with peak temperatures of 86–89 °C.

**Memory bandwidth is not the limit.** Our literature review had suggested that MPS co-location is limited by memory bandwidth, so we checked. A copy kernel that saturates memory bandwidth reads about 82% on GPM (1466 GB/s, at 265 W and without throttling). Under MPS the readings are 64–67% under light load, 54–58% under saturated and 40–50% under mixed, about 80%, 68% and 55% of that ceiling. What drives the card to 300 W is compute: a bf16 GEMM pulls the SM clock down to 1403 MHz. On this card the limit is power, not bandwidth.

MPS also has a failure mode that time-slicing does not. **With no limit, a prefill-heavy engine starves a decode-heavy one.** Under mixed load, the 4B doing long prefills keeps 83% of its split throughput while the 1.7B doing decode keeps only 24%, and the 1.7B's TPOT p50 rises to 18.6 ms, against 4.08 ms on a card of its own and 9.13 ms under time-slicing. The trace shows why: the 1.7B has no kernel running 52% of the time, and 93% of that idle time falls exactly on 4B kernels longer than 100 µs, the prefill GEMMs. Those large kernels fill every SM, and the decode engine's small kernels cannot start until they finish.

**Limiting each process fixes the starvation**, at a price for prefill. With each engine limited to 50% of the threads, the 1.7B's TPOT p50 under mixed load drops to 7.5 ms, better even than time-slicing's 9.1 ms, and it is idle only 1.7% of the time. The 4B pays for this in time to first token, which becomes about 2.4 times its split value (against 2.66 times under time-slicing and 1.25 times under unlimited MPS); under saturated load its TTFT p50 is 819–854 ms, against 696 ms under time-slicing. A thread limit and a static SM partition give the same results, within 2% in every cell. On this card the static partition can only be 12 + 10 of its 22 SM chunks (96 and 92 of 188 SMs); an 11 + 11 split fails to create.

The light load gains the most from a limit: with 50% each, both engines' TPOT goes from about 2.2 times split to about 1.7 times.

### Do CUDA graphs and torch.compile matter here?

An engine running in eager mode leaves the GPU idle between kernels while the CPU launches the next one. Alone on a card that is pure loss, and it is why vLLM uses torch.compile and CUDA graphs by default. On a shared card, the neighbor might fill those gaps, so we compared the three execution modes under every placement:

| Load | Placement | graph | no graph | eager |
|---|---|---|---|---|
| light | split | 2.00 (3.73) | 1.92 (3.98) | 1.67 (5.22) |
| light | time-sliced | 0.93 (8.14) | 0.91 (8.21) | 0.89 (8.40) |
| light | MPS | 1.14 (7.66) | 1.16 (7.14) | 1.15 (7.10) |
| light | MPS 50% each | 1.17 (6.49) | — | 1.15 (6.60) |
| saturated | split | 2.00 (5.53) | 1.97 (5.60) | 1.82 (6.55) |
| saturated | time-sliced | 0.92 (12.23) | 0.90 (12.55) | 0.89 (12.70) |
| saturated | MPS | 1.05 (14.12) | 1.05 (13.66) | 1.03 (13.84) |
| saturated | MPS 50% each | 1.08 (10.69) | — | 1.06 (10.68) |
| mixed | split | 2.00 (4.08) | 1.93 (4.38) | 1.71 (5.53) |
| mixed | time-sliced | 0.95 (9.14) | 0.95 (9.16) | 0.91 (9.51) |
| mixed | MPS | 1.07 (18.61) | 1.08 (18.13) | 1.06 (18.20) |
| mixed | MPS 50% each | 1.10 (7.48) | — | 1.07 (7.89) |

The table gives the sum of both engines' throughput relative to graph-mode split (= 2.00), with the 1.7B's TPOT p50 in milliseconds in parentheses. "graph" is vLLM's default, torch.compile with full and piecewise CUDA graphs; "no graph" keeps torch.compile but disables graphs (`-cc.cudagraph_mode=NONE`); "eager" uses neither (`--enforce-eager`).

Alone on a card, the execution mode matters for the small model, and mostly because of torch.compile: in split, the 1.7B is 2–7% slower without graphs and 14–29% slower in eager mode, while the 4B is 0–2% and 2–5% slower. CUDA graphs on their own are worth only a few percent; most of the gain comes from torch.compile fusing small operations into fewer kernels.

Co-located, the difference almost disappears. Under time-slicing, the sums are 0.92–0.95 with graphs, 0.90–0.95 without, and 0.89–0.91 in eager mode: the 1.7B that lost 14–29% in eager mode alone loses only 2–6% when co-located. Under MPS the three modes differ by at most 0.03, and under light load the 1.7B is even slightly faster without graphs (retained 0.53 against 0.49, TPOT 7.1 against 7.7 ms). The reason is the one we expected: the idle gaps eager mode creates are filled by the neighbor, either because a process with no work gives up its time slice early or, under MPS, because the neighbor's kernels run in them.

Two further checks confirm that the execution mode does not change the mechanisms found above. The alternation is the same in eager mode, with stretches of 2.14 and 2.29 ms at the median. And the MPS starvation does not depend on it either: under mixed load and unlimited MPS the 1.7B keeps 0.24–0.25 in all three modes (TPOT 18.1–18.6 ms); in eager mode it has a kernel running only 40% of the time while the 4B runs 1401 kernels longer than 500 µs, and with 50% each it runs 95% of the time with a TPOT of 7.9 ms. The starvation comes from the size of the neighbor's prefill kernels, not from how the decode engine launches its own.

Finally, keeping graphs is cheap: they took 0.17 GiB of memory and about 1 s to capture, so turning them off to give the memory to the KV cache would not pay either.

### What power does

The MPS results showed that a single engine already drives this card to its power cap. That raises two questions: whether some pairings of engines fit the power budget better than others, and whether lowering the cap hurts co-location more than it hurts a split deployment. For these measurements we used all three pairings of prefill-heavy and decode-heavy engines:

| Load | Placement | Sum of retained ratios | Mean power | Per 300 W | Clock, 4B / 1.7B (MHz) |
|---|---|---|---|---|---|
| pp | split | 2.00 | 545 W (two cards) | 1.10 | 1473 / 1773 |
| pp | time-sliced | 0.91 | 289 | 0.95 | 1738 |
| pp | MPS | 1.03 | 284 | 1.09 | 1578 |
| pp | MPS 50% each | 1.00 | 288 | 1.04 | 1492 |
| mixed | split | 2.00 | 552 (two cards) | 1.09 | 1464 / 2126 |
| mixed | time-sliced | 0.95 | 294 | 0.97 | 1911 |
| mixed | MPS | 1.07 | 291 | 1.10 | 1614 |
| mixed | MPS 50% each | 1.10 | 291 | 1.13 | 1619 |
| dd | split | 2.00 | 555 (two cards) | 1.08 | 1830 / 2171 |
| dd | time-sliced | 0.92 | 291 | 0.95 | 2085 |
| dd | MPS | 1.09 | 289 | 1.14 | 1811 |
| dd | MPS 50% each | 1.13 | 289 | 1.18 | 1823 |

"Per 300 W" is the sum of retained ratios divided by the mean power, times 300: how many solo engines' worth of throughput one 300 W card delivers. The pp and dd rows are one run per cell.

**A single engine already reaches the power cap.** In split, a 4B doing prefill alone draws 267–276 W and runs at only 1464–1473 MHz, and every co-located placement averages 284–294 W. There is no headroom in which a second engine's power could fit, so the idea of pairing engines whose power peaks complement each other does not apply to this card.

**Which pairing works best depends on the placement, and not in the obvious direction.** Under MPS, two decode-heavy engines pair best (1.09–1.13) and two prefill-heavy engines worst (1.00–1.03): decode at small batch sizes leaves SMs free for the other engine, while two compute-bound prefills only pull each other's clock down. Under time-slicing, a prefill-heavy engine with a decode-heavy one pairs best (0.95, against 0.91–0.92). The reason is again power: the firmware sets the clock from the average power over a few milliseconds, and the decode turns pull that average down, so the prefill turns run at a higher clock, 1923 MHz against 1694 MHz in split. This complementarity in time is worth 3–4 points.

**Co-location saves a card, not energy.** Throughput per watt under MPS (1.09–1.18) is about the same as in split (1.08–1.10), and time-slicing is the worst (0.95–0.97).

**Lowering the power cap hurts co-location no more than it hurts split.** At 250 W, 17% below the default, throughput drops 7–11% in every placement and throughput per watt rises 5–9%; at 275 W throughput drops 2–5%. MPS loses about one point more than split, and time-slicing the same as split. The mean power stays right at the cap (242–245 W and 262–270 W), so the cap is binding throughout.

## Why

Two engines on one card lose half their throughput because the GPU runs only one process at a time. It hands out the whole card in turns of about 2 ms that libcuda requests for itself, and spends about 0.1 ms with the card idle at each switch. Each engine, during its own turn, uses only a small part of the SMs, and no one else may use the rest. That is why the loss is uniform across loads and engines, why the card looks no busier with two engines than with one, and why the two together fall 5–8% short of a full card.

MPS removes the turns and lets both engines' kernels share the SMs, but on a 300 W card more busy SMs means a lower clock, so most of the extra concurrency is paid for with frequency. Without a limit, MPS also lets large prefill kernels shut out small decode kernels. The execution mode, which matters for a small model alone, stops mattering under co-location because the neighbor fills the gaps that eager mode leaves.

## What it means

For two engines that must share one card of this kind, the measurements suggest:

| Situation | Use | Expect |
|---|---|---|
| Both engines throughput-oriented and saturated | time-slicing, the default | each keeps about half. MPS adds only 5–9% here, which is not worth its costs: no fault isolation between clients, an extra daemon to run, a `kill -9` on one client can take others down, and per-process usage disappears from `nvidia-smi` |
| Light load, latency matters | MPS with each process limited to 50% of the threads, or a static SM partition | TPOT about 1.7× split instead of 2.2× |
| A prefill-heavy engine next to a latency-sensitive decode engine | never unlimited MPS; a thread limit or a partition | decode protected; prefill TTFT about 2.4× split |
| One online engine next to one offline engine | unequal time slices, set from user space (chapter 3) | online TPOT 4.8–5.3 ms; the offline engine keeps about 0.2 |

Keep CUDA graphs on unless they cause other trouble, such as slow startup or capture failures; under co-location they are worth only 0–4%. And do not expect a change of execution mode to fix MPS starvation: only a limit or a partition does.

## Limits and open questions

- One card type with a tight power cap, and one pair of small models. Larger models (14B, 27B) and a card without a tight cap (the 600 W edition) may behave differently, particularly in the pairing results.
- MIG was not measured, and neither were stream priorities or green contexts. According to our literature review the latter two work only within one process, so they would not help two separate engines.
- vLLM's own controls over how prefill competes with decode, chunked prefill and `--max-num-batched-tokens`, were planned for this comparison but not measured.
- The no-graph matrix and the power measurements are one run per cell.

## Evidence

| Claim | Runs |
|---|---|
| The loss table, the MPS table, clocks, power and bandwidth under MPS | main matrix `20261105-133032` … `20261105-161300`, 3 runs per cell; summary in [`runs/_summaries/summary-20-mps.md`](../runs/_summaries/summary-20-mps.md) |
| The same loss on the previous day; GPM occupancy and bandwidth | `20261104-161750` … `20261104-171927`; summary in [`runs/_summaries/summary-20-final.md`](../runs/_summaries/summary-20-final.md) |
| Host share under 1% | solo cells `20261104-143743` … `20261104-160556` |
| Alternation in nsys | `20261105-125741` (co-located), `20261105-131234` (split) |
| Where 2.2 ms comes from | `20261105-190847`, `20261105-191120`, `20261105-190822` |
| compute-policy has no effect | `20261105-161838`, `20261105-162127`, `20261105-162415`; `20261105-162856` … `20261105-165031` |
| Concurrency under MPS | `20261105-130450` |
| Bandwidth calibration | `20261105-165607` |
| MPS starvation and its fix | `20261105-170048`, `20261105-170346` |
| Thread limit against SM partition | `20261105-131000`, `20261105-132607` |
| CUDA graphs, torch.compile and eager | eager `20261105-191421` … `20261106-013403`; no graph `20261106-013926` … `20261106-021740`; eager nsys `20261106-022156`, `20261106-022526`, `20261106-022825`; graph memory `20261105-134746` |
| Power pairing and power caps | `20261106-053326` … `20261106-064823`; clocks under time-slicing `20261106-042944`, `20261106-042607` |

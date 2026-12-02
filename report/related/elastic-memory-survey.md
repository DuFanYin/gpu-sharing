# Elastic memory: related work and existing mechanisms (2026-11-16)

Background survey for phase 4: elastic memory across several engines / stages on one GPU. Two parts: the literature (section 1) and mechanisms that already exist in code (section 2).

Sources: two research agents (11-16). Literature entries marked "original checked" were verified by opening the paper / repo page; the rest are marked "not verified". Code line numbers refer to vLLM main `9a519c0585b`, vLLM-Omni main `8ff8b02c1`, kvcached `9cad682` (cloned at `<src>/refs/kvcached`), and PyTorch 2.14.0 (allocator source sparse-cloned at `<src>/refs/pytorch-allocator`). This complements the earlier surveys from phase 3 (`related-work.md`, `prior-art.md`), which focus on compute allocation.

## 1. Literature

### 1. Dynamic memory (KV / weights) in multi-model LLM serving

| Work | Mechanism | What is elastic | Key points |
|---|---|---|---|
| **Prism + kvcached** (OSDI'26, [2505.04021](https://arxiv.org/abs/2505.04021), [kvcached](https://github.com/ovg-project/kvcached), original checked) | Memory ballooning: weights of idle models swapped to CPU, KV reservation of low-traffic models shrunk; CUDA VMM, 2 MB pages | KV, weights; **not activations** | One ledger per GPU in `/dev/shm`, **KV only**; accounts before creating pages, so over-quota requests are rejected before any CUDA call; capacity estimated about once per second (`charged + free − margin`), with free taken from MemAvailable on GB10; tiered reclaim (idle pre-mapped pages → evict prefix → engine preemption), the last two still planned. H100×32, 58 models, up to 3.3× TTFT SLO attainment. kvcached supports only vLLM <0.31 |
| CrossPool ([2606.24506](https://arxiv.org/abs/2606.24506)) | Separates the FFN weight pool of rarely used MoE models from the KV pool | Weights, KV | With kvcached as the baseline, up to 10.4× lower P99 TBT |
| Aegaeon (SOSP'25, [PDF](https://ennanzhai.github.io/pub/sosp25-aegaeon.pdf)) | Token-level preemptive model switching; manages VRAM itself, bump allocation | Weights, KV; **activation region fixed at about 10%** | 82% fewer GPUs on H20 |
| MuxServe (ICML'24, [link](https://proceedings.mlr.press/v235/duan24a.html)) | Unified KV region + shared weights + **fixed activation region**; MPS splits SMs dynamically; KV quota moves between models | KV quota | First to manage both memory and compute |
| JointServe ([2610.19822](https://arxiv.org/abs/2610.19822)) | Agent workloads; weight shards and KV share one budget, prefetched by intent | Weights, KV | Does not cover activations |
| ROSE ([2605.06534](https://arxiv.org/abs/2605.06534)) | Runs RL rollout on serving GPUs; a global physical-page allocator maps in 2 MB units | KV | When serving goes above its high watermark, the rollout KV budget is halved immediately |
| Harli ([2511.11729](https://arxiv.org/abs/2511.11729)) | Inference + PEFT fine-tuning co-located; unified VMM allocator; GreenContext splits SMs | Weight window on the fine-tuning side | Same process |
| Oneiros ([2507.11507](https://arxiv.org/abs/2507.11507)) | Remaps parameter memory of idle models to KV, using GH200 bandwidth | Weights → KV | |

Classic baselines (not memory scaling across several engines on one GPU): Llumnix (OSDI'24), QLM, BlitzScale (OSDI'25), DynamoLLM (HPCA'25), SpotServe (ASPLOS'24), DéjàVu (ICML'24), ServerlessLLM.

### 2. Virtual-memory KV allocators and the cost of VMM operations

- **vLLM extensible KV** (vllm#56492, merged 11-02): reserves the whole VA range up front and maps it all at once after warmup; **sized only once, at startup**; sleep unmaps and wake remaps at the same address, so captured CUDA graphs stay valid. Only wired into the V2 runner.
- **vAttention** (ASPLOS'25, [2405.04437](https://arxiv.org/abs/2405.04437)): for a 2 MB page, cuMemCreate takes 29 µs, cuMemUnmap 34 µs, map + setAccess about 40 µs; synchronous allocation has 5–15 ms jitter, hidden by deferred reclaim, pre-mapping and overlap with decode.
- **MoonBright** (OSDI'26, [link](https://www.usenix.org/conference/osdi26/presentation/zhang-yangyu)): on A100, mapping a new 2 MB page takes about 45 µs, **2 GB takes 36 ms, and mapping on several GPUs at once slows down roughly linearly** (2 GPUs 86 ms, 4 GPUs 180 ms); TLB flush 26.8 µs. → GB-scale resizing takes tens of ms: fine at phase granularity, not at kernel granularity.
- eLLM (DAC'26, [2506.15155](https://arxiv.org/abs/2506.15155)): **activations and KV in one pool**, with CPU memory as a buffer when memory use fluctuates; single engine.
- GMLake (ASPLOS'24), vTensor / FlexInfer: VMM stitching / CPU-side page tables (details not verified).
- PyTorch: `expandable_segments` segments can grow, and `empty_cache` unmaps free pages and returns them to the driver; **by default each graph capture gets its own private pool, which lives until the graph is freed**.

### 3. Cross-stage memory in multi-stage / omni systems

- **vLLM-Omni** ([2602.02204](https://arxiv.org/abs/2602.02204), technical report [2610.09307](https://arxiv.org/abs/2610.09307)): a static memory budget per stage; **no cross-stage elastic memory mechanism at all**; the technical report admits that the deepest level of wake / reload is not finished.
- **HorizonServe** ([2608.01785](https://arxiv.org/abs/2608.01785)): **single-GPU omni**, each stage in its own process, SMs split per stage with CUDA Green Context; finds that the main cross-stage bottleneck is memory bandwidth; **does not manage memory capacity**. Its evaluation platforms include **RTX PRO 6000**, so it can serve directly as a comparison.
- OmniCast / LiveServe ([2606.22983](https://arxiv.org/abs/2606.22983)): decides whether the LLM stage's KV stays in HBM or is offloaded to CPU, based on playback progress and interruptions; peak KV residency drops by about 26%; works within a stage, not across stages.
- M\* ([2606.12688](https://arxiv.org/abs/2606.12688)): Talker and Code2Wav in one process; three CFG contexts share one paged KV pool; no cross-component memory policy.
- SGLang-Omni (not verified): `total_gpu_memory_fraction` per stage, with the sum checked at startup; encoder activation peaks are >30 GB while the weights are about 2.5 GB.
- VoxServe, ModServe, EPD, HydraInfer, JigsawServe: do not share memory on one GPU.
- **Evidence of demand**: vllm-omni#5362 (how to split util between Talker / Code2Wav on RTX PRO 6000; "can they share one pool instead of static slices"; no reply).

### 4. Memory in diffusion serving

- **Xema** ([2607.11136](https://arxiv.org/abs/2607.11136)): **the most relevant to activation memory**. A shape-only dry run gets tensor lifetimes, then rectangle packing on "address × time" produces a static layout; it offloads / chunks / serializes only the segments that exceed the budget; caching-allocator utilization on diffusion goes from 58–89% to 88–99%. **Offline and single-process; it handles neither runtime resizing nor CUDA graphs.**
- **GenServe** ([2604.04335](https://arxiv.org/abs/2604.04335)): SD3.5 and Wan2.2 resident on the same GPU, platform **8×RTX PRO 6000**; preempts at denoising-step boundaries, pause ≤4.2 µs; "OOM is not a practical concern", guaranteed by "at most one paused video per GPU"; no activation planning.
- TridentServe, xDiT, DiffServe, PatchedServe, NIRVANA, FlexCache: no cross-engine memory.
- **LLM and diffusion co-located on one GPU with elastically shared memory: not found.**

### 5. Scaling activation / temporary memory

On the serving side there are only single-engine approaches (eLLM, Xema, memory-aware dynamic batching) and fixed activation regions (Aegaeon, MuxServe). **No work treats the activation peak, which grows with concurrency, as a resource that engines can lend to and return to each other.** From the training side, worth borrowing: STAlloc (EuroSys'26, offline spatio-temporal planning + online allocation), GMLake.

### 6. Unified-memory devices

- GH200 (CPU and GPU memory physically separate, C2C interconnect): SuperInfer (MLSys'26), DAK and Oneiros all offload KV / weights over C2C.
- GB10: kvcached estimates capacity from MemAvailable; SiliconBench ([2609.19169](https://arxiv.org/abs/2609.19169)) found that explicit budgets do not prevent memory pressure; the community suggests lowering util from 0.9 to about 0.7.
- **No paper directly addresses "offload to host, when host is the same memory".**

### 7. Memory scaling × compute sharing

MuxServe (MPS + KV quotas), semi-PD (changing the MPS ratio requires restarting workers), Harli (GreenContext + VMM, single process), HorizonServe (compute split only), LithOS (static memory). CUDA 13.4 MPS adds a cgroup memory cap (whether it can be changed at runtime is not documented); `CUDA_MPS_PINNED_DEVICE_MEM_LIMIT` is static, set at startup; Green Context does not partition memory capacity or bandwidth. **There is no precedent for combining all four: dynamic memory (especially non-KV) + dynamic SMs + multiple processes + CUDA graphs.**

## 2. Mechanisms that already exist in code

| Mechanism | What it controls | Granularity / cost | Cross-process | CUDA graph | Location |
|---|---|---|---|---|---|
| vLLM ExtensibleTensor / ExtensibleKVCache | KV physical pages: VA reserved once, physical pages mapped by prefix | ≥2 MiB; **grow only**; `release_physical` can only release everything; `commit(shrink=True)` releases everything, then maps a smaller prefix (contents lost) | No (`cuMemCreate` sets no handle type) | Compatible (fixed offsets) | `vllm/utils/extensible_tensor.py:41-142,314-324`; `v1/worker/extensible_kv_cache.py:70-198`; after sizing, it also caps the torch allocator with `set_per_process_memory_fraction` (`:333-341`) |
| vLLM CuMemAllocator / sleep | Unmaps + frees everything under a tag (weights / kv_cache / cudagraph), keeping the VA | Per tag; level 1 copies weights to pinned CPU memory | Handles can be exported (FABRIC / POSIX_FD) but are not used | Address unchanged after wake, so graphs stay valid; allocations during capture go to the `cudagraph_pool` tag | `csrc/cumem_allocator.cpp:143-161,233-249,337-446`; `device_allocator/cumem.py:256-322,455-469`; mutually exclusive with expandable_segments |
| kvcached FTensor | KV: the whole VA range is first mapped to one shared zero page; real pages are swapped in on allocation | 2 MB; on A100, create 193 µs, map 1.5 µs, set_access 36 µs, unmap 26 µs | Does not share physical pages; coordinates through a `/dev/shm` ledger; broadcasts over a unix socket between TP ranks | Compatible, and out-of-range reads after unmap do not fault (zero page) | `csrc/ftensor.cpp:89-147,416-430`; `docs/coordinator.md`; supports only vLLM <0.31 |
| vLLM-Omni CUDA IPC weight sharing | AR and DiT share one copy of the weights (currently only HunyuanImage3) | — | Yes | — | `vllm_omni/distributed/weight_sharing/` |
| MPS memory cap | Hard cap per client | Set at startup | — | — | vLLM-Omni only starts a private daemon and does not use the memory cap |
| `set_per_process_memory_fraction` | Cap on this process's torch allocator | Can be changed at any time at runtime; checked only when a new segment is created, OOM if over the cap | No | Does not cover existing graph pools or non-torch allocations | PyTorch `CUDACachingAllocator.cpp:2551-2562,3861-3865` |
| expandable_segments | torch segments can grow; `empty_cache` unmaps free pages and returns them to the driver | Pages of 2 MiB (small) and 20 MiB (large) | Exportable | — | `:345-430,4255-4272` |
| `torch.cuda.MemPool` | Routes allocations to a private pool | **No capacity cap**; a cap needs a pluggable allocator | — | — | torch `cuda/memory.py:1368-1455` |

**vLLM's KV pool cannot currently grow or shrink at runtime**: BlockPool is a fixed-length list (`v1/core/block_pool.py:159-182`), and the scheduler reads the block count only once, at init; the VA capacity itself is reserved from the profiled block count. To make it work: reserve VA for a larger capacity; to grow, commit more and append blocks to BlockPool; to shrink, first empty the high blocks (evict prefix / preempt), then add a new interface that "unmaps only the tail"; commit in fixed chunks so memory can be reclaimed chunk by chunk; for hybrid models, trackers that allocate by block count cannot exceed the count at capture time; out-of-range reads after unmap fault (kvcached avoids this with a zero page). There is a precedent: during layerwise weight updates, the emptied KV physical memory is lent out and recommitted afterwards (`extensible_kv_cache.py:598-670`).

**vLLM-Omni**: the generation stage (Code2Wav) has no budget at all (`profile_run` is a no-op); the AR stage's budget on discrete GPUs is clipped to the current free memory; across stages there is only static admission before startup; at runtime there is no lend / borrow at all. The cleanest hooks:
1. `Qwen3OmniMoeCode2Wav._max_decode_rows`: both the eager and graph paths split batches by it, and it is already wired up; it is just None on CUDA (8 on NPU). → A soft cap that can be made tunable at runtime.
2. Set `set_per_process_memory_fraction` after the generation worker warms up (copying the ExtensibleKVCache approach). → A hard cap; needs split-and-retry.
3. Wrap forward in a private MemPool + expandable segments, and call `empty_cache` afterwards to return memory quickly.

**GB10**: when vLLM detects an integrated GPU, it estimates free memory with `psutil.virtual_memory().available` (`utils/mem_utils.py:144-151`), but extensible KV sizing uses cudaMemGetInfo (`extensible_kv_cache.py:249,551`), so two different measures are mixed (we infer this makes KV too small; needs measurement); vLLM-Omni on integrated GPUs errors out when the budget exceeds free memory; kvcached uses MemAvailable; PyTorch has a private `torch.cuda._use_uvm()` (`cudaMallocManaged`).

**Biggest obstacles**: version gap (Omni is stuck at vLLM 0.33, which has no extensible KV; kvcached supports only <0.31); shrinking needs all-new code; neither side exports physical page handles, so "lending" can only mean A frees and B allocates anew; graph pools and non-torch allocations are outside what the fraction controls; on GB10 there is no single definition of free memory.

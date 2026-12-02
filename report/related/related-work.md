# Related work: how GPU resources are split when several models share one GPU or machine

Surveyed on 2026-11-05; last updated 2026-11-05 19:30 (added measurements: where the time slice comes from, and the MPS power cap). The question comes from phase 3 (co-location): when two vLLM engines work on the same GPU at the same time, do the GPU, CUDA, the driver, inference frameworks or the orchestration layer have any allocation rules, such as preemption? Is there research, an implementation, or common practice in industry? Where are the gaps?

Labels: **[doc]** stated explicitly in documentation, a paper or source code; **[meas]** the source gives measured numbers; **[inf]** our inference; **[not found]** we looked and found nothing. Entries marked ✔ were re-checked word for word against the original on the survey day; the rest come from our notes taken while reading the originals during the survey.

## Our measurements (reference point)

Machine 2 (4× RTX PRO 6000 Blackwell Max-Q, 96 GB, 300 W; SM120), driver 610.43.02, CUDA UMD 13.3, vLLM 0.33.0. Qwen3-4B and Qwen3-1.7B running load on the same GPU at the same time:

- Each engine keeps only 46–49% of its throughput, symmetric on both sides; TPOT ×2.1–2.2, TTFT about doubles.
- The sum of retained ratios is 0.92–0.96, 4–8% less than taking turns with the whole GPU solo.
- Under co-location the GPM metrics (SM active, SM occupancy 7–10%, memory bandwidth 42–55%) stay at the level of one engine; they do not add up.
- Clocks are the same as solo, which rules out throttling.

## Summary of findings

1. **By default, processes take turns holding the whole GPU in time slices, and this is documented.**
   - NVIDIA docs, verbatim ✔: "work queues belonging to different CUDA contexts cannot execute concurrently".
   - A paper measured the time slice at about 2 ms, with a length that cannot be configured ✔.
   - Device plugin docs ✔: "CUDA will simply give an equal share of time to all of the GPU processes".

   This matches what we see exactly: each side keeps about half, symmetric, and GPM does not add up. The remaining 4–8% gap is the same order of magnitude as the switch overhead [inf].
2. **Inference frameworks and the orchestration layer manage memory only, not compute.** vLLM, SGLang, Ray Serve, KServe, llm-d and HAMi only set memory quotas (fraction, bytes, LRU, sleep swap in/out). When different processes share a GPU, compute is always left to the driver's time slicing.

   There are only two ways to make kernels from two processes truly run at the same time:
   - MPS, including what is built on MPS: Dynamo GPU fractions, Run:ai / KAI SM-sharing, and SGLang-Omni's `--mps`;
   - put several models into one process, as Triton does.
3. **Common practice in industry**:
   - In production, one engine per GPU, or a hard split with MIG.
   - Small models (about 3B or less, short context) share a GPU with MPS.
   - Variants of the same base model use multi-LoRA.
   - Models that do not need to be online at the same time take turns holding the GPU solo with sleep.

   vLLM has no official guidance on several engines per GPU: #60599 still has no maintainer reply; in the older #13633 a maintainer suggested MIG or DRA.
4. **The closest public data to ours is NVIDIA Dynamo's official benchmark** ✔ (A100, Qwen3-4B ×2, 2026-10):
   - With memory isolation only and time slicing, total throughput on the shared GPU is 80–91% of "one model solo". Ours is 92–96%.
   - Switching to MPS with each model limited to 50% of SMs raises it to 106–130%.

   So **MPS is the most promising way to recover the loss, and we can try it on machine 2 now**. The ceiling is memory bandwidth: MPS does not partition memory bandwidth, and one of our engines alone already uses 42–55%.
5. **The Max-Q edition officially supports MIG** ✔ (up to 4 instances; this corrects our claim at the start of phase 3 that it was "not supported"). Machine 2 reports "No MIG-supported devices found" (`nvidia-smi -q` shows MIG Mode N/A, re-checked 2026-12-01) because the cards have not been switched to compute mode with DisplayModeSelector. Switching modes is a firmware-level change: it needs a reboot, the card can no longer drive a display afterwards, and the tool must be requested from NVIDIA. Whether to do it is still an open decision.
6. **Gaps**:
   - No paper quantifies the per-process loss of "two processes on one GPU under LLM serving load with default time slicing" (there is only the A100 data in the Dynamo docs, one qualitative report and a few blog posts).
   - We found no co-location study at all on SM120 / RTX PRO 6000.
   - There is no public measurement of how the time-slice length affects LLM TPOT / TTFT.

---

## 1. GPU / CUDA / driver layer

### 1. Default: processes take turns in time slices, no concurrency
- [doc] ✔ MPS Architecture page (updated 2026-11-04), https://docs.nvidia.com/deploy/mps/architecture.html :
  - "Work launched to the compute engine from work queues belonging to different CUDA contexts cannot execute concurrently."
  - "each MPI process is assigned a serially scheduled time-slice on the whole GPU."
- [doc] [meas] ✔ Gilman & Walls, "Characterizing Concurrency Mechanisms for NVIDIA GPUs under Deep Learning Workloads", Performance'21, arXiv [2110.00459](https://arxiv.org/abs/2110.00459). Compares priority streams, time slicing and MPS on an RTX 3090:
  - the time slice has a fixed length of about 2 ms;
  - neither the time-slice length nor process priority can be configured;
  - under time-slice scheduling there is no kernel concurrency.
- [doc] [meas] Bakita & Anderson, RTAS 2024, https://www.cs.unc.edu/~jbakita/rtas24.pdf :
  - two processes execute in mutually exclusive time intervals, with a time slice of about 2 ms (GTX 1060);
  - initializing a CUDA context itself causes about 100 ms of interference.
- [doc] In NVIDIA's open kernel modules, the default TSG time slice is 1024 µs (`kfifoChannelGroupGetDefaultTimeslice_GV100`). The values of the four levels DEFAULT / SHORT / MEDIUM / LONG are set per GPU by the closed-source part. https://github.com/NVIDIA/open-gpu-kernel-modules
- [doc] NVIDIA blog "Improving GPU Utilization in Kubernetes" (2022-06-16): the time slice is "configurable through nvidia-smi", and switching "does carry a cost": higher latency and jitter. https://developer.nvidia.com/blog/improving-gpu-utilization-in-kubernetes
- **`nvidia-smi compute-policy --set-timeslice` (0..3)**:
  - Supported on machine 2, needs root, currently Default.
  - **NVIDIA gives no millisecond values for the levels [not found]**. Only MPS v3's own compute-policy states short 10 / medium 20 / long 50 ms, and it needs driver r620 or later. https://docs.nvidia.com/deploy/mps/mpsv3-interface.html
  - **Public data from using it on LLM inference [not found]**.
  - [inf] Tuning the time slice only changes how often switches happen; it brings no concurrency. At best it recovers the 4–8% switch overhead and changes TPOT jitter; it cannot recover the main loss of about 50%.
- [meas] **We found where 2.2 ms comes from** (machine 2's RTX PRO 6000 Max-Q, driver 610.43.02, GSP firmware scheduling; runs `20261105-190847-22-timeslice-v1`, `20261105-191120-22-timeslice-short`; method: the LD_PRELOAD shim `rmtrace.c` logs libcuda's RM calls, and `spin.cu` records on-GPU time with globaltimer):
  - An LD_PRELOAD shim (`rmtrace.c`) intercepts libcuda's driver calls: after libcuda creates a context, it sends `NVA06C_CTRL_CMD_SET_TIMESLICE` = **2048 µs** for its own compute TSG, overriding the kernel module's initial value of 1024 µs.
  - With compute-policy set to Default / Short / Medium / Long, libcuda always requests 2048 µs, and it never reads compute-policy (there is no `GET_COMPUTE_POLICY_CONFIG` call). This is why `--set-timeslice` has no effect on machine 2.
  - Measured directly with the GPU global timer: each process stays on the GPU for 2091 µs at a time, and at each switch the whole GPU is idle for 98–135 µs (longer when more SM state is in use). 2091 + about 110 ≈ the 2.20 ms that nsys measured.
  - `SET_TIMESLICE` needs no privilege, and each process can change its own value. Set to 1024 / 4096 / 8192 µs, the on-GPU time becomes 1042 / 4188 / 8382 µs, about the set value × 1.024. With two processes set to 8192 : 2048, they get 78.6% : 19.7% of the time.
  - We found no documentation for any of these libcuda behaviors; they are our own measurements on machine 2.
- [doc] r620 adds the compute policy `SCHEDULING_PRIORITY` (LOW / MEDIUM / HIGH): it gives the favored process more turns but does not preempt running work. The 610 driver on machine 2 does not have it.

### 2. MPS: true cross-process concurrency, usable on machine 2 now
- How it works [doc]: several processes share one set of scheduling resources, "the GPU will allow kernel launches from different processes to run concurrently". On Volta and later, each client has its own address space and submits work directly to the hardware.
- `CUDA_MPS_ACTIVE_THREAD_PERCENTAGE` [doc]:
  - Can be set at three levels: daemon, client process, client context. A lower level can only tighten it further.
  - It is only a cap and reserves nothing; kernels from different clients can still land on the same SM.
  - NVIDIA recommends 100%/(0.5n) per client, or a non-uniform split by load.
  - https://docs.nvidia.com/deploy/mps/when-to-use-mps.html
- **Static SM partitions** [doc]:
  - Start with `nvidia-cuda-mps-control -d -S`, then `sm_partition add`; a process picks a partition via `CUDA_MPS_SM_PARTITION`. Supported on Ampere and later, from CUDA 13.1.
  - A partition owns its SMs exclusively and cannot borrow idle SMs from others.
  - **Partial error isolation from r610**: if SMs in one partition fault, only that client is terminated. The driver on machine 2 qualifies, and its `nvidia-cuda-mps-control` has `-S`.
  - https://docs.nvidia.com/deploy/mps/common-tasks.html
- Client priority [doc]: `CUDA_MPS_CLIENT_PRIORITY` has only two levels, 0 and 1; the docs call it "only a performance hint".
- Memory cap [doc]: `CUDA_MPS_PINNED_DEVICE_MEM_LIMIT`.
- **Costs** [doc]:
  - A fatal error in one client makes all clients on that GPU exit.
  - SIGKILL on a client that has not finished synchronizing can leave the server and the other clients in an undefined state; call `terminate_client` first. Take care when vLLM is killed with kill -9.
  - nvidia-smi / NVML attribute all clients' usage to the server process, which changes what our `pmon` statistics measure.
- MPS v3 (server / namespace, weighted time slices, cgroup memory partitions) needs driver r615 / r620 and CUDA 13.4 or later; **not available on machine 2**.
- MPS and CUDA graphs: not in NVIDIA's list of limitations. One forum report (TensorRT on an RTX 3070) says CUDA graphs under MPS were slightly slower, with no official explanation (2023-10-16, https://forums.developer.nvidia.com/t/performance-regression-when-using-cuda-graph-with-mps-enabled/269580 ).
- **Known MPS issues on SM120 [not found]**.

### 3. MIG: officially supported on Max-Q
- [doc] ✔ The MIG supported-GPU list (2026-11-04) includes RTX PRO 6000 Blackwell Server / Workstation / **Max-Q Workstation Edition**, CC 12.0, up to 4 instances. https://docs.nvidia.com/datacenter/tesla/mig-user-guide/supported-gpus.html
- Available profiles [doc]: 1g.24gb ×4, 2g.48gb ×2, 4g.96gb. SMs, memory and L2 are hard-split into 1/4 or 1/2.
- Prerequisites:
  - The card must be switched to compute mode with DisplayModeSelector, which turns off display output [doc]. The tool is available only on request, and NVIDIA warns that misuse can permanently damage the GPU: https://developer.nvidia.com/displaymodeselector
  - The documented minimum VBIOS for Max-Q is 98.02.6A.00.00; machine 2 has 98.02.6A.00.03, which meets it.
- Forum https://forums.developer.nvidia.com/t/mig-support-on-rtx-pro-6000-blackwell/334906 :
  - Users with Max-Q cards on the same 6A.00.03 enabled MIG after switching modes (2025-07-30, 2026-10-19).
  - Mixed with other card models (L40S / Ada), it reports "HW access out of range"; removing the other cards fixed it. Machine 2's 4 cards are all the same model.
  - An NVIDIA employee said all three editions support MIG, and only the Server edition supports vGPU (2026-04-10).
- [inf] MIG removes time slicing and interference, but each instance gets only half the GPU's memory bandwidth and L2. Decode is bandwidth-bound, so how much each engine retains in 2g.48gb must be measured. Also, partitions cannot lend idle compute to each other.

### 4. Mechanisms that work only inside one process
- Stream priority [doc]: only a hint; priorities "do not preempt already-running work". Without MPS, stream priorities of different processes are not compared with each other [inf].
- Green context [doc]: splits execution resources by SM; in the driver API since CUDA 12.4 and in the runtime API since 13.1. The docs say it is a single-process mechanism and that cross-process use needs MPS; even with SMs split, "concurrent execution … is not guaranteed". https://docs.nvidia.com/cuda/cuda-programming-guide/04-special-topics/green-contexts.html
- Compute preemption [doc]: instruction-level preemption since Pascal. Time-slice scheduling uses it to swap contexts out; it brings no concurrency by itself. On machine 2, `cudaDevAttrComputePreemptionSupported=1`.

### Summary

| Mechanism | Scope | Machine 2 | Can it recover our loss? |
|---|---|---|---|
| Default time slice | Cross-process, serial | In use | It is the source of the loss |
| `--set-timeslice` | Cross-process | The command works but has no effect: libcuda does not read it and always sets 2048 µs [meas] | No |
| Per-process TSG time slice (`SET_TIMESLICE`, set by an LD_PRELOAD shim in this repo) | Each process's own | Usable, no privilege needed [meas] | Longer slices cut the switch gap from 4.5% to about 1%; different values on the two sides split time in proportion [meas] |
| MPS (dynamic, thread %) | Cross-process, concurrent | Usable | **May recover most of it**; limited by memory bandwidth; a fault spreads to other clients |
| MPS static SM partitions (`-S`) | Cross-process, hard SM split | Usable (partial error isolation in r610) | Promising; memory bandwidth and L2 are still shared |
| MPS v3 / SCHEDULING_PRIORITY | Cross-process | Not available (needs r615 / r620) | The first gives concurrency; the second only adjusts each side's share |
| MIG 2g.48gb ×2 | Hardware isolation | Officially supported; display mode must be switched first | Removes time slicing and interference, but each part has only half the bandwidth |
| Stream priority / green context | Within one process only | Usable | No, unless both models are merged into one process |

---

## 2. Inference frameworks and the orchestration layer

### vLLM: one model per process; sharing a GPU only splits memory
- [doc] The `gpu_memory_utilization` docstring (v0.33.0) says it is a per-instance limit, with the example "two instances on one GPU, 0.5 each". The `kv_cache_memory_bytes` docstring says it "ignores gpu_memory_utilization". The FAQ suggests starting several instances with a routing layer in front.
- [#60599](https://github.com/vllm-project/vllm/issues/60599) (2026-10-08, still open): asks for the recommended way to serve several models on one GPU; **no maintainer reply**.
  - One community reply: "There's no isolation… share SMs and memory bandwidth".
  - On 10-23 someone tested embedding and a 1.5B chat model busy at the same time on an RTX 3090: drops of only 8.6% and 11.8% [meas]. [inf] Embedding kernels are short and the load does not keep the GPU saturated, so this is much better than our ~50%.
  - The 11-03 reply was posted by us.
- [#13633](https://github.com/vllm-project/vllm/issues/13633) (2025-02-20): a maintainer said multiple models in one instance are "currently not supported", suggested splitting the GPU with MIG or K8s DRA, or splitting memory with `--gpu-memory-utilization`, and admitted the latter is "not ideal".
- Sleep mode [doc] (`docs/features/sleep_mode.md`):
  - level 1 offloads weights to CPU and discards KV;
  - level 2 discards both weights and KV.
  - It is for taking turns solo, not for working at the same time [inf]. We measured it in phase 2.
- Priority [doc]: `--scheduling-policy priority` only orders requests within one engine and preempts low-priority requests when KV runs short; **it does not work across processes**.
- MPS: the only mention in the docs is for the NVDEC video decode backend (API server and engine on the same GPU). **No guidance at all on multiple models with MPS**.
- Pitfalls when sharing a GPU [doc]:
  - [#56830](https://github.com/vllm-project/vllm/issues/56830): if another process on the same GPU frees memory during startup profiling, an assertion fires and startup fails (open).
  - [#54354](https://github.com/vllm-project/vllm/issues/54354): CUDA graph memory is not counted in the budget; on 3×RTX PRO 6000 each GPU actually uses about 2.3 GiB more.
  - [#40937](https://github.com/vllm-project/vllm/issues/40937): on GPUs sliced by HAMi / MIG / MPS, cudagraph memory profiling ignores the slice limit (closed as stale).

### SGLang
- [doc] Supports request-level priority (`--enable-priority-scheduling`), but #43161 reports that `schedule_policy="priority"` crashes the scheduler as soon as it is used. `--enable-memory-saver` is the equivalent of vLLM's sleep.
- The in-engine SM-split PD-Multiplexing (green context) was removed in PR #43898 (2026-10-30) because it had few users and no CI coverage.
- RFC [#35648](https://github.com/sgl-project/sglang/issues/35648) "Same-GPU replicas with managed CUDA MPS" (2026-08-20) was auto-closed after no one followed up. It states clearly that MPS shares only execution resources; weights, KV and CUDA graphs are still stored once per replica.
- **SGLang-Omni** has a native `--mps auto|on` (`docs/basic_usage/mps_dp.md`) [doc]:
  - a process that misses the pipe directory setting "silently falls back to time slicing";
  - TTS DP2 / DP3 on the same GPU reaches 1.4–2.1× the throughput of one replica [meas].

### Triton Inference Server / TensorRT-LLM
- [doc] The rate limiter's resources are logical counters, and priority means weighted scheduling opportunities, not hardware isolation.
- [doc] When requests for several models in one process arrive at the same time, "the GPU's hardware scheduler begins working on both computations in parallel" (`model_execution.md`). [inf] This concurrency comes from sharing one CUDA context on different streams; it is not the same as our two independent processes.
- [doc] TRT-LLM backend (`docs/llama_multi_instance.md`): multiple instances on one GPU are "generally not recommended… performance implications… are unpredictable".

### NVIDIA Dynamo: official data from a setup almost identical to ours
- PR [#15584](https://github.com/ai-dynamo/dynamo/pull/15584) "Many Model Deployment Examples" (merged 2026-10-08), doc `docs/fern/pages/use-cases/gpu-sharing/gpu-sharing-results.mdx` ✔.
- Setup: 8×A100, Qwen3-4B, input 2048 / output 256, three deployments compared:
  - one model per GPU (baseline);
  - HAMi: memory limit only; in their words, "the CUDA driver time-slices the two models";
  - GPU fractions: MPS v3 namespace, 50% active threads per model, plus a memory cap.
- The appendix compares at equal concurrency per model, **the same measure as our sum of retained ratios**. Values are total throughput on the shared GPU as a fraction of "one model solo on one GPU":

  | Concurrency per model | 1 | 2 | 4 | 8 | 16 |
  |---|---|---|---|---|---|
  | HAMi (time slicing) | 90.8% | 84.8% | 80.1% | 85.2% | 89.5% |
  | GPU fractions (MPS) | 129.6% | 114.0% | 106.3% | 107.7% | 108.0% |

  The table in the main text compares at equal resident requests per GPU: HAMi 44.5–72.8%, fractions 63.5–87.9%. ITL p50 is 136–221% under time slicing and 110–154% under fractions.
- Their explanation ✔:
  - "Under time-slicing, one model's kernels wait behind the other's."
  - At low load each decode step mostly reads weights, so two models must read two copies of weights.
  - `mps-per-gpu-limits.md` states "Memory bandwidth is not partitioned… A memory-bound tenant slows its neighbors no matter how SMs are divided".
- Prerequisites ✔: driver r615 or later (MPS v3), and a forked KAI-Scheduler. #17148 says GPU fractions depend on an experimental fork and are not yet a released feature.

### Ray Serve, KServe / ModelMesh, llm-d
- Ray [doc]: "Ray resources are logical"; fractional GPUs impose no physical limit; model multiplexing evicts models within a replica by LRU.
- ModelMesh [doc]: positioned as a distributed LRU cache; the repo is archived. KServe's "multiple LLMs on one GPU?" (#5067) got no reply and was closed as stale.
- llm-d [doc]: #1973 (multi-model switching with sleep) was closed as not_planned (2026-11-03) and moved to the incubating project llm-d-fast-model-actuation, which swaps models with vLLM level 1 sleep / wake. All of these take turns solo; none runs models at the same time.

### Kubernetes GPU sharing
- NVIDIA device plugin README [doc] ✔:
  - in time-slicing mode "nothing special is done to isolate workloads", and all workloads share one fault domain;
  - "CUDA will simply give an equal share of time to all of the GPU processes";
  - MPS mode is still marked experimental and cannot be combined with time-slicing mode.
- GKE [doc]: time sharing relies on instruction-level preemption; MPS limits (active thread %, pinned memory) are software-only; the recommended combinations are MIG + MPS or MIG + time slicing. https://docs.cloud.google.com/kubernetes-engine/docs/concepts/timesharing-gpus
- HAMi-core [doc]: intercepts calls between libcudart and libcuda to virtualize memory; the compute cap is a "self-implemented time-sharing scheme". [inf] It only throttles kernel launches and brings no concurrency; the Dynamo data confirms this.
- KAI Scheduler / Run:ai v3.0 [doc]:
  - The compute mode defaults to time-slicing; only sm-sharing is concurrent, and it needs MPS and CUDA 13.4 / r615.
  - Run:ai docs: "Under full contention, both modes give each workload roughly an equal share".
- NVIDIA DRA driver [doc]: a ResourceClaim can be configured with TimeSlicing (interval Default / Short / Medium / Long) or MPS (active thread % and memory cap).

### Summary

| System | How several models share a GPU | True kernel concurrency / compute isolation | Priority / preemption |
|---|---|---|---|
| vLLM | Multiple processes + memory fraction or bytes; sleep | No | Per request, within one engine only |
| SGLang | Same; Omni has `--mps` | Core: no; Omni: yes, with MPS | Request level (buggy) |
| Triton / TRT-LLM | Multiple models in one process / instance groups | Yes within one process; no across processes | Weighted logical tokens |
| Dynamo | One deployment per model; experimental fractions | Only with MPS v3 fractions | GlobalPlanner manages the GPU budget |
| Ray Serve | Fractional GPU accounting, LRU | No (logical resources) | None |
| KServe / ModelMesh / llm-d | LRU swap in/out, model swap via sleep | No | None |
| device plugin / GKE / HAMi | Time-sliced replicas; MPS (experimental) | Time slicing and HAMi: no; MPS: yes | None |
| KAI / Run:ai | Memory share + compute mode | Only sm-sharing (MPS) | Queues and quotas |

---

## 3. Research papers

### Spatial multiplexing / SM partitioning
- **MuxServe**, ICML'24, [2404.02015](https://arxiv.org/abs/2404.02015) [doc]:
  - Mechanism: co-locates several LLMs by popularity and splits prefill and decode into jobs; each LLM runs several vLLM processes, and MPS gives each process an SM share.
  - Setup: 32×A100.
  - Result: up to 1.8× throughput; up to 2.9× more requests at 99% SLO. Open source: hao-ai-lab/MuxServe.
  - Its "temporal multiplexing" baseline is round-robin at the scheduler level, **not CUDA's default time slicing**.
  - Closest to our setup (several independent vLLM processes + MPS).
- **gpulets**, ATC'22, [2109.01611](https://arxiv.org/abs/2109.01611) [doc]: splits one GPU into parts with MPS, with interference prediction; CNN inference on RTX 2080 Ti, average throughput gain of 61.7–102.6%. Open source: casys-kaist/glet.
- **Orion**, EuroSys'24: intercepts kernel launches and schedules them with interference awareness, based on each operator's compute / memory profile; up to 7.3× throughput when co-located with best-effort tasks. Open source: eth-easl/orion.
- **The following all partition within a single model and a single process**, so they do not apply directly to two independent vLLM processes:
  - DuetServe [2511.04791](https://arxiv.org/abs/2511.04791): splits SMs between prefill / decode with libsmctrl, 2×H100, up to 1.3×;
  - Bullet [2504.19516](https://arxiv.org/abs/2504.19516);
  - Nexus [2507.06608](https://arxiv.org/abs/2507.06608): the abstract says memory bandwidth contention is the key bottleneck;
  - NanoFlow [2408.12757](https://arxiv.org/abs/2408.12757) (OSDI'25);
  - semi-PD [2504.19867](https://arxiv.org/abs/2504.19867);
  - POD-Attention [2410.18038](https://arxiv.org/abs/2410.18038).

### MPS co-location
- **Festina**, ATC'26, [2606.30391](https://arxiv.org/abs/2606.30391) [doc]:
  - An energy-driven control plane that jointly decides request placement, the MPS SM split and GPU frequency; 8×H100 + vLLM.
  - The baselines use 1.3–1.56× its energy; SLO attainment is within 2% of Aegaeon.
  - Does not measure default time slicing.
- **Splitwiser**, [2505.03763](https://arxiv.org/abs/2505.03763) (a course-report-style paper) [doc]:
  - A10 + OPT-125m + vLLM: two vLLM processes with MPS are 1.42× faster than one instance.
  - **Two processes without MPS are "always worse than a single vLLM"**, a qualitative statement only.
  - This is the only paper that explicitly measured "two vLLM processes without MPS".

### Multi-model scheduling and preemption (background)
- **Aegaeon**, SOSP'25, [PDF](https://ennanzhai.github.io/pub/sosp25-aegaeon.pdf) [doc]:
  - Auto-scales models per token; in essence, the scheduler time-multiplexes at token granularity. 16×H800, up to 7 models per GPU.
  - In a production beta, GPUs dropped from 1192 to 213.
  - It argues that MPS or time-multiplexing approaches are limited by memory to 2–3 models per GPU.
  - [inf] It solves "too many models to fit in memory". The lesson for us: rather than let CUDA rotate blindly every ~2 ms, let one scheduler decide explicitly who runs first.
- **Prism**, OSDI'26, [2505.04021](https://arxiv.org/abs/2505.04021) [doc]: uses memory ballooning to reclaim KV and weight memory between models. Its companion kvcached is open source, but only tested up to vLLM 0.30; it manages memory only, not compute.
- **JointServe** [2610.19822](https://arxiv.org/abs/2610.19822): weights and KV share one memory budget; no concurrent co-location.
- **Towards Multi-Model LLM Schedulers** [2605.19593](https://arxiv.org/abs/2605.19593): most of the preemption overhead is reloading models; does not measure concurrency on one GPU.
- Others: REEF (OSDI'22, microsecond-level kernel preemption, mainly on AMD GPUs), Clockwork [2006.02464](https://arxiv.org/abs/2006.02464), AlpaServe [2302.11665](https://arxiv.org/abs/2302.11665), ServerlessLLM [2401.14351](https://arxiv.org/abs/2401.14351), Llumnix [2406.03243](https://arxiv.org/abs/2406.03243), BlitzScale [2412.17246](https://arxiv.org/abs/2412.17246), Tally [2410.07381](https://arxiv.org/abs/2410.07381), LithOS [2504.15465](https://arxiv.org/abs/2504.15465) (SOSP'25, TPC-level scheduling, 13× lower tail latency than MPS). None of these measures two processes co-located at the same time under default time slicing.

### Measuring and characterizing interference
- **Gilman & Walls** [2110.00459](https://arxiv.org/abs/2110.00459) ✔: basis for the mechanism; see section 1.
- **Elvinger et al.**, "Understanding GPU Resource Interference One Level Deeper", SoCC'25, [2501.16909](https://arxiv.org/abs/2501.16909) [doc] [meas]:
  - Setup: H100 NVL + vLLM.
  - With decode co-located in one process with a sleep kernel, P90 TBT rises from 7.53 ms to 16.56 ms (head-of-line blocking in block scheduling because registers run out).
  - Even with SMs separated by green contexts, memory bandwidth interference still causes up to 1.3× slowdown.
  - Points out that MPS SM caps do not guarantee exclusive SMs.
  - Open source: eth-easl/gpuutil-interference.
- **Villarrubia et al.**, [2604.22430](https://arxiv.org/abs/2604.22430) (J. Supercomputing 2026) [doc]:
  - A30, HPC benchmarks (not LLM). With default time slicing as the baseline: +30% at the best MPS split; about 30% worse with MPS under heavy memory contention.
  - MIG is more stable, but its partitions are coarser.

---

## 4. Industry practice and public discussion

- **Databricks**, "Scaling Small LLMs with NVIDIA MPS", 2026-01-26 ✔, https://www.databricks.com/blog/scaling-small-llms-nvidia-mps [meas]:
  - Setup: H100, two engines under MPS vs one engine.
  - Decode-heavy: over 50% throughput gain for small models with short context; under 10% at 7B or 2k context, or even slower.
  - Prefill-heavy: over 100% gain below 3B; no gain above 3B.
  - Most of the gain comes from attention not filling the GPU.
  - When CPU overhead is the bottleneck (Gemma-4B): vLLM async scheduling +33%, two MPS engines +35%.
  - Their conclusion, verbatim: MPS is "a sharp, specialized tool", "rarely a general-purpose win"; there is no isolation, and an OOM in one engine affects the others.
- **NVIDIA forum, DGX Spark + MPS**, 2026-07-13, https://forums.developer.nvidia.com/t/serving-multiple-small-llms-on-dgx-spark-with-cuda-mps/376724 [meas]:
  - Qwen3.5-4B: two servers under MPS reach 621 tok/s in total, one server 570 (ratio 1.09).
  - The two runs used different request parameters, so the comparison is not strict.
  - This is the public MPS data point closest to our setup.
- **NVIDIA technical blog**, 2026-03-25, https://developer.nvidia.com/blog/maximize-ai-infrastructure-throughput-by-consolidating-underutilized-gpu-workloads/ [meas]:
  - ASR + TTS + LLM pipeline on A100, per-GPU throughput: solo 0.74, time slicing 0.76, MIG 1.00 req/s.
  - Recommends MIG as the production default, and time slicing only for development, CI and PoC.
- **Valyu**, "Packing five models onto one GPU" (page undated), https://www.valyu.ai/blogs/packing-five-models-onto-one-gpu [meas]:
  - Also RTX PRO 6000 Blackwell, 5 vLLM processes.
  - Without MPS it broke down under mixed load; the author blames short kernels queuing behind long kernels under time slicing.
  - With MPS: 190→230 req/s, embedding throughput 28→83 req/s.
  - Pitfalls: when the MPS daemon and the processes in the container run under different UIDs, MPS looks broken; K8s MPS splits memory evenly.
- **GitHub `vizzz40/vllm-batching-vs-gpu-sharing`** [meas]: RTX 4050 Laptop, two containers under default time slicing; at the same total load, combined tokens/s is 47–53% lower than one instance. It compares totals, which is a different measure from ours.
- **Other reports** [doc]:
  - e-INFRA CZ (2025-10-19): the MPS built into GPU Operator is "not actually usable"; they had to configure it by hand and enable HostIPC.
  - FOSDEM 2026 "One GPU, Many Models": under MPS, starting several processes at once causes OOM because memory peaks add up; stagger the starts.
  - vLLM forum: a second container fails to start; the fix is to stagger the starts.
  - These pitfalls match our phase 3 practice of starting engines one after another.
- Discussions with numbers on Reddit / HN: [not found].

---

## 5. Comparison with our measurements

| Source | Setup | Total retained under time slicing | Total retained with concurrency |
|---|---|---|---|
| **This work** | RTX PRO 6000 Max-Q, 4B + 1.7B, vLLM 0.33 | **0.92–0.95** | MPS uncapped 1.05–1.14; 50% each / static partitions 1.08–1.17 |
| Dynamo official ✔ | A100, 4B ×2, 2048 / 256 | 0.80–0.91 | MPS v3 50/50: 1.06–1.30 |
| DGX Spark forum | 4B ×2 | — | MPS: 1.09 (loose measure) |
| Splitwiser | A10, OPT-125m ×2 | "always worse than a single one" | MPS: 1.42× |
| vLLM #60599 reply | 3090, embedding + 1.5B | about 1.8 (each side drops 9–12%) | — |

- **"Each keeps about half, total slightly below 1" is common under time slicing**; our data is slightly better than Dynamo's A100 data. The #60599 case is much better; [inf] this is because the embedding load does not keep the GPU saturated and its kernels are short, so it is not two loads running at full load the whole time.
- **What we expected from MPS [inf]**:
  - Our SM occupancy is only 7–10%, so there is plenty of compute headroom; but one engine alone already uses 42–55% of memory bandwidth, and two concurrent engines will approach the bandwidth limit.
  - Based on Dynamo (1.06–1.30), DGX Spark (1.09) and Databricks (small gains above 4B), we expect a total of 1.0–1.3; getting each engine back to 100% is unlikely.
  - Light load (concurrency 4) should gain the most, saturated load the least.
  - This separates the two losses: time slicing and memory bandwidth.
- The 4–8% gap: same order of magnitude as one context switch every 1–2 ms plus cold L2 / TLB after each switch [inf]. The nsys timeline shows the switch interval and the gaps directly.
- **Measured update (2026-11-05, main matrix `20261105-133032`–`20261105-161300`)**:
  - Time slicing: nsys shows the two processes on machine 2 alternate every 2.20 ms; with `--set-timeslice` set to Short / Medium / Long, slice length and throughput do not change.
  - MPS lands in the expected 1.0–1.3 range (1.05–1.17), but **the limit is the 300 W power cap, not memory bandwidth**: under MPS the GPU stays at sw-power-cap, SM clocks are 11–18% lower, and memory bandwidth reaches only 55–80% of its real limit.
  - Under uncapped MPS, a prefill-heavy neighbor leaves the decode-heavy engine only 24% (nsys: for 52% of the time it has no kernel running). This is consistent with the head-of-line blocking in block scheduling that Elvinger et al. (SoCC'25) describe. Capping threads at 50% or using static partitions removes it.

## 6. Impact on our next steps

Following the order planned for phase 3 (direct nsys evidence → MPS → in-engine parameters), these are the changes after the survey (written on 11-05; items 1–3 were done the same day):

1. **nsys timeline** (direct evidence, no root needed):
   - verify that the two processes' kernels never overlap;
   - measure the time-slice length (the literature says about 2 ms, the source default is 1024 µs);
   - measure the switch gaps.
2. **MPS, doable on machine 2 now**:
   - a. default MPS (no thread % cap) across the three loads;
   - b. `CUDA_MPS_ACTIVE_THREAD_PERCENTAGE` at 50/50 and in proportion to load (e.g. 60/40);
   - c. static SM partitions `-S` / `sm_partition` (partial error isolation in r610);
   - d. if needed, compare CUDA graphs with `--enforce-eager` (a forum post reported MPS + graphs being slower).

   Notes:
   - under MPS, NVML per-process stats go to the server, so `pmon` accounting must change;
   - stop clients with `terminate_client` first, not kill -9;
   - the daemon and vLLM must run under the same UID.
3. **Time-slice length**: `nvidia-smi compute-policy --set-timeslice 1/2/3`, and look at how the TPOT distribution and the 4–8% gap change. Needs root; reset to 0 afterwards.
4. **MIG 2g.48gb ×2**: needs an admin decision on switching to compute mode (risky, needs a reboot, no display afterwards). If it can be done, it adds the "hardware isolation, half bandwidth" point of comparison.
5. vLLM in-engine parameters (originally item 3) proceed as planned; also check whether 0.33 enables async scheduling by default (Databricks measured +33%). [not found]

## Where the gaps are

1. **No paper quantifies, under LLM serving load, the loss when two processes share a GPU under default time slicing**: per-process retained ratio, TPOT / TTFT inflation, sum of retained ratios, GPM not adding up. Papers mention time slicing in passing as an "obviously bad" baseline. On the engineering side there is only the one set of A100 data in the Dynamo docs, plus a few blogs and GitHub experiments.
2. **No co-location study at all on SM120 (RTX PRO 6000 / 50 series)**: no comparison of time slicing, MPS (thread % and static partitions), MIG or green contexts. Existing comparisons focus on A30, A100 and H100, and most are not LLM loads.
3. **No cross-process compute allocation at the framework level**: neither vLLM nor SGLang has official guidance for several engines on one GPU, and SGLang's MPS RFC stalled. The only ready options are driver-level MPS and experimental orchestration features built on MPS v3 (r615 or later).
4. **Effect of time-slice length on LLM inference**: no official millisecond values for the levels, and no public measurement.
5. **Combining elastic memory sharing (kvcached / sleep) with compute sharing (MPS)**: no public evaluation on recent vLLM.
6. **Why small-model decode with very low SM occupancy still fills a whole time slice**: that is, how time-slice granularity interacts with decode step length and CUDA graph replay. We found no dedicated analysis.

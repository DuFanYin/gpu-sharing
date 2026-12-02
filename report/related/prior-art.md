Written 2026-11-06 01:34 (UTC+8). Scope of this novelty search: papers, arXiv preprints, vendor docs and open-source code from 2011–2026, with a focus on 2022–2026. Method: web search; reading the original papers (the XSched, GPreempt and ConServe PDFs converted to text and searched); reading the arXiv HTML of Valve, LithOS, Tally and Hummingbird; cloning the XSched / cuXtra / GPreempt repos to read the code; and diffing headers from the 610.43.02 and 620.70.06 tags of NVIDIA open-gpu-kernel-modules. We ran no GPU programs.

# Findings first

- **Direction 1 (user-space control of TSG scheduling): partly done, and the core mechanism is already published.**
  - XSched (OSDI'25) already changes the TSG time slice of the process's own context from inside the application process, through nvidiactl ioctls, on desktop/server discrete GPUs (set to 0 = interrupt, restore = resume). It combines this with an LD_PRELOAD shim and a global daemon for cross-process scheduling.
  - Valve (Tencent, arXiv 2026-04) pauses offline processes in production with channel disable/enable ioctls to serve online LLMs. It changes 1 line of the driver.
  - GPreempt (ATC'25) uses TSG time slices for LC/BE preemption, but patches the open kernel module.
  - What remains is narrow: a design that "does not intercept CUDA APIs at all, does not change the driver, and uses only public RM controls (weighted time slices + GPFIFO_SCHEDULE + PREEMPT)"; allocating GPU time in proportion to time slices; which controls need no privilege and how this changes across driver versions (610→620); measurements on GSP firmware + Blackwell; SLOs for LLM serving.
- **Direction 2 (cross-process LC/BE co-location of heterogeneous models): partly done.**
  - Much work mixes online and offline requests within one engine on the same model (ConServe, HyGen, Echo, BROS). ConServe explicitly assumes "offline tasks share the same model".
  - Cross-process LC/BE also exists: Valve (production, online + offline LLM inference), Tally, Orion, TGS, LithOS, XSched, Hummingbird.
  - **Not seen**: work that co-locates, as LC/BE on a single workstation GPU, "a chat LLM (vLLM)" with "an offline document-ingestion pipeline of different models in different processes, such as VLM parsing + OCR", without changing the engine or the driver and without MPS. Valve is the closest, but it runs on 8-GPU data-center nodes, its offline loads are all LLM inference according to the paper, and it needs a 1-line driver change and a framework patch of about 20 lines.

---

# Direction 1: user-space control of scheduling between GPU processes

## 1.1 Closest work

| Name | Venue/year | Mechanism | Privilege / driver change / MPS / API interception | Cross-process? | Targets LLMs? | Links |
|---|---|---|---|---|---|---|
| **XSched** (Shen et al., SJTU IPADS) | OSDI 2025 | XQueue abstraction with three preemption levels. Lv3 has a "TSG-based" implementation: set the time slice of the preempted TSG to 0, and set it back to the original value to resume. The paper says this was implemented on "desktop and server GPUs" such as GV100. It calls `cuXtraSetTimeslice(ctx, us)` from the closed-source library cuXtra. The cuXtra README says it uses "CUDA export tables and specific driver ioctls"; the binary contains the string "ioctl nvidiactl failed when calling CtxSetTimeslice()" | No driver change (neither the paper nor the repo mentions a driver patch). **Intercepts the CUDA driver API** (XShim is an LD_PRELOAD library). No MPS. Whether root is needed: not stated in the paper or the README, **not verified** (we infer it is not needed, since the ioctl is sent from inside the process to its own context) | Yes. "XShim, XPreempt, and XAL ... preloaded into the application process, while the scheduler runs as a shared system service daemon". The paper says the TSG approach is "only capable of inter-process scheduling" | Not in the paper. The cases are ResNet-152, BERT-large (Triton), a Paella baseline, whisper.cpp. The repo later added llama.cpp integration; vLLM integration is listed as unfinished | [paper page](https://www.usenix.org/conference/osdi25/presentation/shen-weihang), [PDF](https://ipads.sjtu.edu.cn/zh/publications/osdi25-shen-weihang.pdf), [code](https://github.com/XpuOS/xsched), [cuXtra](https://github.com/XpuOS/cuxtra) |
| **Valve** (Liu et al., Tencent/PKU) | arXiv 2604.07874, 2026-04 | Injects a runtime into the online process. Intercepts the CUDA init ioctl to get the (GPU-client, channel) handles. When the online side gets busy, it sends channel-disable ioctls to all offline processes on the node; on Pascal+, disable triggers a hardware context save. Each online request preempts at most once; preemption latency <1 ms | **1-line driver change**: turns on a flag that bypasses a shared write lock (Turing+), cutting preemption latency on an 8-GPU node from >5 ms to <1 ms. Intercepts ioctls and kernel launches. No MPS. Root: not stated in the paper, **not verified** | Yes. The online process controls the channels of other, offline processes | Yes. Online LLM inference; offline work is document processing, data analysis, reward/critic scoring, etc. Production deployment of about 8,054 GPUs | [arXiv](https://arxiv.org/abs/2604.07874), [HTML](https://arxiv.org/html/2604.07874v1) |
| **GPreempt** (Fan et al., Tsinghua) | USENIX ATC 2025 | "timeslice-based yield": BE tasks get very short time slices (e.g. 200 µs) and LC tasks very long ones; plus hint-driven early preemption. Preemption latency <40 µs | **Changes the driver**: the repo's `patch/driver.patch` (522 lines) modifies open kernel module 550.120. The patch adds an escape `NV_ESC_RM_QUERY_GROUP` to find the TSGs of other threads, and replaces `Nv04ControlWithSecInfo` with `Nv04Control`, which bypasses the client security check (our reading of the patch). Installing needs sudo to reload the module. No MPS | Yes (LC and BE are different tasks; the patch enables cross-client control) | No. DNNs in DISB (ResNet/VGG/BERT etc.), scientific computing, graph computing; A100 and AMD MI100 | [paper page](https://www.usenix.org/conference/atc25/presentation/fan), [code](https://github.com/thustorage/GPreempt) |
| **GCAPS** (Wang, Liu, Wong, Kim) | ECRTS 2024 | Rebuilds the runlist by priority in the Tegra driver to get TSG-level preemption; gives a response-time analysis | **Changes the driver** (nvgpu, "at the device driver level"); applications add one macro line. The earlier arXiv 2401.16529 says: "there is no interface provided to configure the time slice length and TSG priority settings from the user space" (about Tegra) | Yes (process-level TSG) | No. Real-time task sets, Jetson Xavier NX / Orin Nano | [arXiv](https://arxiv.org/abs/2406.05221), [DROPS](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ECRTS.2024.14), [earlier work](https://arxiv.org/abs/2401.16529), [code](https://github.com/rtenlab/gcaps-super-repo) |
| **Bakita & Anderson, "Demystifying NVIDIA GPU Internals to Enable Reliable GPU Management"** | RTAS 2024 | Reverse-engineers GPU topology, runlists, TSGs and copy engines; the tool nvdebug exposes runlists and more through /proc/gpuX | nvdebug is a **kernel module** and needs `sudo insmod`. The interfaces listed on the AE page are mostly read-only (device_info, runlistX, etc.). Writable control interfaces (such as preempt/disable channel) **could not be verified** this time: nvdebug's GitHub URL returns 404 | Observes globally | No | [AE page](https://www.cs.unc.edu/~jbakita/rtas24-ae), [NSF PAR](https://par.nsf.gov/biblio/10510349) |
| **Capodieci et al., "Deadline-based Scheduling for GPU with Preemption Support"** | RTSS 2018 | EDF + CBS preemptive GPU scheduling, running as a software partition on the NVIDIA hypervisor; modifies the Tegra runlist construction logic | Needs hypervisor / driver-level control (Drive PX Parker, gp10b). Has NVIDIA authors | Yes | No (graphics/real-time tasks) | [PDF](https://hipert.unimore.it/people/marko/papers/RTSS18.pdf) |
| **NVIDIA DRIVE OS: libnvrm_gpusched / nvrm_gpusched** | Vendor docs (DRIVE OS 5.x) | Per-process timeslice, interleave and preemption type on Tegra; env var `NVRM_GPU_CHANNEL_TIMESLICE`; "A privileged application can set scheduling parameters (timeslice and interleave) on behalf of other applications based on their PID" | Setting them for other processes needs privilege; Tegra only | Yes | No | [docs](https://docs.nvidia.com/drive/drive-os-5.2.6.0L/drive-os/DRIVE_OS_Linux_SDK_NGC_Development_Guide/Graphics/graphics_gpu_scheduling.html) |
| **nvshare** | Open-source project | LD_PRELOAD replaces cudaMalloc with cudaMallocManaged; a scheduling daemon hands out a GPU "lock" so only one client runs at a time; default time quantum 30 s | The daemon needs root (it creates a socket in /var/run); intercepts the API; does not touch TSGs | Yes | No (general purpose) | [code](https://github.com/grgalex/nvshare) |
| **TimeGraph / Gdev / GPUSync** (older work) | ATC'11 / ATC'12 / RTSS'13 | GPU command scheduling, budgets and real-time locks in an open-source driver (nouveau/DRI) or on top of the driver | Changes the driver or relies on the open-source driver stack. XSched says: "TimeGraph only works with drivers built on the Direct Rendering Infrastructure" | Yes | No | [TimeGraph](https://www.usenix.org/conference/usenixatc11/timegraph-gpu-scheduling-real-time-multi-tasking-environments), [Gdev](https://www.usenix.org/conference/atc12/technical-sessions/presentation/kato) (GPUSync link not verified) |
| **Gilman & Walls, "Characterizing Concurrency Mechanisms for NVIDIA GPUs under Deep Learning Workloads"** | arXiv 2110.00459 (2021); extended abstract in Performance 2021 / SIGMETRICS PER | Measures on Ampere whether priority streams, time slicing and MPS can serve both inference latency and training utilization; concludes that fine-grained preemption is missing | Measurement only; changes nothing | Yes | No | [arXiv](https://arxiv.org/abs/2110.00459) |

## 1.2 GPU preemption and priority scheduling for DNN inference, item by item

| Name | Venue/year | Driver / kernel module change? | root? | MPS? | Intercepts CUDA API? | Cross-process? | LLM? | Links |
|---|---|---|---|---|---|---|---|---|
| REEF | OSDI'22 | Yes (integrated into the AMD ROCm driver and compiler); reset-based, idempotent kernels only | Needed for the driver change | No | Own runtime | One serving process manages several models | No (DNN; AMD MI50 only) | [paper page](https://www.usenix.org/conference/osdi22/presentation/han) |
| Orion | EuroSys'24 | No | No | No | Yes (intercepts kernel launches, integrated into PyTorch) | In the open-source implementation, multiple clients are threads in one process (**not verified**, based on our impression of the codebase) | No (DNN inference/training) | [code](https://github.com/eth-easl/orion), [page](https://fotstrt.github.io/publication/2024-orion) |
| TGS | NSDI'23 | No (at the OS layer under containers) | **Not verified** | No | Yes (adaptive rate control + transparent unified memory) | Yes (across containers) | No (training, production/opportunistic jobs) | [paper page](https://www.usenix.org/conference/nsdi23/presentation/wu) |
| Paella | SOSP'23 | No | No | No | Compiler + client + scheduler co-design that bypasses the hardware scheduler | Yes (local clients) | No | [PDF](https://homes.cs.washington.edu/%7Evincent/files/ng23paella.pdf) |
| Clockwork | OSDI'20 | No | No | No | A single worker process owns the GPU and loads the models | No (centralized execution) | No | [paper page](https://www.usenix.org/conference/osdi20/presentation/gujarati) (not re-verified this time) |
| PipeSwitch | OSDI'20 | No | No | No | Own runtime, pipelined model switching | Switching within one process | No | [paper page](https://www.usenix.org/conference/osdi20/presentation/bai) (not re-verified this time) |
| Salus | MLSys'20 | No | No | No | Modified TensorFlow, single execution service | No (centralized) | No | [arXiv](https://arxiv.org/abs/1902.04610) |
| GPUlet ("Serving Heterogeneous ML Models on Multi-GPU Servers with Spatio-Temporal Sharing") | ATC'22 | No | **Not verified** | **Yes** (MPS for spatial partitioning) | No | Yes | No (heterogeneous DNNs, all online) | [paper page](https://www.usenix.org/conference/atc22/presentation/choi-seungbeom) (not re-verified this time) |
| Tally | ASPLOS'25 | No | The paper does not say it is needed | No | Yes. Client-side LD_PRELOAD "intercepts device code and API calls initiated by client processes" and forwards them to the Tally server; transforms kernels into sliced/preemptible forms and replaces cuBLAS with CUTLASS | Yes (client-server) | Partly. Inference includes Llama-2-7b; the scenario is high-priority inference + best-effort training | [arXiv](https://arxiv.org/abs/2410.07381) |
| XSched | OSDI'25 | No (the TSG approach uses an ioctl); the Lv3 queue-based approach uses a debug trap | Not stated | No | Yes | Yes | Not in the paper | See 1.1 |
| GPreempt | ATC'25 | **Yes** | Yes (module install) | No | Provides an API that applications must adopt | Yes | No | See 1.1 |
| LithOS | SOSP'25 | The paper does not mention driver changes | Not stated | **Yes** ("we build on top of MPS") | Yes (LibLithOS "mimics the native CUDA library") | Yes (several applications, separate address spaces) | Yes (Llama 3 8B, GPT-J 6B, TensorRT-LLM) | [arXiv](https://arxiv.org/abs/2504.15465) |
| Hummingbird | arXiv 2601.04071 (2026) | No | Not stated | No | Yes (intercepts the driver API, splits kernels into small pieces at the PTX level, preemption latency capped at 400 µs) | Not stated | Yes (Llama-8B, Yi-34B as high priority; llama.cpp) | [arXiv](https://arxiv.org/abs/2601.04071) |
| SGDRC | PPoPP'25 | No (software SM masking, memory channel coloring) | Not verified | Not verified | Yes | Yes | No (DNN) | [page](https://ppopp25.sigplan.org/details/PPoPP-2025-Main-Conference-1/48/SGDRC-Software-Defined-Dynamic-Resource-Control-for-Concurrent-DNN-Inference-on-NVID) |
| Missile | arXiv 2407.13996 | No (software cache coloring) | Not verified | Not verified | Yes | Yes (LS/BE multi-tenant) | No | [arXiv](https://arxiv.org/abs/2407.13996) |
| FlexSched | J. Supercomputing 2022 | We found only this one work with the name; it is a CTA allocation scheduler for concurrent kernels, not an inference preemption system | — | — | — | — | No | [page](https://riuma.uma.es/entities/publication/12de367c-583b-4fe3-8e21-8daa7acf5afb) |
| BLESS | **Original paper not found**. Seen only in a citation in a 2026 DATE paper: "KRISP and BLESS propose fine-grained resource allocation". Venue and mechanism not verified | — | — | — | — | — | — | — |
| "LLM-aware GPU preemption" | **No paper found** under this name | — | — | — | — | — | — | — |

## 1.3 Differences and novelty assessment

**Assessment: partly done. The core mechanism has been done and cannot be the main contribution.**

Already done:
1. "A process tunes the time slice of its own TSG, without changing the driver." XSched's cuXtra does exactly this, on discrete GPUs such as GV100. The XSched paper writes "We implemented a similar approach on desktop and server GPUs (e.g., GV100)".
2. "LD_PRELOAD shim + external daemon for cross-process scheduling." This is XSched's architecture.
3. "Using time slices for LC/BE preemption." Done by GPreempt (driver change) and XSched Lv3 (time slice set to 0).
4. "Pausing offline processes (channel/TSG not scheduled) to protect an online LLM." Valve does this in production, using channel disable.

Not yet seen (possible points of difference):
1. **No CUDA API interception at all.** XSched's scheduling relies mainly on Lv1, which intercepts and buffers commands, and uses the TSG only as an "interrupt" switch; Valve intercepts ioctls and kernel launches. We only get the TSG handle at context creation and never touch the launch path afterwards. So CUDA Graphs, closed-source libraries and any engine work unchanged (Valve criticizes XSched Lv2/Lv3 for working poorly with CUDA Graphs).
2. **Weighted allocation by time-slice ratio.** All the work above treats the time slice as a binary switch (0/original, very short/very long). We have not seen anyone measure proportional shares such as 78.6%:19.7% from 8192:2048 systematically, or use them for proportional-share scheduling.
3. **The full set of unprivileged controls and how it changes across versions.** SET_TIMESLICE, GPFIFO_SCHEDULE and PREEMPT are NON_PRIVILEGED; SET_INTERLEAVE_LEVEL / MAKE_REALTIME need CAP_SYS_NICE in 610, and 620 opens up LOW/MEDIUM and adds the global SCHEDULING_PRIORITY policy. We have not seen a paper lay this out. GPreempt's patch shows the converse: controlling another process's TSG needs a driver change; controlling only your own TSG does not.
4. **Measurements on GSP firmware scheduling + Blackwell (sm_120) + open kernel module 610/620.** The papers above are all on Volta/Ampere (GV100, A100) or Tegra, and all predate the spread of GSP.
5. **libcuda sets 2048 µs on its own TSG, and `nvidia-smi compute-policy --set-timeslice` has no effect on 610.** We found no prior report of this. Note that the nvidia-smi manual says the policy is "applied by compute UMDs to their work at context creation", which conflicts with our measurements on 610; we need to re-test on 620 before drawing a conclusion.

Recommendation: direction 1 should not be pitched on its own as "the first user-space control of TSG scheduling". It can be written as "a non-intrusive TSG control plane with zero API interception" + a map of privileges across driver versions + measurements on new hardware, serving as the mechanism layer for direction 2; or as a workshop / measurement paper.

---

# Direction 2: online/offline (LC/BE) co-location of heterogeneous model engines

## 2.1 Closest work

| Name | Venue/year | Mechanism | Privilege / driver change / MPS / API interception | Cross-process? | Heterogeneous models? | Targets LLMs? | Links |
|---|---|---|---|---|---|---|---|
| **Valve** | arXiv 2604.07874 (2026) | Compute preemption by channel disable/enable (<1 ms, at most once per request) + memory reclaim without page faults + dynamic memory reservation; places offline jobs across GPUs | 1-line driver change; framework patch <20 lines (exposes invalidated KV blocks); intercepts ioctls; no MPS | Yes | The abstract lists "colocate different models" as a problem to solve; the evaluation is 7B online + 7B offline. Embedding, vision and OCR do not appear in the paper | Yes | [arXiv](https://arxiv.org/abs/2604.07874) |
| **ConServe** (Qiao et al., Berkeley/UCLA) | arXiv 2410.01228; the page lists ICML'26 | In-engine: token-level latency-aware scheduling + sub-iteration, layer-wise preemption + incremental KV management. Based on vLLM 0.8.4 | Valve counts its framework changes at >5000 lines; no driver change | No (single engine) | No. The paper says: "offline tasks share the same model" | Yes | [arXiv](https://arxiv.org/abs/2410.01228), [PDF](https://web.cs.ucla.edu/~harryxu/papers/conserve-icml26.pdf) |
| **HyGen** | arXiv 2501.14808; NeurIPS 2025 | In-engine two-phase scheduling: online first, then fill with offline work using a latency predictor; prefix-sharing ordering | Changes the engine | No | No (same model) | Yes | [arXiv](https://arxiv.org/abs/2501.14808) |
| **Echo** | arXiv 2504.03651 | In-engine online/offline co-scheduling + KV cache management | Changes the engine | No | No | Yes | [arXiv](https://arxiv.org/abs/2504.03651) |
| **BROS** | arXiv 2504.09590 | Mixes RT/BE requests in one LLM engine; RT can take BE's KV blocks (bidirectional layout + lazy checkpointing) | Own engine (modified vLLM PagedAttention kernel) | No | No | Yes | [arXiv](https://arxiv.org/abs/2504.09590) |
| **Tally** | ASPLOS'25 | High-priority inference + best-effort training; kernel slicing/preemption transforms | LD_PRELOAD + server; no MPS | Yes | Yes (inference and training, different models) | Partly (Llama-2-7b inference) | [arXiv](https://arxiv.org/abs/2410.07381) |
| **LithOS** | SOSP'25 | TPC-level scheduling + kernel atomizer + DVFS power saving; multi-tenant HP/BE | Built on MPS; replaces CUDA libraries | Yes | Yes | Yes (Llama 3 8B, GPT-J, Triton/TensorRT-LLM) | [arXiv](https://arxiv.org/abs/2504.15465) |
| **XSched cases 1/3** | OSDI'25 | Production/opportunistic jobs (Pjob/Ojob); priorities between two BERTs in Triton | See direction 1 | Yes | Yes | No | See above |
| **Hummingbird** | arXiv 2601.04071 | High-priority LLM inference + low-priority inference/training; kernel splitting + bubble detection + memory offload | Intercepts the driver API | Not stated | Yes (Llama/Yi + Mistral/DeepSeekMoE/ResNet/GPT-2) | Yes | [arXiv](https://arxiv.org/abs/2601.04071) |
| **MuxServe** | ICML'24 | Spatial-temporal multiplexing of several LLMs by popularity; prefill/decode placed separately | Gives each vLLM process an SM share with MPS (from the paper; see related-work.md) | Yes (several models) | Yes (all LLMs), but no LC/BE distinction | Yes | [PMLR](https://proceedings.mlr.press/v235/duan24a.html) |
| **Aegaeon** (Alibaba/PKU) | SOSP'25 | Multi-model pooling with token-level model switching; up to 7 models per GPU; production 1,192→213 GPUs | Own engine | Manages several models itself | All LLMs; no LC/BE | Yes | [PDF](https://ennanzhai.github.io/pub/sosp25-aegaeon.pdf) |
| **Prism** | arXiv 2505.04021 | Several LLMs share GPUs; memory is allocated on demand across models; two-level scheduling with priorities; about 20 lines to integrate with vLLM/SGLang | Small engine changes | Yes | All LLMs | Yes | [arXiv](https://arxiv.org/abs/2505.04021) |

Related but not in the main table:
- Nova (arXiv 2509.21301): single-GPU VLM serving; points out that vision encoding blocks decode. It covers several stages within one engine, not across processes. [arXiv](https://arxiv.org/abs/2509.21301)
- arXiv 2512.17574: in multimodal inference, vision encoding and decode compete for the GPU; it does scheduling within the GPU, inside one system. [arXiv](https://arxiv.org/abs/2512.17574)
- LLMStation (ATC'25, "Resource Multiplexing in Tuning and Serving Large Language Models"): fine-tuning + serving on the same GPU. Name and content seen only in search snippets, **not verified**. [PDF](https://www.usenix.org/system/files/atc25-he-yongjun.pdf)
- OServe (arXiv 2602.12151, ICML'26): spatio-temporal orchestration for heterogeneous deployment; cluster-oriented, not single-GPU LC/BE. [arXiv](https://arxiv.org/abs/2602.12151)
- Llumnix (OSDI'24), ServerlessLLM (OSDI'24): cluster-level migration/cold start, not single-GPU co-location. [Llumnix](https://www.usenix.org/conference/osdi24/presentation/sun-biao), [ServerlessLLM](https://www.usenix.org/conference/osdi24/presentation/fu) (not re-verified this time)
- "Towards Multi-Model LLM Schedulers: Empirical Insights into Offloading and Preemption" (arXiv 2605.19593): measures offload/preemption costs when several LLMs share GPUs. [arXiv](https://arxiv.org/abs/2605.19593)

## 2.2 Differences and novelty assessment

**Assessment: partly done. "Cross-process LC/BE inference co-location" itself has been done; the combination "heterogeneous model pipeline (VLM + OCR) + chat LLM, single workstation GPU, zero engine changes, zero driver changes" has not been seen.**

- The claim that "online/offline mixing is mostly done inside a single engine" holds. ConServe, HyGen, Echo and BROS are all single-engine and same-model. ConServe states the same-model assumption directly.
- But "cross-process, different models, no engine changes" is not rare. Valve is already production-grade cross-process online/offline LLM co-location; Tally, LithOS, TGS, XSched and Hummingbird all do cross-process HP/BE. So we cannot call it "rare"; the claim must be narrower.
- Differences that hold up:
  1. **Heterogeneous load**: the offline side is a multi-stage VLM parsing + OCR pipeline, whose model types, kernel shapes and memory curves all differ from a chat LLM. Valve's offline loads are all LLM inference according to the paper; the BE side in Tally/LithOS is mainly training or similar DNNs.
  2. **Fully non-intrusive**: Valve needs 1 driver line + <20 framework lines; ConServe needs >5000 lines; LithOS needs MPS; Tally/Hummingbird/XSched intercept APIs. We rely only on public RM controls.
  3. **Single-GPU workstation under a power cap**: MPS recovers only 5–17% more, and without caps the decode-heavy engine starves. We have not seen the argument "the power cap makes spatial sharing gain little, so time-slice scheduling fits better" in the work above.
  4. **Direct comparison with CPU-side LC/BE literature** (Heracles / PARTIES / Caladan): Valve also mentions the backfill idea from the CPU world, but does not systematically apply those controller designs. This is only a difference in framing, not a hard contribution.

---

# Official NVIDIA mechanisms

- **r620 adds a global SCHEDULING_PRIORITY policy.** The 620.70.06 header `ctrl2080gpu.h` adds `NV2080_CTRL_GPU_COMPUTE_POLICY_SCHEDULING_PRIORITY`, with values DEFAULT/LOW/MEDIUM/HIGH; 610.43.02 has only TIMESLICE. nvidia-smi changelog: "Changes between nvidia-smi v620 Update and v615: Added new compute policy option '--set-scheduling-priority'". Both options say "Requires administrator privileges", and they apply to "the selected devices" (the whole GPU, not per process). The manual also says the policy is "applied by compute UMDs to their work at context creation". [nvidia-smi manual](https://docs.nvidia.com/deploy/nvidia-smi/index.html), [620.70.06 release notes](https://docs.nvidia.com/datacenter/tesla/tesla-release-notes-620-70-06/index.html), [header 620.70.06](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/620.70.06/src/common/sdk/nvidia/inc/ctrl/ctrl2080/ctrl2080gpu.h)
- **TSG controls**: `ctrla06c.h` defines GPFIFO_SCHEDULE (0xa06c0101), SET_TIMESLICE (0xa06c0103), PREEMPT (0xa06c0105, manual timeout capped at 1 s), SET_INTERLEAVE_LEVEL (0xa06c0107) and MAKE_REALTIME (0xa06c0110). For the privilege flag of each control, our earlier source check is authoritative; this time we only checked that these entries exist in the 610 nvoc export table. [ctrla06c.h](https://github.com/NVIDIA/open-gpu-kernel-modules/blob/main/src/common/sdk/nvidia/inc/ctrl/ctrla06c.h)
- **vGPU scheduler** (best effort / equal share / fixed share): lives in the host driver, needs administrator rights, and targets VMs, not processes. [docs](https://docs.nvidia.com/vgpu/latest/grid-vgpu-user-guide/changing-vgpu-scheduling-policy.html)
- **Kubernetes time-slicing (GPU Operator / device plugin)**: only lets several pods share one GPU, relying on the driver's default rotation; "equal share of GPU time", with no memory isolation and no priority. [docs](https://nvidia.github.io/cloud-native-docs/review/pr-529/gpu-operator/latest/gpu-sharing.html)
- **Run:ai GPU time-slicing**: two modes, Strict and Fair; it gives a workload the whole GPU exclusively for a period by "plan/lease" (default lease 250 ms, granularity 5%); no priority mode; the docs do not describe the underlying mechanism. [docs](https://run-ai-docs.nvidia.com/self-hosted/platform-management/runai-scheduler/resource-optimization/time-slicing)
- **KAI Scheduler** (the part of Run:ai that was open-sourced): gpu-fraction annotation; on the compute side, time-slicing (default) or sm-sharing (MPS); from v0.18, NvFractions with CUDA 13.4 enforces memory caps. The blog post (2026-10-27) does not say how compute is limited under time-slicing, and has no LC/BE priority. [blog](https://developer.nvidia.com/blog/memory-enforced-gpu-sharing-in-kubernetes-with-nvidia-cuda-13-4/)
- **HAMi-core**: LD_PRELOAD `libvgpu.so`; `CUDA_DEVICE_SM_LIMIT` caps SM utilization ("self-implemented time shard"), plus memory quotas; we found no priority preemption. [code](https://github.com/bougou/HAMi-core), [Cozystack docs](https://cozystack.io/docs/v1.6/kubernetes/gpu-sharing/)
- Summary: official and industry solutions are all **memory quotas + coarse compute shares**, or whole-GPU policies. None tunes TSGs dynamically per process by SLO. The 620 SCHEDULING_PRIORITY is the biggest overlap risk (see below).

# Spatial sharing under a power cap (secondary)

- **iGniter** (arXiv 2211.01713): with MPS co-located inference, latency rises, partly attributed to clock throttling from the power cap. This is the most direct existing evidence that "the power cap limits the gain from spatial sharing". [arXiv](https://arxiv.org/abs/2211.01713)
- **arXiv 2405.03838**: jointly tunes resource partitioning and chip power cap for jobs co-located on one GPU, using MIG. [arXiv](https://arxiv.org/abs/2405.03838)
- **POLCA** (Microsoft, arXiv 2308.12908): power oversubscription for LLM inference clusters, at the cluster level. Venue not verified. [arXiv](https://arxiv.org/abs/2308.12908)
- **DynamoLLM** (Microsoft, arXiv 2408.00741): energy/frequency/parallelism tuning for LLM inference clusters. Venue (HPCA 2025) **not verified**. [arXiv](https://arxiv.org/abs/2408.00741)
- **LithOS**: has built-in DVFS power saving.
- **We found no work** that analyzes "single-GPU multi-tenant LC/BE co-location + the ceiling of MPS gains under a power cap + time-slice scheduling" together.

---

# Work we must cite and compare against

Must compare (experimentally or qualitatively):
1. **XSched** (OSDI'25): the same TSG time-slice ioctl + LD_PRELOAD + daemon. We must state the differences clearly: no API interception, proportional shares, new driver/new hardware.
2. **Valve** (arXiv 2026): also pauses offline channels to protect an online LLM, and does it in production. We must state clearly: zero driver changes, zero framework changes, heterogeneous models, single-GPU workstation, power cap.
3. **GPreempt** (ATC'25): time slices for LC/BE, but with a driver change. Can serve as the "driver-change" baseline.
4. **MPS / MPS + caps**: we already have data; it is the spatial-sharing baseline.
5. **ConServe** (or HyGen): represents the "single engine, same model" route; use it to show why that route does not work for heterogeneous models.

Must cite:
- GCAPS (ECRTS'24) and its predecessor arXiv 2401.16529; Capodieci RTSS'18; Bakita & Anderson RTAS'24 (and RTAS'23 libsmctrl, not separately verified this time); TimeGraph, Gdev.
- Tally (ASPLOS'25), LithOS (SOSP'25), Orion (EuroSys'24), TGS (NSDI'23), REEF (OSDI'22), Paella (SOSP'23), Hummingbird (arXiv 2026).
- MuxServe (ICML'24), Aegaeon (SOSP'25), Prism (arXiv'25), HyGen, Echo, BROS.
- Gilman & Walls (arXiv'21), iGniter; on the CPU side Heracles / PARTIES / Caladan (not searched this time; cited from general knowledge, so check the sources again before citing).
- NVIDIA: nvidia-smi compute-policy (620), K8s time-slicing, Run:ai / KAI, HAMi, vGPU scheduler.

---

# Risks: possible overlaps

1. **XSched already covers the main mechanism of direction 1.** Reviewers will ask directly "how is this different from XSched's TSG-based Lv3?". If our daemon also only "drops the low-priority time slice to the minimum when high-priority work arrives", it duplicates XSched. The XSched repo is still actively updated (it added CUDA Graph + TSG Lv3 in 2026-06) and is likely to move further toward LLMs (vLLM integration is already on its TODO list).
2. **Valve already covers the main scenario of direction 2.** Cross-process online/offline LLM co-location, channel-level pausing and production deployment are all there. We must differentiate with "heterogeneous non-LLM offline pipeline + zero intrusion + single-GPU power cap". If the final version of Valve adds OCR/VLM-type offline loads, the difference shrinks further.
3. **SCHEDULING_PRIORITY and the relaxed interleave levels in NVIDIA's 620 driver.** If later drivers make compute policy actually take effect, or offer per-process priority, the need for "user-space control" drops. The paper should measure this as a baseline, not avoid it.
4. **cuXtra is closed source.** We cannot confirm whether XSched's TSG calls need no privilege, or which RM control they use. If it is exactly the same as ours, we have no priority on "no privilege needed" either. In writing, we can only say "XSched does not discuss privilege requirements".
5. **GPreempt's patch shows that cross-client control needs a driver change.** Our design relies on "each process controls only itself". This requires every inference process to load the shim; in some cases (containers, static linking, setuid) it may not load, and the paper must say so up front.
6. **Time-slice switch overhead.** The switch gap is 98–135 µs; GPreempt reports <40 µs preemption latency and Valve <1 ms. We need comparison data ready.
7. **Unverified points**: the BLESS paper; whether Orion is single-process; whether TGS/GPUlet need root; the venues of DynamoLLM and POLCA; LLMStation's content; nvdebug's writable interfaces. Each must be re-checked before citing.

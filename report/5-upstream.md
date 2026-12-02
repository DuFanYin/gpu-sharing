# 5. What went upstream

Several of the problems this work ran into were not specific to our setup: they were bugs or missing pieces in vLLM and vLLM-Omni that anyone sharing a card would hit. We reported those, and where we could, proposed a fix. This chapter lists each one with the experiment that found it, the problem, the proposed change, and the runs that show both. Every item was reproduced on upstream code before it was filed, and every run named here is in [`runs/`](../runs/).

## vLLM

### Waking from sleep level 2 serves garbage to queued requests

[vllm#65325](https://github.com/vllm-project/vllm/issues/65325) (issue), [vllm#65326](https://github.com/vllm-project/vllm/pull/65326) (fix)

**How it was found.** While measuring how quickly a parked engine comes back (chapter 1), we sent requests to an engine while it slept at level 2, which is what happens in practice when a request arrives for a parked model.

**The problem.** Requests that arrive while an engine sleeps wait in its queue, which is correct. But `/wake_up` without arguments resumes scheduling as soon as it returns, and after a level 2 sleep the weights have not been reloaded at that point. The queued requests therefore run on weights that are not there and return unrelated text, with HTTP 200 and no error. We reproduced this on upstream main (`9a519c058`). An earlier upstream report of garbage after level 2 sleep had been closed as a user error, on the assumption that the reload was missing; in our case the reload happens, and the problem is the window between the wake and the reload.

**The proposed change.** Requests queued during the sleep are ended with a retryable error (HTTP 503) instead of running before the weights are back, so a client can retry rather than receive wrong output.

**Evidence.** Waking in one call returned 10 of 10 queued requests wrong (`20261103-131035`); waking in steps returned 5 of 5 right (`20261103-131425`). Chapter 1 describes the safe stepwise wake.

### Tiers for idle models on one GPU

[A comment on vllm#60599](https://github.com/vllm-project/vllm/issues/60599#issuecomment-6597755505)

vllm#60599 asks how to run several models on one GPU, which is the question behind this whole report, and had only informal community answers. We added the measured tiers from chapter 1 (warm, cold and stopped, with what each holds and how fast it restores) and the traps we found: the level 2 wake above, `/sleep` aborting running requests by default, and the memory a sleeping engine still holds.

## vLLM-Omni

### Admission control for stages that cannot replay a preemption

[vllm-omni#10507](https://github.com/vllm-project/vllm-omni/issues/10507) (issue), [vllm-omni#10508](https://github.com/vllm-project/vllm-omni/pull/10508) (fix)

**How it was found.** Putting all three stages of Qwen3-Omni on one card (chapter 4), we lost requests under long spoken answers with every static memory split we tried.

**The problem.** When the Talker runs out of KV cache, vLLM preempts a request to make room. The Talker is declared as a stage that cannot replay a preempted request, so instead of being recomputed later, the request fails. In bursts of 48 and 64 requests, only 35 and 49 succeeded.

**The proposed change.** Stages that declare `recompute_preemption: fail` (14 stages across 11 pipelines) reserve room for the requests they are already running, the rest of each prompt plus its expected growth, and queue new requests that would not fit, instead of admitting them and preempting later. It reuses vLLM's existing `reserved_blocks`.

**Evidence.** With the change, 48/48 and 64/64 requests succeed with no preemptions, at the cost of queueing (`20261117-110947`, before3 and after3). The reproduction posted in the PR, run exactly as written, gives the same result (`20261117-121617`, `20261117-121620`), as does vLLM 0.34 with vllm-omni#11031 (`20261124-005617`, `20261124-005618`). Under normal load the change has no measurable cost (`20261126-231709` … `20261127-001750`), and a CPU microbenchmark measures the scheduler's cost with and without the reserve ([`reserve-sched-bench.sh`](../bench/scripts/reserve-sched-bench.sh)). Chapter 4 has the numbers.

### Code2Wav's CUDA graphs captured after loading

[vllm-omni#10593](https://github.com/vllm-project/vllm-omni/pull/10593)

**How it was found.** Code2Wav held far more memory than it used (chapter 4), and we traced where its CUDA-graph memory went, shape by shape.

**The problem.** Code2Wav captured its CUDA graphs inside `load_weights`, a phase during which vLLM limits the allocator's split size to 20 MB (`_scoped_allocator_max_split` in `GPUWorker.load_model`). Under that limit, the graphs' private memory pool opened a new segment for every shape it captured and never reused the blocks it freed, growing to 4090 MiB in 113 segments.

**The proposed change.** Capture the graphs after loading, outside the allocator limit.

**Evidence.** After startup, the Code2Wav process holds 3058 MiB instead of 5638, and 4954 instead of 6996 after 8 concurrent requests, at the same latency (`20261118-092043`, fix and main). The pool's growth shape by shape is in `20261118-014012`, and the allocator setting we found in the process in `20261118-014600`.

### Making `--parallel-stage-init` usable

[vllm-omni#10589](https://github.com/vllm-project/vllm-omni/issues/10589) (issue), [vllm-omni#10594](https://github.com/vllm-project/vllm-omni/pull/10594) (fix)

**How it was found.** Starting three stages one after another takes several minutes, so we tried vLLM-Omni's option for starting them in parallel, on one card.

**The problem.** `vllm serve` refused the option outright: it existed in the code but was never registered with the command-line parser. Once registered, it still could not work on one card, because stages measuring their available memory at the same time counted each other's memory as their own, and every parallel start failed (4 of 4).

**The proposed change.** Register the option, and when stages share a card, size each stage's KV cache from its own memory profile rather than from what is free on the card.

**Evidence.** The option is refused (`20261118-011742`); registering it alone fails 4 of 4 times (`20261118-091547`, `20261118-093240`). On vLLM 0.34 the final change starts the stages in parallel in 261 s and serves 8/8 and 32/32 requests (`20261119-004631`), against 296 s for upstream's serial start (`20261119-004633`). A follow-up issue, [vllm-omni#10676](https://github.com/vllm-project/vllm-omni/issues/10676), covers vLLM 0.34's expandable KV cache under parallel start.

## Not sent upstream

The four fixes in our Nixie fork (chapter 1, [`third_party/nixie/`](../third_party/nixie/)) have not been sent upstream: a global memory pool so that Nixie swaps out on a shared card, resuming an application when a migration cannot be made, forwarding signals from `nixie run`, and cleaning up the daemon's socket.

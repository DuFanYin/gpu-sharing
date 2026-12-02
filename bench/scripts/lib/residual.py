"""Break down what a sleeping vLLM engine still holds on the GPU.

Runs the engine in this process (VLLM_ENABLE_V1_MULTIPROCESSING=0) so torch's
allocator statistics describe the engine itself. Prints one line per stage.
"""
import gc
import os
import sys
import time

import pynvml
import torch

MIB = 1 << 20
pynvml.nvmlInit()
handle = pynvml.nvmlDeviceGetHandleByIndex(int(os.environ.get("CUDA_VISIBLE_DEVICES", "0").split(",")[0] or 0))


def process_mib() -> int:
    for p in pynvml.nvmlDeviceGetComputeRunningProcesses(handle):
        if p.pid == os.getpid():
            return p.usedGpuMemory // MIB
    return 0


def report(stage: str) -> None:
    torch.cuda.synchronize()
    used = process_mib()
    alloc = torch.cuda.memory_allocated() // MIB
    reserved = torch.cuda.memory_reserved() // MIB
    print(f"{stage}\tprocess={used}\ttorch_allocated={alloc}\ttorch_reserved={reserved}\toutside_torch={used - reserved}", flush=True)


torch.zeros(1, device="cuda")
report("bare_context")
a = torch.randn(1024, 1024, device="cuda")
(a @ a).sum().item()
del a
report("after_matmul")

from vllm import LLM, SamplingParams  # noqa: E402

llm = LLM(
    model=sys.argv[1],
    enable_sleep_mode=True,
    max_model_len=4096,
    kv_cache_memory_bytes=int(os.environ.get("KV", 2 << 30)),
    gpu_memory_utilization=float(os.environ.get("UTIL", "0.15")),
    enforce_eager=os.environ.get("EAGER") == "1",
)
greedy = SamplingParams(max_tokens=16, temperature=0)
print("output\t" + llm.generate(["The capital of France is"], greedy)[0].outputs[0].text.replace("\n", " "), flush=True)
report("awake")

level = int(os.environ.get("LEVEL", "1"))
llm.sleep(level=level)
time.sleep(1)
report(f"asleep_L{level}")
gc.collect()
torch.cuda.empty_cache()
report("asleep_after_empty_cache")

llm.wake_up()
if level == 2:
    llm.collective_rpc("reload_weights")
print("output\t" + llm.generate(["The capital of France is"], greedy)[0].outputs[0].text.replace("\n", " "), flush=True)
report("woken")

"""Builds Qwen3-Omni's Code2Wav alone (random weights, the real model's memory shapes) to see why the CUDA graphs' private pool is larger on the first capture than on a re-capture.
Each step sums torch.cuda.memory_snapshot() by pool: pool (0,0) is the main pool, the others are graph private pools.
Usage: python c2w_pool_probe.py <model dir> <variant>
Variants: as_is (enable_cudagraph as on main) | prewarm (run every shape eagerly once, empty_cache, then enable_cudagraph)
      | snake (as the serving process does: precompute_snake_caches, then enable_cudagraph) | snake_inf (plus torch.inference_mode)
      | maxsplit20 (enable_cudagraph under max_split_size_mb:20, as vLLM 0.33 GPUWorker.load_model does)
      | lowfree (hold GPU memory first, leaving about 9.4 GiB free, as when Code2Wav warms up in a shared-GPU service)
"""
import gc
import json
import sys
from types import SimpleNamespace as NS

import torch
from transformers import AutoConfig

from vllm_omni.model_executor.models.qwen3_omni.qwen3_omni_code2wav import Qwen3OmniMoeCode2Wav

GiB = 1 << 30


def pools(tag, **extra):
    agg = {}
    for s in torch.cuda.memory_snapshot():
        k = str(tuple(s.get("segment_pool_id", (0, 0))))
        a = agg.setdefault(k, {"segs": 0, "reserved_mib": 0.0, "alloc_mib": 0.0})
        a["segs"] += 1
        a["reserved_mib"] = round(a["reserved_mib"] + s["total_size"] / 2**20, 1)
        a["alloc_mib"] = round(a["alloc_mib"] + s["allocated_size"] / 2**20, 1)
    print(json.dumps({"step": tag, "reserved_gib": round(torch.cuda.memory_reserved() / GiB, 3),
                      "max_reserved_gib": round(torch.cuda.max_memory_reserved() / GiB, 3), "pools": agg, **extra}), flush=True)


model_dir, variant = sys.argv[1], sys.argv[2]
cfg = AutoConfig.from_pretrained(model_dir, trust_remote_code=True).code2wav_config
vcfg = NS(model_config=NS(hf_config=cfg, stage_connector_config={"extra": {}}))
dev = torch.device("cuda", 0)
torch.manual_seed(0)
with torch.device(dev):
    m = Qwen3OmniMoeCode2Wav(vllm_config=vcfg).to(torch.bfloat16).eval()
pools("loaded")
# Default deploy (qwen3_omni_moe.yaml): async_chunk, codec_chunk_frames 25, left 25, no multi-row batch
kw = dict(device=dev, codec_chunk_frames=25, codec_left_context_frames=25)
if variant == "lowfree":
    filler = torch.empty(torch.cuda.mem_get_info()[0] - int(9.4 * GiB), dtype=torch.uint8, device=dev)
    pools("after_filler", free_gib=round(torch.cuda.mem_get_info()[0] / GiB, 2))
if variant == "prewarm":
    sizes = [2, 4, 8, 16, 25, 32, 50, 64, 128, 256, 325]
    with torch.no_grad():
        for s in sizes:
            m(torch.zeros(1, cfg.num_quantizers, s, dtype=torch.long, device=dev))
    torch.cuda.synchronize(); torch.cuda.empty_cache()
    pools("after_eager_prewarm")
if variant.startswith("snake"):
    m.precompute_snake_caches()
    pools("after_snake_caches")
if variant == "snake_inf":
    with torch.inference_mode():
        m.enable_cudagraph(**kw)
elif variant == "maxsplit20":
    orig = torch._C._accelerator_getAllocatorSettings()
    torch._C._accelerator_setAllocatorSettings((orig.strip().rstrip(",") + ",max_split_size_mb:20").lstrip(","))
    try:
        m.enable_cudagraph(**kw)
    finally:
        torch._C._accelerator_setAllocatorSettings(orig)
else:
    m.enable_cudagraph(**kw)
w = m._cudagraph_wrapper
pools("after_enable_cudagraph", graphs=len(w.graphs))
torch.cuda.empty_cache()
pools("after_empty_cache")
# Does a replay of the first capture match eager (a 50-frame input lands in the 64 graph, padded)
codes = torch.randint(0, cfg.codebook_size, (1, cfg.num_quantizers, 50), device=dev)
with torch.no_grad():
    ref = m(codes)
    out = w.decode(codes)
print(json.dumps({"step": "first_capture", "replay_vs_eager_max_abs": float((out.float() - ref.float()).abs().max())}))
shapes = sorted(w.graphs)
w._warmed_up = False
for d in (w.graphs, w.static_inputs, w.static_outputs):
    d.clear()
gc.collect(); torch.cuda.synchronize(); torch.cuda.empty_cache()
pools("after_release")
for b, s in shapes:
    w._capture(b, s, dev, torch.long)
w._warmed_up = True
pools("after_recapture", graphs=len(w.graphs))
# Does a graph replay correctly after re-capture, and match eager
with torch.no_grad():
    out = w.decode(codes)
print(json.dumps({"step": "recapture", "replay_vs_eager_max_abs": float((out.float() - ref.float()).abs().max()), "shape": list(out.shape)}))

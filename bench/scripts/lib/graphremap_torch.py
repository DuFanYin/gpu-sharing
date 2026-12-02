"""E3b: with real torch CUDA graphs, can the graph pool be returned one graph at a time and then taken back?
Uses vLLM's CuMemAllocator: each graph is captured into its own MemPool with its own tag;
discard(tag) returns that graph pool's physical pages to the driver (VA kept), and wake_up([tag]) maps them again at the original address.
Checks: with only g_small returned, g_big replays as usual; after someone else borrows this memory and gives it back, g_small is restored in place and replays, with results matching eager.
Usage: python3 graphremap_torch.py <hidden> <rounds>"""
import json
import sys
import time

import torch
from vllm.device_allocator.cumem import CuMemAllocator, get_pluggable_allocator

hidden, rounds = int(sys.argv[1]), int(sys.argv[2])
torch.manual_seed(0)
dev = "cuda"
model = torch.nn.Sequential(
    torch.nn.Linear(hidden, 4 * hidden), torch.nn.GELU(), torch.nn.Linear(4 * hidden, hidden)
).to(dev, torch.float16).eval()
alloc = CuMemAllocator.get_instance()
GiB = 1 << 30


def free_gib():
    return torch.cuda.mem_get_info()[0] / GiB


def capture(tag, batch):
    a = get_pluggable_allocator(alloc.python_malloc_callback, alloc.python_free_callback)
    pool = torch.cuda.memory.MemPool(a._allocator)
    alloc.allocator_and_pools[tag] = [(pool, a)]
    x = torch.randn(batch, hidden, device=dev, dtype=torch.float16)
    g = torch.cuda.CUDAGraph()
    old = alloc.current_tag
    alloc.current_tag = tag
    with torch.inference_mode():
        for _ in range(2):  # warmup on side stream
            model(x)
        torch.cuda.synchronize()
        with torch.cuda.graph(g, pool=pool.id):
            y = model(x)
    alloc.current_tag = old
    return g, x, y


def check(g, x, y):
    x.copy_(torch.randn_like(x))
    g.replay()
    torch.cuda.synchronize()
    with torch.inference_mode():
        ref = model(x)
    return (y.float() - ref.float()).abs().max().item()


f0 = free_gib()
g_small, xs, ys = capture("g_small", 2048)
f1 = free_gib()
g_big, xb, yb = capture("g_big", 8192)
f2 = free_gib()
pool_small = sum(d.handle[1] for d in alloc.pointer_to_data.values() if d.tag == "g_small") / GiB
pool_big = sum(d.handle[1] for d in alloc.pointer_to_data.values() if d.tag == "g_big") / GiB
print(json.dumps({"event": "captured", "pool_small_gib": round(pool_small, 3), "pool_big_gib": round(pool_big, 3),
                  "free_drop_small": round(f0 - f1, 3), "free_drop_big": round(f1 - f2, 3),
                  "err_small": check(g_small, xs, ys), "err_big": check(g_big, xb, yb)}), flush=True)

stats = []
worst = 0.0
for r in range(rounds):
    fa = free_gib()
    t0 = time.perf_counter()
    alloc.discard("g_small")
    t1 = time.perf_counter()
    fb = free_gib()
    # someone else borrows the memory just returned, then gives it back
    borrow = torch.empty(int(pool_small * GiB * 0.9), dtype=torch.uint8, device=dev)
    borrow.fill_(0xAB)
    torch.cuda.synchronize()
    del borrow
    torch.cuda.empty_cache()
    e_big = check(g_big, xb, yb)  # the untouched graph works as usual
    t2 = time.perf_counter()
    alloc.wake_up(["g_small"])
    torch.cuda.synchronize()
    t3 = time.perf_counter()
    e_small = check(g_small, xs, ys)
    worst = max(worst, e_small, e_big)
    stats.append((t1 - t0, t3 - t2, fb - fa))
discard_ms = sorted(s[0] for s in stats)[len(stats) // 2] * 1e3
wake_ms = sorted(s[1] for s in stats)[len(stats) // 2] * 1e3
freed = sorted(s[2] for s in stats)[len(stats) // 2]
print(json.dumps({"event": "rounds", "hidden": hidden, "rounds": rounds, "worst_err": worst,
                  "discard_ms": round(discard_ms, 2), "wake_ms": round(wake_ms, 2), "freed_gib": round(freed, 3),
                  "pool_small_gib": round(pool_small, 3)}), flush=True)

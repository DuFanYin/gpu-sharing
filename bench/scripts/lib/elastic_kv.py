"""E4: shrink / grow vLLM's KV pool at run time (prototype, monkeypatch only, vLLM unchanged).

Builds on vLLM's expandable KV (vllm#56492: VA reserved once, physical pages committed by prefix). Adds three things:
1. physical pages are committed in fixed-size chunks (CHUNK), so the tail can go back to the driver chunk by chunk (the original maps one contiguous range as a single handle and cannot release part of it);
2. drain-style shrink: once a shrink to N blocks starts, free high-numbered (>=N) blocks are taken out of the free queue at once, and high-numbered blocks in use are not put back when their request finishes and releases them;
   once the tail is all free, unmap the physical pages in one go and truncate the BlockPool. No data is moved and no request is preempted;
3. grow: commit again inside the original VA and append blocks to the BlockPool (only up to the capacity at startup, which the existing views already cover).

Experiments (all greedy):
  A. reference outputs for one batch of requests; shrink to the KEEP fraction and run the same batch; grow back and run it again; outputs are identical token by token. Record the shrink / grow time and the memory returned to the driver.
  B. shrink while running: start shrinking halfway through a batch of long requests, record how many steps / how long the drain takes, and compare outputs token by token with a reference run without shrinking.
Usage (in the vLLM nightly image, one GPU): python3 elastic_kv.py <model> <gpu_util> <chunk_mib> <keep_frac>
"""
import json
import os
import sys
import time

os.environ.setdefault("VLLM_ENABLE_V1_MULTIPROCESSING", "0")  # engine in this process, so we can reach the scheduler / runner directly

import torch
from vllm.utils import extensible_tensor as et

MODEL, UTIL, CHUNK_MIB, KEEP = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
CHUNK = CHUNK_MIB << 20
GiB = 1 << 30

# ---- 1. Commit physical pages in CHUNK units ----
_orig_map = et._VirtualBuffer._map_chunk_at


def _chunked_map(self, offset, size):
    if CHUNK <= 0:
        return _orig_map(self, offset, size)
    o, end = offset, offset + size
    while o < end:
        nxt = min(end, (o // CHUNK + 1) * CHUNK)  # split into chunks aligned to CHUNK
        _orig_map(self, o, nxt - o)
        o = nxt


et._VirtualBuffer._map_chunk_at = _chunked_map

from vllm import LLM, SamplingParams  # noqa: E402


def release_tail(buf, seg_start, keep_bytes, seg_end):
    """Unmap and release the physical chunks that lie fully inside [seg_start + keep rounded up to a chunk, seg_end); return the bytes released."""
    # chunks are aligned to CHUNK by absolute VA offset, so release starts at "segment start + kept amount" rounded up to a CHUNK boundary
    cut = -(-(seg_start + keep_bytes) // CHUNK) * CHUNK if CHUNK > 0 else seg_start + keep_bytes
    drv = buf._driver
    keep, freed = [], 0
    torch.cuda.synchronize()
    for h, off, sz in buf._handles:
        if off >= cut and off + sz <= seg_end:
            drv.unmap(buf.base_ptr + off, sz)
            drv.release(h)
            g = buf.granularity
            buf._mapped_granules.difference_update(range(off // g, (off + sz) // g))
            freed += sz
        else:
            keep.append((h, off, sz))
    buf._handles = keep
    return freed


class ElasticKV:
    def __init__(self, llm):
        core = llm.llm_engine.engine_core.engine_core
        self.sched = core.scheduler
        self.pool = self.sched.kv_cache_manager.block_pool
        ex = core.model_executor
        worker = getattr(ex, "driver_worker", None)
        worker = getattr(worker, "worker", worker)
        self.runner = worker.model_runner
        self.kv = self.runner.extensible_kv_cache
        assert self.kv is not None, "needs vLLM's expandable KV (V2 runner, CUDA)"
        self.capacity = self.pool.num_gpu_blocks
        self.target = None
        self.preempted = set()
        orig_preempt = self.sched._preempt_request

        def _preempt(request, *a, **k):  # record requests that were preempted
            self.preempted.add(request.request_id)
            return orig_preempt(request, *a, **k)

        self.sched._preempt_request = _preempt
        self._orig_free = self.pool.free_blocks
        self.pool.free_blocks = self._free_blocks  # per-instance patch

    # --- shrink ---
    def _detach(self, b):
        """Take one free high-numbered block out of the free queue and clear its prefix cache entry."""
        if b.block_hash is not None:
            self.pool._maybe_evict_cached_block(b)
        if b.prev_free_block is not None:
            self.pool.free_block_queue.remove(b)

    def _free_blocks(self, ordered_blocks, evict_first=False):
        blocks = list(ordered_blocks)
        self._orig_free(blocks, evict_first)
        if self.target is not None:
            for b in blocks:
                if b.block_id >= self.target and b.ref_cnt == 0 and not b.is_null:
                    self._detach(b)

    def begin_shrink(self, n):
        self.target = n
        for b in self.pool.blocks[n:]:
            if b.ref_cnt == 0:
                self._detach(b)

    def pending(self):
        return sum(1 for b in self.pool.blocks[self.target:] if b.ref_cnt > 0)

    def finish_shrink(self):
        assert self.pending() == 0
        n = self.target
        t0 = time.perf_counter()
        f0 = torch.cuda.mem_get_info()[0]
        buf = self.kv.buffer
        freed = 0
        for s, (off, cap, stride) in enumerate(
            zip(buf.segment_offsets, buf.segment_capacities, self.kv.segment_strides)
        ):
            keep = n * stride
            freed += release_tail(buf._buffer, off, keep, off + cap)
            buf._committed[s] = min(buf._committed[s], keep)
        self.kv.num_committed_blocks = n
        del self.pool.blocks[n:]
        self.pool.num_gpu_blocks = n
        dt = time.perf_counter() - t0
        f1 = torch.cuda.mem_get_info()[0]
        self.target = None
        return {"unmap_ms": round(dt * 1e3, 2), "released_gib": round(freed / GiB, 3),
                "driver_free_gain_gib": round((f1 - f0) / GiB, 3)}

    # --- grow (up to the capacity at startup) ---
    def grow(self, n):
        from vllm.v1.core.kv_cache_utils import KVCacheBlock

        assert n <= self.capacity
        t0 = time.perf_counter()
        f0 = torch.cuda.mem_get_info()[0]
        self.kv.commit(n)  # the existing growth path: maps only the missing granules, zeroes new blocks
        torch.cuda.synchronize()
        old = self.pool.num_gpu_blocks
        new = [KVCacheBlock(i, pool=self.pool._weak_self) for i in range(old, n)]
        self.pool.blocks.extend(new)
        self.pool.free_block_queue.append_n(new)
        self.pool.num_gpu_blocks = n
        dt = time.perf_counter() - t0
        return {"commit_ms": round(dt * 1e3, 2), "driver_free_drop_gib": round((f0 - torch.cuda.mem_get_info()[0]) / GiB, 3)}


def prompts(k, words):
    base = "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, gulls low. "
    return [f"Log {i}. " + base * words + "Write a long continuation of the log." for i in range(k)]


def run_batch(llm, ps, max_tokens):
    sp = SamplingParams(temperature=0, max_tokens=max_tokens, ignore_eos=True)
    return [o.outputs[0].token_ids for o in llm.generate(ps, sp, use_tqdm=False)]


def main():
    llm = LLM(model=MODEL, gpu_memory_utilization=UTIL, max_model_len=8192, enable_prefix_caching=True, seed=0)
    ek = ElasticKV(llm)
    cap = ek.capacity
    phys0 = ek.kv.physical_bytes
    print(json.dumps({"event": "start", "blocks": cap, "kv_physical_gib": round(phys0 / GiB, 3),
                      "handles": len(ek.kv.buffer._buffer._handles), "chunk_mib": CHUNK_MIB}), flush=True)

    # A. static: reference -> shrink -> same batch -> grow -> same batch
    ps = prompts(32, 60)
    ref = run_batch(llm, ps, 128)
    n = max(64, int(cap * KEEP))
    ek.begin_shrink(n)
    print(json.dumps({"event": "A_shrink_begin", "target_blocks": n, "pending": ek.pending()}), flush=True)
    r = ek.finish_shrink()
    print(json.dumps({"event": "A_shrunk", **r, "kv_physical_gib": round(ek.kv.physical_bytes / GiB, 3)}), flush=True)
    out = run_batch(llm, ps, 128)
    same_small = sum(a == b for a, b in zip(ref, out))
    g = ek.grow(cap)
    out2 = run_batch(llm, ps, 128)
    same_big = sum(a == b for a, b in zip(ref, out2))
    print(json.dumps({"event": "A_regrown", **g, "same_after_shrink": f"{same_small}/{len(ps)}",
                      "same_after_grow": f"{same_big}/{len(ps)}"}), flush=True)

    # B. shrink while running: a batch of long requests, start shrinking halfway
    nb = int(os.environ.get("B_REQS", "24"))
    ps2 = prompts(nb, 80)
    ref2 = run_batch(llm, ps2, 384)
    engine = llm.llm_engine
    sp = SamplingParams(temperature=0, max_tokens=384, ignore_eos=True)
    for i, p in enumerate(ps2):
        engine.add_request(f"b{i}", p, sp)
    outs, step, began, drained_at, t_begin = {}, 0, False, None, None
    n2 = max(64, int(cap * float(os.environ.get("B_KEEP", KEEP))))
    ek.preempted.clear()
    while engine.has_unfinished_requests():
        for o in engine.step():
            if o.finished:
                outs[o.request_id] = o.outputs[0].token_ids
        step += 1
        if step == 150 and not began:
            ek.begin_shrink(n2)
            began, t_begin = True, time.perf_counter()
            print(json.dumps({"event": "B_shrink_begin", "step": step, "target_blocks": n2,
                              "pending": ek.pending()}), flush=True)
        if began and drained_at is None and ek.pending() == 0:
            drained_at = step
            r = ek.finish_shrink()
            print(json.dumps({"event": "B_shrunk", "drain_steps": drained_at - 150,
                              "drain_s": round(time.perf_counter() - t_begin, 2), **r,
                              "still_running": len(ps2) - len(outs)}), flush=True)
    same = sum(outs.get(f"b{i}") == ref2[i] for i in range(len(ps2)))
    diff = [i for i in range(len(ps2)) if outs.get(f"b{i}") != ref2[i]]
    pre = sorted(int(r[1:]) for r in ek.preempted if r.startswith("b"))
    print(json.dumps({"event": "B_done", "steps": step, "same_as_reference": f"{same}/{len(ps2)}",
                      "differ": diff, "preempted": pre,
                      "kv_physical_gib": round(ek.kv.physical_bytes / GiB, 3)}), flush=True)


if __name__ == "__main__":
    main()

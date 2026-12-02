"""E5: lend and return KV memory on demand between several stages on the same GPU (vLLM 0.33 / vLLM-Omni prototype, monkeypatch only).

One controller thread runs in each stage process (EngineCore) that has a KV cache:
- the KV buffer is replaced by a VMM-backed buffer committed in CHUNK units (vmm_kv.py), so chunks can go back to the driver and later be mapped again in place;
- it shares one lock with the engine main loop (every engine step and every client request runs under the lock); the controller changes the BlockPool and the mappings only under the lock;
- stages exchange state through $ELASTIC_DIR/ledger/<stage>.json (written once per TICK);
- policy:
  * own KV usage > HI and below the capacity limit -> want to grow by STEP; if the GPU has enough free memory (keeping RESERVE), grow at once, otherwise post a demand;
  * another stage has a demand and own usage < LO -> drain-style shrink (same as E4: free high-numbered blocks are detached at once, blocks in use wait until released), unmap once drained;
    also give memory back (return it) when this stage is above its base (borrowed memory) and the asking stage is below its own base;
  * stages listed in ELASTIC_BASE first allocate at full capacity and shrink to their base right after init (capacity = the most they can borrow).
Environment variables:
  ELASTIC_DIR (required), ELASTIC_MODE (elastic | trace; trace only records and never lends or returns), ELASTIC_CHUNK_MIB (default 8),
  ELASTIC_BASE (e.g. "talker=7.4", GiB; shrink to this size after startup), ELASTIC_HI (0.85), ELASTIC_LO (0.30),
  ELASTIC_STEP_GIB (1.0), ELASTIC_RESERVE_GIB (0.75: margin on top of the activation reserve),
  ELASTIC_ACT (per-stage reserve for activation growth, e.g. "thinker=4.5,talker=1.5,code2wav=2" GiB; stages not listed use ELASTIC_ACT_DEFAULT_GIB=1), ELASTIC_FLOOR_FRAC (0.1), ELASTIC_TICK_MS (50),
  ELASTIC_PRIORITY (e.g. "talker,thinker": when an earlier stage wants memory, a later stage that is above its base drains back to its base even when busy),
  ELASTIC_ADMIT (e.g. "talker": these stages admit a new request only when the free blocks can hold "the remaining growth of all running requests + the new request";
  otherwise the request queues, instead of relying on preemption; independent of ELASTIC_MODE, so static baselines can use it too), ELASTIC_ADMIT_GROWTH (2500 tokens, initial estimate of growth),
  ELASTIC_GRAPH_RECAPTURE_AT_START (=1: stages with no KV drop their CUDA graphs after startup and capture them once more, which clears the cache left by warmup; works in any MODE),
  ELASTIC_GRAPH_IDLE_S (5: when a stage with no KV, such as Code2Wav, has been idle this long and someone is waiting for memory, it drops its own CUDA graphs and returns the private pool;
  it captures them again when an upstream stage (such as talker) has running requests or when it gets busy itself, and runs eager in between; 0 = off),
  ELASTIC_SQUEEZE_MAX_S (10: when a higher-priority stage takes memory back, also hold back this stage's free blocks below the target, so vLLM preempts
  this stage's newest requests along its normal path (only for stages that can replay, such as thinker) and the borrowed high-numbered blocks drain within a few steps; after this long without draining, just wait),
  ELASTIC_RETURN_S (2: a stage above its base shrinks back to its base after being idle this long),
  ELASTIC_TRIM_MIB (default 0 = off; >0: under pressure (free GPU memory < RESERVE, or another stage has a posted demand), return idle torch cache above this amount;
  stages with no KV (such as Code2Wav) also run this agent), ELASTIC_LAZY (default 1: at startup the KV buffer reserves only VA, and once vLLM has sliced its views only the base size is committed; 0 = commit everything first, then shrink)
"""
import json
import math
import os
import threading
import time

GiB = 1 << 30
_DIR = os.environ.get("ELASTIC_DIR")
MODE = os.environ.get("ELASTIC_MODE", "elastic")
CHUNK = int(os.environ.get("ELASTIC_CHUNK_MIB", "8")) << 20
HI = float(os.environ.get("ELASTIC_HI", "0.85"))
LO = float(os.environ.get("ELASTIC_LO", "0.30"))
STEP = float(os.environ.get("ELASTIC_STEP_GIB", "1.0")) * GiB
RESERVE = float(os.environ.get("ELASTIC_RESERVE_GIB", "0.75")) * GiB  # margin kept on top of the activation reserve
ACT = {kv.split("=")[0]: float(kv.split("=")[1]) * GiB for kv in os.environ.get("ELASTIC_ACT", "").split(",") if "=" in kv}
ACT_DEFAULT = float(os.environ.get("ELASTIC_ACT_DEFAULT_GIB", "1.0")) * GiB
FLOOR_FRAC = float(os.environ.get("ELASTIC_FLOOR_FRAC", "0.1"))
TICK = float(os.environ.get("ELASTIC_TICK_MS", "50")) / 1000
PRIORITY = [x for x in os.environ.get("ELASTIC_PRIORITY", "").split(",") if x]  # earlier = higher priority (e.g. talker: fails if preempted)
ADMIT = [x for x in os.environ.get("ELASTIC_ADMIT", "").split(",") if x]  # stages under admission control (those that fail if preempted, such as talker)
ADMIT_GROWTH = int(os.environ.get("ELASTIC_ADMIT_GROWTH", "2500"))  # expected token growth of a request after admission (initial value; measured values take over later)
ADMIT_HALF_S = float(os.environ.get("ELASTIC_ADMIT_HALF_S", "1800"))  # half-life for decaying the measured max growth (so short requests do not wash it out when workload types mix)
GRAPH_IDLE_S = float(os.environ.get("ELASTIC_GRAPH_IDLE_S", "5"))  # a stage with no KV drops its CUDA graphs after being idle this long while someone waits for memory (0 = off)
SQUEEZE_MAX_S = float(os.environ.get("ELASTIC_SQUEEZE_MAX_S", "10"))  # longest time to "squeeze" this stage during a priority reclaim
RETURN_S = float(os.environ.get("ELASTIC_RETURN_S", "2"))  # borrowed memory goes back (shrink to base) after being idle this long
TRIM_MIN = int(os.environ.get("ELASTIC_TRIM_MIB", "0")) << 20  # 0 = no cache trimming under pressure (once activations are in the ledger, trimming the cache is pointless)  # under pressure, empty_cache when the allocator cache holds more than this idle
LAZY = os.environ.get("ELASTIC_LAZY", "1") == "1"  # reserve only VA at startup, commit only the base size
BASE = {kv.split("=")[0]: float(kv.split("=")[1]) for kv in os.environ.get("ELASTIC_BASE", "").split(",") if "=" in kv}

LOCK = threading.RLock()  # shared by the engine main loop and the controller
_CTRL = []  # this process's controller (has maybe_run()); when busy, the engine main thread calls it before each step; when idle, a background thread calls it
_BUF = []  # VMM KV buffers this process has allocated (the last one is in use)


# ---------------------------------------------------------------- 1. Replace the KV buffer with VMM
def kv_layout(views, base_ptr, cap):
    """Each (view, combination of outer indices) -> (byte offset of the segment start from the buffer base, kernel blocks per block k, kernel block stride bs)."""
    seen, out = set(), []
    for v in views:
        key = (v.data_ptr(), tuple(v.shape), tuple(v.stride()))
        if key in seen:
            continue
        seen.add(key)
        if v.dim() == 1:
            raise ValueError("the whole buffer was handed straight to some layers (no per-layer views); not supported")
        d = next(i for i, x in enumerate(v.shape) if x >= cap and x % cap == 0)
        k = v.shape[d] // cap
        esz = v.element_size()
        bs = v.stride(d) * esz
        offs = [v.data_ptr() - base_ptr]
        for i in range(d):
            offs = [o + j * v.stride(i) * esz for o in offs for j in range(v.shape[i])]
        out += [(o, k, bs) for o in offs]
    return out


def chunks_for(layout, n, chunk):
    """Physical chunk indices needed by blocks [0, n)."""
    need = set()
    for off, k, bs in layout:
        s, e = off, off + n * k * bs
        if e > s:
            need.update(range(s // chunk, (e - 1) // chunk + 1))
    return need


def _stage_from_config():
    try:
        from vllm.config import get_current_vllm_config

        st = getattr(get_current_vllm_config().model_config, "model_stage", None)
        if st:
            return st
    except Exception:
        pass
    title = open("/proc/self/cmdline", "rb").read().split(b"\0")[0].decode(errors="replace")
    return title.split("::")[-1]


class _TorchProxy:
    """allocate_kv_cache uses torch.zeros(size, dtype=int8, device=...) only to allocate the one large buffer; every other attribute passes through to torch."""

    def __init__(self, torch):
        self._t = torch

    def __getattr__(self, k):
        return getattr(self._t, k)

    def zeros(self, *a, **k):
        t = self._t
        size = a[0] if a else k.get("size")
        dev = t.device(k.get("device", "cuda"))
        if k.get("dtype") is t.int8 and isinstance(size, int) and dev.type == "cuda" and size >= (64 << 20):
            from vmm_kv import VMMBuffer

            idx = dev.index if dev.index is not None else t.cuda.current_device()
            b = VMMBuffer(size, idx, CHUNK)
            x = b.tensor()
            if not LAZY:
                b.map_chunks(range(b.size // b.chunk))
                x.zero_()
            _BUF.append(b)
            _log({"event": "vmm_alloc", "gib": round(size / GiB, 3), "chunks": len(b.handles), "chunk_mib": b.chunk >> 20, "lazy": LAZY})
            return x
        return t.zeros(*a, **k)


def patch_worker_utils(m):
    orig = m.allocate_kv_cache
    real = m.torch

    def allocate_kv_cache(*a, **k):
        m.torch = _TorchProxy(real)
        n0 = len(_BUF)
        try:
            caches = orig(*a, **k)
        finally:
            m.torch = real
        if LAZY and len(_BUF) > n0:
            b = _BUF[-1]
            cfg = a[0] if a else k["kv_cache_config"]
            cap = cfg.num_blocks
            try:
                lay = kv_layout([v for v in caches.values() if v.is_cuda], b.base, cap)
                bpb = sum(kk * bs for _o, kk, bs in lay)
                name = _stage_from_config()
                n = min(cap, max(64, int(BASE[name] * GiB / bpb))) if name in BASE else cap
            except Exception as e:  # layout not understood: commit everything, falling back to the original behavior
                _log({"event": "lazy_fallback", "error": repr(e)})
                name, n, lay = "?", None, None
            need = range(b.size // b.chunk) if lay is None else chunks_for(lay, n, b.chunk)
            new = b.map_chunks(need)
            b.map_alias(range(b.size // b.chunk))  # map the filler page into the remaining slots (warmup may touch blocks beyond the base)
            x = b.tensor()
            for i in new:
                x[i * b.chunk: min((i + 1) * b.chunk, b.nbytes)].zero_()
            real.cuda.synchronize(b.dev)
            _log({"event": "lazy_commit", "stage": name, "cap": cap, "blocks": n, "committed_gib": round(b.mapped_bytes / GiB, 3), "aliased": len(b.aliased),
                  "reserved_gib": round(b.size / GiB, 3)})
        return caches

    m.allocate_kv_cache = allocate_kv_cache


# ---------------------------------------------------------------- 2. Engine hooks
def patch_engine_core(m):
    EC, ECP = m.EngineCore, m.EngineCoreProc
    init0 = EC.__init__

    def __init__(self, *a, **k):
        init0(self, *a, **k)
        try:
            _start(self)
        except Exception as e:  # prototype: on error only log it, do not affect serving
            _log({"event": "start_failed", "error": repr(e)})

    EC.__init__ = __init__
    for name in ("_process_engine_step", "_handle_client_request"):
        f = getattr(ECP, name)

        def locked(self, *a, _f=f, _n=name, **k):
            with LOCK:
                if _n == "_process_engine_step" and _CTRL:
                    _CTRL[0].maybe_run()
                return _f(self, *a, **k)

        setattr(ECP, name, locked)


# ---------------------------------------------------------------- 3. Controller
_files = {}


def _log(rec):
    if not _DIR:
        return
    name = _STAGE[0] if _STAGE else "proc"
    f = _files.get(name)
    if f is None:
        f = _files[name] = open(os.path.join(_DIR, f"{name}-{os.getpid()}.jsonl"), "a", buffering=1)
    rec = {"t": round(time.time(), 3), **rec}
    f.write(json.dumps(rec) + "\n")


_STAGE = []


def _stage_name(core):
    st = getattr(core.vllm_config.model_config, "model_stage", None)
    title = open("/proc/self/cmdline", "rb").read().split(b"\0")[0].decode(errors="replace")
    return st or title.split("::")[-1]


def _runner(core):
    ex = core.model_executor
    w = getattr(ex, "driver_worker", None)
    w = getattr(w, "worker", w)
    return w.model_runner


def _ledger_dir():
    d = os.path.join(_DIR, "ledger")
    os.makedirs(d, exist_ok=True)
    return d


def _others(name):
    d, out = _ledger_dir(), []
    for f in os.listdir(d):
        if f == f"{name}.json" or not f.endswith(".json"):
            continue
        try:
            s = json.load(open(os.path.join(d, f)))
        except Exception:
            continue
        if time.time() - s["t"] < 2:
            out.append(s)
    return out


def _publish(name, st):
    d = _ledger_dir()
    tmp = os.path.join(d, f".{name}.tmp")
    json.dump(st, open(tmp, "w"))
    os.replace(tmp, os.path.join(d, f"{name}.json"))


_TRIM = [0.0]


class _Act:
    """Reserve for this process's torch memory (activations, cache, graph pools): usage after startup + activation growth, raised when a higher peak shows up at run time.
    act_room = reserve - current reserved, i.e. how much this process may still grow; other stages must leave this free when they grow KV."""

    def __init__(self, torch, dev, name):
        self.torch, self.dev = torch, dev
        self.start = torch.cuda.memory_reserved(dev)
        self.hwm = self.start + ACT.get(name, ACT_DEFAULT)

    def room(self):
        r = self.torch.cuda.memory_reserved(self.dev)
        self.hwm = max(self.hwm, r)
        return self.hwm - r


def need_free(own_room, others):
    """Free memory the GPU must keep before KV grows: how much the activations of all stages may still grow + margin."""
    if not ACT and ACT_DEFAULT <= 0:  # no per-stage activation reserve: keep only the margin (only memory freed by trimming the cache is really available)
        return RESERVE
    return own_room + sum(o.get("act_room", 0) for o in others) + RESERVE


def maybe_trim(torch, dev, others):
    """Under pressure, return idle memory in the torch caching allocator to the driver (called under the engine lock, when no forward is running)."""
    if MODE != "elastic" or TRIM_MIN <= 0:
        return
    free = torch.cuda.mem_get_info(dev)[0]
    if not any(o.get("demand", 0) > 0 for o in others):  # only when another stage really needs it
        return
    r, a = torch.cuda.memory_reserved(dev), torch.cuda.memory_allocated(dev)
    if r - a < TRIM_MIN or time.time() - _TRIM[0] < 5.0:  # right after a trim the memory has to be allocated again; trimming too often stalls the engine (measured 0.3–0.7 s each time)
        return
    t0 = time.perf_counter()
    torch.cuda.empty_cache()
    r2 = torch.cuda.memory_reserved(dev)
    _TRIM[0] = time.time()
    _log({"event": "trim", "freed_gib": round((r - r2) / GiB, 3), "reserved_gib": round(r2 / GiB, 3), "allocated_gib": round(a / GiB, 3),
          "free_before_gib": round(free / GiB, 3), "ms": round((time.perf_counter() - t0) * 1e3, 1)})


class Elastic:
    def __init__(self, core):
        import torch

        self.torch = torch
        self.sched = core.scheduler
        self.pool = self.sched.kv_cache_manager.block_pool
        self.runner = _runner(core)
        self.buf = _BUF[-1]
        self.cap = len(self.pool.blocks)
        self.dev = self.buf.dev
        self.views = self._views()
        self.bpb = sum(k * bs for _off, k, bs in self.views)  # bytes per block (all layers)
        self.base = self.cap
        if self.name in BASE:
            self.base = min(self.cap, max(64, int(BASE[self.name] * GiB / self.bpb)))
        self.floor = max(64, int(self.base * FLOOR_FRAC))
        self.target = None
        self.detached = set()
        self.demand = 0
        self.preempted = 0
        self.shrink_t0 = None
        self.idle_since = None
        self.squeezed, self.squeezing, self.shrink_reason = [], False, None
        self.ticks = 0
        self.act = _Act(self.torch, self.dev, self.name)
        self.adm = Admission(self.sched) if self.name in ADMIT else None
        self._patch_pool()
        orig_pre = self.sched._preempt_request

        def _pre(*a, **k):
            self.preempted += 1
            return orig_pre(*a, **k)

        self.sched._preempt_request = _pre

    @property
    def name(self):
        return _STAGE[0]

    def _views(self):
        return kv_layout(self.runner.kv_caches, self.buf.base, self.cap)

    def _chunks_for(self, n):
        return chunks_for(self.views, n, self.buf.chunk)

    def releasable(self, n):
        return len(set(self.buf.handles) - self._chunks_for(n)) * self.buf.chunk

    # ---- BlockPool
    def _patch_pool(self):
        pool = self.pool
        for name in ("free_blocks", "unpin_blocks"):
            f = getattr(pool, name)

            def wrapped(blocks, *a, _f=f, **k):
                blocks = list(blocks)
                r = _f(blocks, *a, **k)
                q = self.pool.free_block_queue
                for b in blocks:
                    if b.ref_cnt != 0 or b.is_null or b.block_id in self.detached:
                        continue
                    if self.target is not None and b.block_id >= self.target:
                        self._detach(b)
                    elif self.squeezing and b.prev_free_block is not None or (self.squeezing and b.next_free_block is not None):
                        q.remove(b)  # while squeezing, also hold back blocks freed below the target
                        self.squeezed.append(b)
                    elif b.block_id >= self.base and (b.prev_free_block is not None or b.next_free_block is not None):
                        q.remove(b)  # put borrowed blocks last in the queue, so they are easy to return
                        q.append(b)
                return r

            setattr(pool, name, wrapped)

    def _detach(self, b):
        if b.block_id in self.detached:
            return
        if b.block_hash is not None:
            self.pool._maybe_evict_cached_block(b)
        if b.prev_free_block is not None or b.next_free_block is not None:
            self.pool.free_block_queue.remove(b)
        self.detached.add(b.block_id)

    def n(self):
        return len(self.pool.blocks)

    def used(self):
        return self.n() - 1 - self.pool.get_num_free_blocks() - len(self.detached) - len(self.squeezed)

    def pending(self):
        return sum(1 for b in self.pool.blocks[self.target:] if b.ref_cnt > 0)

    def begin_shrink(self, n, reason="lend", squeeze=False):
        self.target = n
        self.shrink_reason = reason
        self.shrink_t0 = time.perf_counter()
        for b in self.pool.blocks[n:]:
            if b.ref_cnt == 0:
                self._detach(b)
        self.squeezing = squeeze and self.pending() > 0
        if self.squeezing:  # also hold back free blocks below the target: when this stage needs a new block the allocation fails -> vLLM preempts the newest requests (they hold the borrowed high-numbered blocks)
            q = self.pool.free_block_queue
            for b in self.pool.blocks[1:n]:
                if b.ref_cnt == 0 and not b.is_null and (b.prev_free_block is not None or b.next_free_block is not None):
                    q.remove(b)
                    self.squeezed.append(b)

    def _unsqueeze(self):
        if self.squeezed:
            self.pool.free_block_queue.append_n(self.squeezed)
        self.squeezed = []
        self.squeezing = False

    def cancel_shrink(self):
        """The demand that started the shrink is gone: undo it and put the detached blocks back in the free queue."""
        back = [self.pool.blocks[i] for i in sorted(self.detached) if i < len(self.pool.blocks)]
        if back:
            self.pool.free_block_queue.append_n(back)
        self.detached.clear()
        self._unsqueeze()
        r = {"target": self.target, "reason": self.shrink_reason, "after_s": round(time.perf_counter() - self.shrink_t0, 2),
             "reattached": len(back)}
        self.target = None
        return r

    def finish_shrink(self):
        n = self.target
        t0 = time.perf_counter()
        self.torch.cuda.synchronize(self.dev)
        drop = set(self.buf.handles) - self._chunks_for(n)
        freed = 0 if os.environ.get("ELASTIC_DEBUG_NOUNMAP") else self.buf.unmap_chunks(drop)
        del self.pool.blocks[n:]
        self.pool.num_gpu_blocks = n
        self.detached.clear()
        self._unsqueeze()
        self.target = None
        return {"to_blocks": n, "freed_gib": round(freed / GiB, 3), "unmap_ms": round((time.perf_counter() - t0) * 1e3, 1),
                "drain_s": round(t0 - self.shrink_t0, 3)}

    def grow(self, n2):
        from vllm.v1.core.kv_cache_utils import KVCacheBlock

        t0 = time.perf_counter()
        old = self.n()
        new = self.buf.map_chunks(self._chunks_for(n2))
        x = self.buf.tensor()
        C = self.buf.chunk
        if not hasattr(self, "zstream"):
            self.zstream = self.torch.cuda.Stream(self.dev)
        with self.torch.cuda.stream(self.zstream):  # new blocks are in no block table, so zero them on a side stream without waiting for the running forward
            for i in new:
                x[i * C: min((i + 1) * C, self.buf.nbytes)].zero_()
        self.zstream.synchronize()
        blocks = [KVCacheBlock(i, pool=self.pool) for i in range(old, n2)]
        self.pool.blocks.extend(blocks)
        self.pool.free_block_queue.append_n(blocks)
        self.pool.num_gpu_blocks = n2
        return {"to_blocks": n2, "mapped_gib": round(len(new) * C / GiB, 3), "map_ms": round((time.perf_counter() - t0) * 1e3, 1)}

    def _self_trim(self):
        """When this stage is short of memory, first return the idle part of its own torch cache; return True if anything was returned."""
        r, a = self.torch.cuda.memory_reserved(self.dev), self.torch.cuda.memory_allocated(self.dev)
        if r - a < TRIM_MIN:
            return False
        self.torch.cuda.empty_cache()
        r2 = self.torch.cuda.memory_reserved(self.dev)
        _log({"event": "self_trim", "freed_gib": round((r - r2) / GiB, 3)})
        return r2 < r

    def _outranks(self, other):
        """other has a higher priority than this stage."""
        rank = {n: i for i, n in enumerate(PRIORITY)}
        return rank.get(other, len(PRIORITY)) < rank.get(self.name, len(PRIORITY))

    def keep(self):
        """Minimum blocks to keep when shrinking / returning: blocks in use + admission reserve (growth still to come from running requests) + a small margin."""
        used = self.used()
        return used + (self.adm.reserve() if self.adm else 0) + 32 + int(0.25 * used)

    def head_blocked(self):
        """Whether the waiting request at the head of the queue is blocked by too few free KV blocks (rather than by compute / token budget)."""
        if self.adm and self.adm.blocked() and len(self.sched.waiting) > 0:
            return True
        try:
            head = next(iter(self.sched.waiting))
        except StopIteration:
            return False
        except Exception:
            return False
        bsz = self.sched.cache_config.block_size
        need = -(-max(1, head.num_tokens - getattr(head, "num_computed_tokens", 0)) // bsz)
        return self.pool.get_num_free_blocks() < need

    # ---- Ledger
    def state(self):
        return {"stage": self.name, "pid": os.getpid(), "t": time.time(), "cap": self.cap, "n": self.n(), "base": self.base,
                "used": self.used(), "bpb": self.bpb, "demand": self.demand, "act_room": self.act.room(), "restore_only": getattr(self, "restore_only", False), "shrinking": self.target is not None,
                "mapped_gib": round(self.buf.mapped_bytes / GiB, 3), "waiting": len(self.sched.waiting),
                "running": len(self.sched.running), "preempted": self.preempted,
                "admit_reserve": self.adm.reserve() if self.adm else 0, "admit_denials": self.adm.denials if self.adm else 0,
                "admit_growth": self.adm.growth() if self.adm else 0,
                "reserved_gib": round(self.torch.cuda.memory_reserved(self.dev) / GiB, 3),
                "allocated_gib": round(self.torch.cuda.memory_allocated(self.dev) / GiB, 3)}

    def others(self):
        return _others(self.name)

    def publish(self, st):
        _publish(self.name, st)

    # ---- One decision
    def tick(self):
        self.ticks += 1
        others = self.others()
        maybe_trim(self.torch, self.dev, others)
        dbg = int(os.environ.get("ELASTIC_DEBUG_SQUEEZE_AT", "0") or 0)
        if dbg and not getattr(self, "_dbg_done", False) and self.used() >= dbg and self.target is None:  # debug: squeeze once, the first time used blocks reach dbg
            self._dbg_done = True
            self.begin_shrink(max(self.floor, self.n() // 2), reason="debug", squeeze=True)
            _log({"event": "debug_squeeze", "to": self.target, "pending": self.pending(), "squeezed": len(self.squeezed)})
            return
        if self.target is not None:
            if self.pending() == 0:
                _log({"event": "shrunk", "reason": self.shrink_reason, "squeezed": len(self.squeezed), "preempted": self.preempted,
                      **self.finish_shrink()})
            elif self.shrink_reason in ("lend", "reclaim", "urgent") and time.perf_counter() - self.shrink_t0 > 1.0 \
                    and not any(o.get("demand", 0) > 0 for o in others):
                _log({"event": "shrink_cancelled", **self.cancel_shrink()})
            elif self.squeezing and time.perf_counter() - self.shrink_t0 > SQUEEZE_MAX_S:
                self._unsqueeze()
                _log({"event": "squeeze_timeout", "pending": self.pending()})
            return
        n, used = self.n(), self.used()
        usage = used / max(1, n - 1)
        if MODE != "elastic":
            return
        waiting = len(self.sched.waiting)
        blocked = self.head_blocked()
        hungry = usage > HI or blocked
        free_now = self.torch.cuda.mem_get_info(self.dev)[0]
        others = self.others()
        nf = need_free(self.act.room(), others)
        emergency = free_now < nf - RESERVE  # free memory no longer covers even the activation reserves of all processes: return borrowed memory now
        # return borrowed memory when idle (shrink back to base); each stage's base is always guaranteed
        if n > self.base and ((not hungry and usage < LO) or emergency):
            self.idle_since = self.idle_since or time.time()
            if emergency or time.time() - self.idle_since >= RETURN_S:
                to = max(self.base, self.keep())
                if to < n and self.releasable(to) > 0:
                    self.begin_shrink(to, reason="return")
                    self.demand = 0
                    _log({"event": "return_begin", "usage": round(usage, 3), "from": n, "to": to, "emergency": emergency,
                          "free_gib": round(free_now / GiB, 2),
                          "will_free_gib": round(self.releasable(to) / GiB, 3), "pending": self.pending()})
                    return
        else:
            self.idle_since = None
        self.restore_only = False
        # receiver
        if hungry and n < self.cap:
            want = min(self.cap, n + max(1, int(STEP / self.bpb)))
            need = len(self._chunks_for(want) - set(self.buf.handles)) * self.buf.chunk
            free = self.torch.cuda.mem_get_info(self.dev)[0]
            if free - need >= nf:
                r = self.grow(want)
                self.demand = 0
                _log({"event": "grew", "usage": round(usage, 3), "waiting": waiting, "blocked": blocked, "free_gib": round(free / GiB, 2),
                      "need_free_gib": round(nf / GiB, 2), **r})
            else:
                if not self.demand:
                    _log({"event": "demand", "usage": round(usage, 3), "waiting": waiting, "blocked": blocked, "need_gib": round(need / GiB, 3),
                          "free_gib": round(free / GiB, 2), "need_free_gib": round(nf / GiB, 2)})
                self.demand = int(need - (free - nf))
            return
        # below base (lent some out) and not short itself: grow back toward base only when the GPU has spare memory and nobody is waiting;
        # post no demand and do not return early, so it keeps lending while idle. The base means "can be taken back when needed" (taking it back goes through reclaim / urgent below)
        others_waiting = any(o.get("demand", 0) > 0 for o in others)
        if n < self.base and not others_waiting:
            want = min(self.base, n + max(1, int(STEP / self.bpb)))
            need = len(self._chunks_for(want) - set(self.buf.handles)) * self.buf.chunk
            free = self.torch.cuda.mem_get_info(self.dev)[0]
            if free - need >= nf:
                r = self.grow(want)
                self.demand = 0
                _log({"event": "restore", "usage": round(usage, 3), "free_gib": round(free / GiB, 2), **r})
                return
        self.demand = 0
        # giver
        # a demand posted only to "restore the base" makes others trim their caches (maybe_trim) but not shrink KV: the other side is still using the memory it borrowed
        askers = [o for o in others if o.get("demand", 0) > 0 and not o.get("restore_only")]
        if not askers:
            return
        ask = max(o["demand"] for o in askers)
        reclaim = any(o.get("n", 0) < o.get("base", 1) for o in askers) and n > self.base  # borrowed memory must go back (also counts when a stage with no KV wants its own memory back)
        urgent = n > self.base and any(self._outranks(o["stage"]) for o in askers)  # a higher-priority stage is asking: return even when busy
        if usage >= LO and not reclaim and not urgent:
            return
        lo_n = max(self.floor, self.keep())
        if reclaim and usage >= LO:
            lo_n = max(lo_n, self.base)
        if urgent:
            lo_n = max(self.floor, self.base)  # drain-style: blocks above the base are no longer allocated and are returned once released
        # find the largest n' (blocks aligned to physical chunk boundaries) such that the returned bytes >= the demand
        step = max(1, self.buf.chunk // max(1, max(k * bs for _o, k, bs in self.views)) // 4)
        cand = None
        for m in range(n - step, lo_n - 1, -step):
            if self.releasable(m) >= ask:
                cand = m
                break
        if cand is None and lo_n < n and self.releasable(lo_n) > 0:
            cand = lo_n
        if cand is None:
            return
        reason = "urgent" if urgent else ("reclaim" if reclaim else "lend")
        self.begin_shrink(cand, reason=reason, squeeze=urgent and self.name not in ADMIT)
        _log({"event": "shrink_begin", "reason": reason, "squeezed": len(self.squeezed), "usage": round(usage, 3), "from": n, "to": cand, "ask_gib": round(ask / GiB, 3),
              "will_free_gib": round(self.releasable(cand) / GiB, 3), "pending": self.pending(), "reclaim": reclaim, "urgent": urgent})


class Admission:
    """Admission control for stages that fail if preempted: reserve blocks for each running request based on its "expected growth".
    Expected growth = the max over finished requests of "how many tokens it grew from admission to finish", decaying slowly with half-life ADMIT_HALF_S (initial value ADMIT_GROWTH).
    We do not use "the last N requests": when workload types mix, a run of short answers fills the window and the long answers after it get too little reserve (the preemptions in E6 round 6, m64).
    Uses vLLM's own allocate_slots(reserved_blocks=...): a new request gets blocks only when (free blocks - reserve) can hold it; otherwise it stays in the waiting queue."""

    def __init__(self, sched):
        self.sched = sched
        self.kvm = sched.kv_cache_manager
        self.bsz = sched.cache_config.block_size
        self.admitted = {}  # request_id -> (request, token count at admission)
        self.gmax, self.gt, self.seen = float(ADMIT_GROWTH), time.time(), 0
        self.denied_at = 0.0
        self.denials = 0
        orig = self.kvm.allocate_slots

        def allocate_slots(request, *a, **k):
            rid = request.request_id
            if rid in self.admitted or not self.admitted:  # running requests go through as usual; when nothing is running, do not block (avoids waiting forever)
                r = orig(request, *a, **k)
            else:
                k["reserved_blocks"] = k.get("reserved_blocks", 0) + self.reserve() + self.blocks(self.growth())
                r = orig(request, *a, **k)
                if r is None:
                    self.denied_at = time.time()
                    self.denials += 1
            if r is not None and rid not in self.admitted:
                self.admitted[rid] = (request, request.num_tokens)
            return r

        self.kvm.allocate_slots = allocate_slots
        for name in ("_free_request", "_preempt_request"):
            f = getattr(sched, name)

            def wrapped(request, *a, _f=f, _n=name, **k):
                ent = self.admitted.pop(request.request_id, None)
                if ent is not None and _n == "_free_request":
                    g = request.num_tokens - ent[1]
                    self.gmax = g if self.seen == 0 else max(self.growth(), g)  # the first measured value replaces the initial value
                    self.gt, self.seen = time.time(), self.seen + 1
                return _f(request, *a, **k)

            setattr(sched, name, wrapped)

    def blocks(self, tokens):
        return -(-max(0, tokens) // self.bsz)

    def growth(self):
        return int(self.gmax * 0.5 ** ((time.time() - self.gt) / ADMIT_HALF_S))

    def reserve(self):
        g = self.growth()
        return sum(self.blocks(g - (req.num_tokens - t0)) for req, t0 in self.admitted.values())

    def blocked(self):
        return time.time() - self.denied_at < 0.5


class _Driver:
    """Runs fn() once per TICK (under the engine lock). When busy the engine main thread calls it, when idle a background thread does; the background thread runs only when it gets the lock and the time is due, so it never starves."""

    def __init__(self, fn):
        self.fn, self.last = fn, 0.0
        self.stats = [] if os.environ.get("ELASTIC_TICK_STATS") == "1" else None  # measurement: time spent per tick
        self.stats_t0 = time.perf_counter()

    def maybe_run(self):
        if time.time() - self.last < TICK:
            return
        self.last = time.time()
        t0 = time.perf_counter()
        try:
            self.fn()
        except Exception as ex:
            _log({"event": "tick_error", "error": repr(ex)})
        if self.stats is not None:
            self.stats.append(time.perf_counter() - t0)
            if len(self.stats) >= 500:  # every 500 ticks, log the distribution and the share of wall-clock time spent in ticks over that span
                xs = sorted(self.stats)
                span = time.perf_counter() - self.stats_t0
                _log({"event": "tick_stats", "n": len(xs), "p50_ms": round(xs[len(xs) // 2] * 1e3, 3),
                      "p99_ms": round(xs[int(len(xs) * 0.99)] * 1e3, 3), "max_ms": round(xs[-1] * 1e3, 2),
                      "busy_frac": round(sum(xs) / span, 5)})
                self.stats, self.stats_t0 = [], time.perf_counter()

    def start_thread(self, dev):
        def loop():
            import torch

            torch.cuda.set_device(dev)
            while True:
                time.sleep(TICK)
                if time.time() - self.last >= TICK and LOCK.acquire(timeout=TICK):
                    try:
                        self.maybe_run()
                    finally:
                        LOCK.release()

        threading.Thread(target=loop, name="elastic-ctrl", daemon=True).start()


class GraphPool:
    """The model's own CUDA graph wrapper (CUDAGraphDecoderWrapper) in a stage with no KV (Code2Wav).
    release(): drop all graphs and their static tensors; empty_cache returns the private pool to the driver; after that _decode runs eager on its own.
    recapture(): capture again with the original shapes (about 25 for Qwen3-Omni, 1.6 s)."""

    def __init__(self, core, torch):
        self.torch = torch
        model = _runner(core).model
        self.w = next((m._cudagraph_wrapper for m in model.modules()
                       if getattr(m, "_cudagraph_wrapper", None) is not None and hasattr(m._cudagraph_wrapper, "graphs")), None)
        self.shapes = sorted(self.w.graphs) if self.w is not None else []
        self.on = bool(self.shapes)
        self.size = 0  # bytes returned at the last release

    def release(self):
        import gc

        w, t = self.w, self.torch
        r0 = t.cuda.memory_reserved()
        t0 = time.perf_counter()
        w._warmed_up = False  # _decode runs eager
        for d in (w.graphs, w.static_inputs, w.static_outputs):
            d.clear()
        gc.collect()
        t.cuda.synchronize()
        t.cuda.empty_cache()
        self.size = max(0, r0 - t.cuda.memory_reserved())
        self.on = False
        return {"freed_gib": round(self.size / GiB, 3), "ms": round((time.perf_counter() - t0) * 1e3, 1), "graphs": len(self.shapes)}

    def recapture(self):
        w, t = self.w, self.torch
        dev = w._device or t.device("cuda", t.cuda.current_device())
        r0 = t.cuda.memory_reserved()
        t0 = time.perf_counter()
        ok = 0
        for b, sz in self.shapes:
            try:
                w._capture(b, sz, dev, t.long)
                ok += 1
            except Exception as e:
                _log({"event": "recapture_error", "shape": [b, sz], "error": repr(e)[:200]})
        w._warmed_up = True
        self.on = True
        return {"captured": ok, "of": len(self.shapes), "ms": round((time.perf_counter() - t0) * 1e3, 1),
                "took_gib": round((t.cuda.memory_reserved() - r0) / GiB, 3)}


def _pools(torch):
    """Totals per torch allocator pool (MiB): pool (0, 0) is the main pool, the rest are CUDA graph private pools; reserved = total segment size, alloc = in-use part of the segments."""
    agg = {}
    for s in torch.cuda.memory_snapshot():
        k = str(tuple(s.get("segment_pool_id", (0, 0))))
        a = agg.setdefault(k, {"segs": 0, "reserved_mib": 0.0, "alloc_mib": 0.0, "largest_seg_mib": 0.0})
        a["segs"] += 1
        a["reserved_mib"] += s["total_size"] / 2**20
        a["alloc_mib"] += s["allocated_size"] / 2**20
        a["largest_seg_mib"] = max(a["largest_seg_mib"], s["total_size"] / 2**20)
    for a in agg.values():
        for f in ("reserved_mib", "alloc_mib", "largest_seg_mib"):
            a[f] = round(a[f], 1)
    return {"reserved_gib": round(torch.cuda.memory_reserved() / GiB, 3),
            "allocated_gib": round(torch.cuda.memory_allocated() / GiB, 3), "pools": agg}


def _start_cache_agent(core):
    """Stage with no KV: only return the allocator cache under pressure, and record its own memory in the ledger."""
    import torch

    name = _STAGE[0]
    dev = torch.cuda.current_device()
    _log({"event": "start", "stage": name, "kind": "cache-only", "mode": MODE})

    last = [0.0]
    act = _Act(torch, dev, name)
    if os.environ.get("ELASTIC_STARTUP_PROBE") == "1":  # measurement only: break down memory by pool after startup, then after empty_cache alone, then after dropping graphs and recapturing, logging each step
        _log({"event": "probe", "step": "after_startup", **_pools(torch)})
        torch.cuda.synchronize(); torch.cuda.empty_cache()
        _log({"event": "probe", "step": "after_empty_cache", **_pools(torch)})
        g1 = GraphPool(core, torch)
        if g1.on:
            r1 = g1.release()
            _log({"event": "probe", "step": "after_graph_release", "release": r1, **_pools(torch)})
            r2 = g1.recapture()
            _log({"event": "probe", "step": "after_recapture", "recapture": r2, **_pools(torch)})
    if os.environ.get("ELASTIC_GRAPH_RECAPTURE_AT_START") == "1":  # for the static baseline: drop graphs after startup and capture them once more (clears the cache left by warmup), then leave them alone
        g0 = GraphPool(core, torch)
        if g0.on:
            r1 = g0.release()
            r2 = g0.recapture()
            _log({"event": "graphs_recaptured_at_start", "released": r1, "recaptured": r2,
                  "reserved_gib": round(torch.cuda.memory_reserved(dev) / GiB, 3)})
    gp = GraphPool(core, torch) if GRAPH_IDLE_S > 0 and MODE == "elastic" else None
    if gp is not None and not gp.on:
        gp = None
    if gp is not None:
        _log({"event": "graphs_found", "graphs": len(gp.shapes)})
    sched = core.scheduler
    st_ = {"busy_t": time.time(), "demand": 0}

    def run():
        others = _others(name)
        maybe_trim(torch, dev, others)
        busy = len(sched.running) + len(sched.waiting) > 0
        if busy:
            st_["busy_t"] = time.time()
        if gp is not None:
            upstream = any(o.get("running", 0) > 0 and o.get("stage") in ADMIT for o in others)  # upstream (talker) has running requests -> audio output is coming soon
            if gp.on and not busy and not upstream and time.time() - st_["busy_t"] >= GRAPH_IDLE_S \
                    and any(o.get("demand", 0) > 0 for o in others):
                r = gp.release()
                act.hwm = torch.cuda.memory_reserved(dev) + (512 << 20)  # after release, reserve only for the eager working set
                _log({"event": "graphs_released", **r})
            elif not gp.on and (busy or upstream):
                need = gp.size or (4 << 30)
                free = torch.cuda.mem_get_info(dev)[0]
                nf = need_free(0, others)
                if free - need >= nf:
                    r = gp.recapture()
                    act.hwm = max(act.hwm, torch.cuda.memory_reserved(dev))
                    st_["demand"] = 0
                    _log({"event": "graphs_recaptured", "free_gib": round(free / GiB, 2), **r})
                else:
                    if not st_["demand"]:
                        _log({"event": "graphs_demand", "need_gib": round(need / GiB, 3), "free_gib": round(free / GiB, 2),
                              "need_free_gib": round(nf / GiB, 2)})
                    st_["demand"] = int(need - (free - nf))
            elif gp.on:
                st_["demand"] = 0
        st = {"stage": name, "pid": os.getpid(), "t": time.time(), "demand": st_["demand"], "kind": "cache", "act_room": act.room(),
              "graphs_on": gp.on if gp is not None else None, "running": len(sched.running),
              "reserved_gib": round(torch.cuda.memory_reserved(dev) / GiB, 3),
              "allocated_gib": round(torch.cuda.memory_allocated(dev) / GiB, 3)}
        _publish(name, st)
        if time.time() - last[0] >= 0.5:
            last[0] = time.time()
            _log({"event": "c", "reserved_gib": st["reserved_gib"], "allocated_gib": st["allocated_gib"], "graphs_on": st["graphs_on"],
                  "demand": st["demand"]})

    d = _Driver(run)
    _CTRL.append(d)
    d.start_thread(dev)


def _start(core):
    if not _DIR:
        return
    _STAGE.append(_stage_name(core))
    if not _BUF:
        _start_cache_agent(core)
        return
    os.makedirs(os.path.join(_DIR, "ledger"), exist_ok=True)
    with LOCK:
        e = Elastic(core)
    _log({"event": "start", "stage": e.name, "cap": e.cap, "bpb": e.bpb, "base": e.base, "floor": e.floor,
          "segments": len(e.views), "kv_gib": round(e.cap * e.bpb / GiB, 3), "chunk_mib": e.buf.chunk >> 20, "mode": MODE})
    if e.base < e.cap:  # allocated at full capacity first; now shrink to base
        with LOCK:
            e.begin_shrink(e.base, reason="startup")
            _log({"event": "startup_shrunk", **e.finish_shrink()})

    last = [0.0]

    def run():
        e.tick()
        st = e.state()
        e.publish(st)
        if time.time() - last[0] >= 0.1:
            last[0] = time.time()
            _log({"event": "s", **{k: st[k] for k in ("n", "used", "demand", "mapped_gib", "waiting", "running", "preempted",
                                                     "shrinking", "reserved_gib", "allocated_gib", "admit_reserve", "admit_denials",
                                                     "admit_growth")}})

    d = _Driver(run)
    _CTRL.append(d)
    d.start_thread(e.dev)

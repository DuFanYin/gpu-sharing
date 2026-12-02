"""Loaded automatically when each Python process starts (put it on PYTHONPATH): starts a background thread that, once the process uses CUDA,
records torch allocated / reserved every MEMTRACE_MS milliseconds to $MEMTRACE_DIR/<pid>.csv.
The first line is the process name (the /proc/self/cmdline that vLLM rewrites with setproctitle, e.g. VLLM::StageEngineCoreProc_stage1_replica0).
Used to see how the real memory demand of several stages on the same GPU changes over time (nvidia-smi only shows reserved, and the caching allocator does not give memory back)."""
import os
import threading
import time

_dir = os.environ.get("MEMTRACE_DIR")
_kv = []  # vLLM KVCacheManager instances in this process (no weak reference needed: same lifetime as the engine)


def _hook_kv():
    """As soon as vLLM's kv_cache_manager module is imported, wrap __init__ to record the instances, used to read block usage."""
    import sys

    m = sys.modules.get("vllm.v1.core.kv_cache_manager")
    if m is None or getattr(m, "_memtrace_hooked", False):
        return
    cls = m.KVCacheManager
    orig = cls.__init__

    def init(self, *a, **k):
        orig(self, *a, **k)
        _kv.append(self)

    cls.__init__ = init
    m._memtrace_hooked = True


def _loop():
    import torch

    period = float(os.environ.get("MEMTRACE_MS", "20")) / 1000
    f = None
    while True:
        time.sleep(period)
        try:
            _hook_kv()
            if not torch.cuda.is_initialized():
                continue
            if f is None:
                name = open("/proc/self/cmdline", "rb").read().split(b"\0")[0].decode(errors="replace")
                f = open(os.path.join(_dir, f"{os.getpid()}.csv"), "w", buffering=1)
                f.write(f"# {name}\nt,allocated,reserved,peak,kv_usage\n")
            if not getattr(_loop, "named", False):
                # vLLM renames the process with setproctitle later; the first time we see the new name, write one more line
                n2 = open("/proc/self/cmdline", "rb").read().split(b"\0")[0].decode(errors="replace")
                if n2 != name:
                    f.write(f"# name {n2}\n")
                    _loop.named = True
            alloc = torch.cuda.memory_allocated()
            peak = ""
            # during startup vLLM uses the peak stats for profiling, so they must not be reset; once the server is ready (the script creates the ready file) we read and reset the peak each period
            if os.path.exists(os.path.join(_dir, "ready")):
                peak = torch.cuda.max_memory_allocated()
                torch.cuda.reset_peak_memory_stats()
            kv = ""
            if _kv:
                try:
                    kv = f"{_kv[0].usage:.4f}"
                except Exception:
                    kv = ""
            f.write(f"{time.time():.3f},{alloc},{torch.cuda.memory_reserved()},{peak},{kv}\n")
        except Exception:
            pass


if _dir:
    threading.Thread(target=_loop, name="memtrace", daemon=True).start()

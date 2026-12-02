"""Injection entry point (put it on PYTHONPATH): with ELASTIC_DIR set, patch vLLM modules when they are imported (elastic_stage.py);
with MEMTRACE_DIR set, also load the memory sampler from the vLLM-Omni experiments in this repo (MEMTRACE_LIB points to its directory)."""
import importlib.abc
import os
import sys

if os.environ.get("MEMTRACE_DIR") and os.environ.get("MEMTRACE_LIB"):
    _p = os.path.join(os.environ["MEMTRACE_LIB"], "sitecustomize.py")
    exec(compile(open(_p).read(), _p, "exec"), {"__name__": "memtrace_sitecustomize"})

if os.environ.get("ELASTIC_DIR"):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import elastic_stage as _es

    _PATCH = {"vllm.v1.worker.utils": _es.patch_worker_utils, "vllm.v1.engine.core": _es.patch_engine_core}

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name not in _PATCH:
                return None
            for f in sys.meta_path:
                if f is self or not hasattr(f, "find_spec"):
                    continue
                spec = f.find_spec(name, path, target)
                if spec is not None:
                    break
            else:
                return None
            exec0 = spec.loader.exec_module

            def exec_module(module, _e=exec0, _n=name):
                _e(module)
                _PATCH[_n](module)

            spec.loader.exec_module = exec_module
            return spec

    sys.meta_path.insert(0, _Finder())

# Installs the GPU steal-time sentinel (lib/sentinel.cu) in a Python process (vLLM). Usage: PYTHONPATH=<this directory> SENTINEL_LIB=<libsentinel.so>
# SENTINEL_OUT=<output prefix>. The sentinel must not initialize CUDA itself (that breaks forked child processes), so we start a background thread
# that waits until this process's PyTorch has initialized CUDA, then starts the sentinel on the same GPU and the same primary context. Processes that do not use CUDA do nothing.
import os
import sys
import threading
import time


def _watch():
    lib = os.environ.get("SENTINEL_LIB")
    if not lib or not os.environ.get("SENTINEL_OUT"):
        return
    while True:
        time.sleep(0.5)
        torch = sys.modules.get("torch")
        try:
            if torch is None or not torch.cuda.is_initialized():
                continue
            dev = torch.cuda.current_device()
        except Exception:
            continue
        import ctypes
        ctypes.CDLL(lib).sentinel_start(ctypes.c_int(dev))
        return


threading.Thread(target=_watch, name="gpu-sentinel", daemon=True).start()

"""VMM-backed KV buffer (for vLLM 0.33; from 0.34 on vLLM has its own expandable KV, but vLLM-Omni is still pinned to 0.33).

VA is reserved once; physical pages are committed in fixed-size chunks (CHUNK), one handle per chunk, so the tail can go back to the driver chunk by chunk and later be committed again at the same address.
A torch tensor points at this VA through __cuda_array_interface__ (zero copy); vLLM slices its per-layer views on it, used the same way as the original torch.zeros buffer.
Chunks that are not really committed map a shared "filler page" (one CHUNK-sized physical page mapped into every empty slot, modeled on kvcached's zero page):
the whole VA range is always accessible, so warmup or out-of-range accesses by vLLM only read and write garbage instead of hitting an illegal address; when growing, the filler page is unmapped first and the new page mapped in.
Calls libcuda only through ctypes, so it does not depend on the vLLM version."""
import ctypes
import threading

import torch

_cu = ctypes.CDLL("libcuda.so.1")
CUdeviceptr = ctypes.c_uint64
CUhandle = ctypes.c_uint64


class _Loc(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("id", ctypes.c_int)]


class _AllocFlags(ctypes.Structure):
    _fields_ = [("compressionType", ctypes.c_ubyte), ("gpuDirectRDMACapable", ctypes.c_ubyte),
                ("usage", ctypes.c_ushort), ("reserved", ctypes.c_ubyte * 4)]


class _Prop(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("requestedHandleTypes", ctypes.c_int), ("location", _Loc),
                ("win32HandleMetaData", ctypes.c_void_p), ("allocFlags", _AllocFlags)]


class _Access(ctypes.Structure):
    _fields_ = [("location", _Loc), ("flags", ctypes.c_int)]


_PINNED, _LOC_DEVICE, _RW = 1, 1, 3


def _ck(r, what):
    if r != 0:
        s = ctypes.c_char_p()
        _cu.cuGetErrorString(r, ctypes.byref(s))
        raise RuntimeError(f"{what}: {s.value.decode() if s.value else r}")


class _CAI:
    """Minimal __cuda_array_interface__ object for torch.as_tensor; the tensor holds a reference to it."""

    def __init__(self, ptr, nbytes, owner):
        self.__cuda_array_interface__ = {"shape": (nbytes,), "typestr": "|i1", "data": (ptr, False), "version": 3}
        self.owner = owner


class VMMBuffer:
    """VA [base, base + size); chunk i covers [i*CHUNK, (i+1)*CHUNK)."""

    def __init__(self, nbytes, device_index, chunk_bytes):
        self.dev = device_index
        gran = ctypes.c_size_t()
        prop = self._prop()
        _ck(_cu.cuMemGetAllocationGranularity(ctypes.byref(gran), ctypes.byref(prop), 0), "granularity")
        self.gran = gran.value
        self.chunk = max(self.gran, (chunk_bytes // self.gran) * self.gran)
        self.nbytes = nbytes
        self.size = -(-nbytes // self.chunk) * self.chunk
        base = CUdeviceptr()
        _ck(_cu.cuMemAddressReserve(ctypes.byref(base), ctypes.c_size_t(self.size), ctypes.c_size_t(self.chunk),
                                    CUdeviceptr(0), ctypes.c_ulonglong(0)), "reserve")
        self.base = base.value
        self.handles = {}  # chunk index -> handle (really committed)
        self.aliased = set()  # chunks that map the filler page
        self.alias = None
        self.lock = threading.Lock()

    def _prop(self):
        p = _Prop()
        p.type = _PINNED
        p.location = _Loc(_LOC_DEVICE, self.dev if hasattr(self, "dev") else 0)
        return p

    def _set_access(self, idxs):
        idxs = sorted(idxs)
        if not idxs:
            return
        acc = _Access(_Loc(_LOC_DEVICE, self.dev), _RW)
        runs, st = [], idxs[0]
        for a, b in zip(idxs, idxs[1:] + [None]):
            if b != a + 1:
                runs.append((st, a))
                st = b
        for a, b in runs:
            _ck(_cu.cuMemSetAccess(CUdeviceptr(self.base + a * self.chunk), ctypes.c_size_t((b - a + 1) * self.chunk),
                                   ctypes.byref(acc), ctypes.c_size_t(1)), "setaccess")

    def map_alias(self, idxs):
        """Map the filler page into these empty slots."""
        with self.lock:
            if self.alias is None:
                h = CUhandle()
                prop = self._prop()
                _ck(_cu.cuMemCreate(ctypes.byref(h), ctypes.c_size_t(self.chunk), ctypes.byref(prop), ctypes.c_ulonglong(0)), "create alias")
                self.alias = h.value
            new = [i for i in sorted(set(idxs)) if i not in self.handles and i not in self.aliased and 0 <= i < self.size // self.chunk]
            for i in new:
                _ck(_cu.cuMemMap(CUdeviceptr(self.base + i * self.chunk), ctypes.c_size_t(self.chunk), ctypes.c_size_t(0),
                                 CUhandle(self.alias), ctypes.c_ulonglong(0)), "map alias")
                self.aliased.add(i)
            self._set_access(new)
        return len(new)

    @property
    def mapped_bytes(self):
        return len(self.handles) * self.chunk

    def map_chunks(self, idxs):
        """Commit these chunks (already committed ones are skipped); return the newly committed chunks. Their contents are undefined; the caller must zero them."""
        new = [i for i in sorted(set(idxs)) if i not in self.handles and 0 <= i < self.size // self.chunk]
        if not new:
            return []
        prop = self._prop()
        with self.lock:
            for i in new:
                if i in self.aliased:
                    _ck(_cu.cuMemUnmap(CUdeviceptr(self.base + i * self.chunk), ctypes.c_size_t(self.chunk)), "unmap alias")
                    self.aliased.discard(i)
                h = CUhandle()
                _ck(_cu.cuMemCreate(ctypes.byref(h), ctypes.c_size_t(self.chunk), ctypes.byref(prop), ctypes.c_ulonglong(0)), "create")
                _ck(_cu.cuMemMap(CUdeviceptr(self.base + i * self.chunk), ctypes.c_size_t(self.chunk), ctypes.c_size_t(0), h,
                                 ctypes.c_ulonglong(0)), "map")
                self.handles[i] = h.value
            self._set_access(new)
        return new

    def unmap_chunks(self, idxs, realias=True):
        """Return these chunks to the driver (the caller must make sure no kernel on the GPU is using them), then map the filler page into the empty slots. Returns the bytes returned."""
        n, done = 0, []
        with self.lock:
            for i in sorted(set(idxs)):
                h = self.handles.pop(i, None)
                if h is None:
                    continue
                _ck(_cu.cuMemUnmap(CUdeviceptr(self.base + i * self.chunk), ctypes.c_size_t(self.chunk)), "unmap")
                _ck(_cu.cuMemRelease(CUhandle(h)), "release")
                n += self.chunk
                done.append(i)
        if realias and done:
            self.map_alias(done)
        return n

    def tensor(self):
        return torch.as_tensor(_CAI(self.base, self.nbytes, self), device=f"cuda:{self.dev}")

    def free(self):
        self.unmap_chunks(list(self.handles), realias=False)
        for i in list(self.aliased):
            _cu.cuMemUnmap(CUdeviceptr(self.base + i * self.chunk), ctypes.c_size_t(self.chunk))
        self.aliased.clear()
        if self.alias is not None:
            _cu.cuMemRelease(CUhandle(self.alias))
        _cu.cuMemAddressFree(CUdeviceptr(self.base), ctypes.c_size_t(self.size))

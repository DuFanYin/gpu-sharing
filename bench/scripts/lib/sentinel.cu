// GPU "steal time" sentinel: inside the application's own CUDA context, periodically launches a tiny kernel (1 warp, only thread 0 does work)
// to measure how much of the GPU this process loses, and splits the loss into three parts:
//   - switched out (time-slice rotation): the kernel reads globaltimer; two reads more than 3 µs apart mean this process's TSG was off the GPU;
//   - waiting to start: from host launch to the real kernel start (converted to the same clock). Covers the TSG being off the GPU and also SMs being full with this process's or a neighbor's work;
//   - lower clocks / crowded SMs: while on the GPU, clock64 delta / globaltimer delta = actual SM clock (MHz);
//     spin-loop iterations per µs reflect other warps crowding the same SM (compared with running alone).
// The sentinel and the application share one context (the primary context), so they are switched out and back in together.
//
// Two ways to use it:
//   1. LD_PRELOAD=libsentinel.so SENTINEL_AUTOSTART=1: initializes CUDA and starts at load time (only for small C/C++ programs;
//      do not use it on programs that fork).
//   2. The process itself (e.g. Python through ctypes) calls sentinel_start(device) after CUDA is initialized. vLLM uses lib/sentinel-py/sitecustomize.py.
// Environment variables:
//   SENTINEL_OUT        output file prefix; the actual file is <prefix>-<pid>.txt (required)
//   SENTINEL_WIN_US     how long each kernel stays on the GPU (default 5000)
//   SENTINEL_PERIOD_US  0 (default) = continuous mode: two sentinel kernels are always queued on one stream, the next starts as soon as one ends, only the GPU clock is used,
//                       and it measures time switched out inside kernels, accurately. Cost: even when the process is idle the sentinel keeps its TSG runnable, so neighbors lose time to it.
//                       > 0 = interval sampling: one kernel every PERIOD. Note (measured 2026-11-06): with a co-located neighbor, a new kernel on an idle stream in the same process
//                       waits until this process's next time slice to start (lib/pickup.cu), so interval sampling mostly measures that pickup latency, not steal time.
// Output, one sample per line:
//   "s <host launch ns> <GPU start gt> <GPU end gt> <total ns switched out inside the kernel> <longest single ns> <clock64 delta> <iterations>"
// A first line "clk <gt> <host before> <host after>": maps globaltimer to host CLOCK_REALTIME (same as spin.cu).
// Build: nvcc -O2 -arch=sm_120 -Xcompiler -fPIC -shared -o libsentinel.so sentinel.cu -lpthread
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <atomic>
#include <thread>
#include <chrono>
#include <unistd.h>
#include <cuda_runtime.h>

#define GAP_NS 3000ull
#define RING 64

struct Slot {
  volatile unsigned long long t0, t1, steal, maxgap, clk, iters;
  volatile unsigned int done;
};

__device__ __forceinline__ unsigned long long gt() {
  unsigned long long t;
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
  return t;
}

__global__ void probe(Slot *s, unsigned long long win_ns) {
  if (threadIdx.x != 0) return;
  unsigned long long t0 = gt(), c0 = clock64(), prev = t0, now, steal = 0, mx = 0, it = 0;
  unsigned long long until = t0 + win_ns;
  do {
    now = gt();
    unsigned long long d = now - prev;
    if (d > GAP_NS) { steal += d; if (d > mx) mx = d; until += d; }  // switched-out time does not count toward the window, so the kernel is on the GPU for the full win_ns
    prev = now; it++;
  } while (now < until);
  s->t0 = t0; s->t1 = now; s->steal = steal; s->maxgap = mx; s->clk = clock64() - c0; s->iters = it;
  __threadfence_system();
  s->done = 1;
}

__global__ void stamp(unsigned long long *o) { *o = gt(); }

static unsigned long long host_ns() {
  timespec t; clock_gettime(CLOCK_REALTIME, &t);
  return (unsigned long long)t.tv_sec * 1000000000ull + t.tv_nsec;
}

static std::atomic<int> started{0}, stop{0}, stopped{0};

static void run(int dev) {
  const char *pre = getenv("SENTINEL_OUT");
  if (!pre) return;
  char path[512]; snprintf(path, sizeof path, "%s-%d.txt", pre, getpid());
  FILE *f = fopen(path, "w");
  if (!f) return;
  setvbuf(f, NULL, _IOLBF, 0);
  double win_us = getenv("SENTINEL_WIN_US") ? atof(getenv("SENTINEL_WIN_US")) : 5000;
  double per_us = getenv("SENTINEL_PERIOD_US") ? atof(getenv("SENTINEL_PERIOD_US")) : 0;
  // this thread is not restricted by CUDA graph capture in other threads (the sentinel launches kernels only on its own stream)
  cudaStreamCaptureMode mode = cudaStreamCaptureModeRelaxed;
  cudaThreadExchangeStreamCaptureMode(&mode);
  if (cudaSetDevice(dev) != cudaSuccess) { fprintf(f, "err setdevice\n"); return; }
  int lo, hi; cudaDeviceGetStreamPriorityRange(&lo, &hi);
  cudaStream_t st;
  if (cudaStreamCreateWithPriority(&st, cudaStreamNonBlocking, hi) != cudaSuccess) { fprintf(f, "err stream\n"); return; }
  Slot *h, *d; unsigned long long *g, *gh;
  if (cudaHostAlloc(&h, sizeof(Slot) * RING, cudaHostAllocMapped) != cudaSuccess ||
      cudaHostAlloc(&gh, 8, cudaHostAllocMapped) != cudaSuccess) { fprintf(f, "err hostalloc\n"); return; }
  cudaHostGetDevicePointer(&d, h, 0); cudaHostGetDevicePointer(&g, gh, 0);
  // clock mapping: take the shortest round trip out of 20; uses only mapped memory, no synchronizing API calls
  unsigned long long best = ~0ull, ca = 0, cb = 0, cg = 0;
  for (int i = 0; i < 20; i++) {
    *gh = 0;
    unsigned long long a = host_ns();
    stamp<<<1, 1, 0, st>>>(g);
    while (!*(volatile unsigned long long *)gh) {}
    unsigned long long b = host_ns();
    if (b - a < best) { best = b - a; ca = a; cb = b; cg = *gh; }
  }
  fprintf(f, "clk %llu %llu %llu\nparams win_us %.0f period_us %.0f dev %d\n", cg, ca, cb, win_us, per_us, dev);
  unsigned long long next = host_ns(), wns = (unsigned long long)(win_us * 1e3);
  bool cont = per_us <= 0;
  if (cont) {  // continuous mode: queue two first, then add one each time one finishes
    for (int j = 0; j < 2; j++) { h[j].done = 0; probe<<<1, 32, 0, st>>>(&d[j], wns); }
  }
  for (unsigned long long k = 0; !stop; k++) {
    Slot *s = &h[k % RING];
    unsigned long long launch = host_ns();
    if (!cont) { s->done = 0; probe<<<1, 32, 0, st>>>(&d[k % RING], wns); }
    if (cudaGetLastError() != cudaSuccess) { fprintf(f, "err launch\n"); break; }
    while (!s->done && !stop) std::this_thread::sleep_for(std::chrono::microseconds(cont ? 500 : 50));
    if (!s->done) break;
    fprintf(f, "s %llu %llu %llu %llu %llu %llu %llu\n", launch, s->t0, s->t1, s->steal, s->maxgap, s->clk, s->iters);
    if (cont) {
      Slot *n = &h[(k + 2) % RING]; n->done = 0;
      probe<<<1, 32, 0, st>>>(&d[(k + 2) % RING], wns);
      continue;
    }
    next += (unsigned long long)(per_us * 1e3);
    unsigned long long now = host_ns();
    if (next > now) std::this_thread::sleep_for(std::chrono::nanoseconds(next - now));
    else next = now;
  }
  fclose(f);
  stopped = 1;
}

// on process exit, stop the sentinel thread first, so it is not still calling into the CUDA runtime while that is torn down
static void on_exit_() {
  if (!started) return;
  stop = 1;
  for (int i = 0; i < 200 && !stopped; i++) usleep(1000);
}

extern "C" int sentinel_start(int dev) {
  if (started.exchange(1)) return 1;
  atexit(on_exit_);
  std::thread(run, dev).detach();
  return 0;
}

__attribute__((constructor)) static void autostart() {
  const char *a = getenv("SENTINEL_AUTOSTART");
  if (a && *a == '1') sentinel_start(0);
}

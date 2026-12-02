// Time-slice microbenchmark: uses the GPU global timer (%globaltimer, shared by the whole GPU, comparable across processes) to record when this process runs on the GPU and when it is switched out.
//
// Usage: spin <output file> <seconds> <blocks> <threads per block> <short kernel µs (0 = one long kernel)> <start time, unix seconds>
//   long kernel mode: one kernel runs for the whole time; thread 0 of block 0 reads the timer in a loop, and each time two reads are more than GAP_NS apart it records a "switch-out"
//                  (last read before the switch, first read after coming back). The other blocks / threads just spin to occupy SMs.
//   short kernel mode: launches many K µs kernels back to back (like the string of small kernels an inference engine runs), each kernel records its own start and end;
//                  block 0 also records switch-out gaps as before.
// Output (text, all times are globaltimer ns): "run <start> <end>", "gap <before switch-out> <after return>", "k <start> <end>";
//   plus two lines "clk <globaltimer> <host CLOCK_MONOTONIC_RAW ns before launch> <ns after sync returns>" (one before the run, one after),
//   used to map globaltimer linearly to host time (takes the shortest round trip out of 20; globaltimer drifts about 10 µs/s against MONOTONIC_RAW).
// All processes wait for the same unix time before launching, so they start together.
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <thread>
#include <chrono>
#include <cuda_runtime.h>

#define GAP_NS 3000ull
#define MAX_GAPS (1 << 16)

__device__ __forceinline__ unsigned long long gt() {
  unsigned long long t;
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
  return t;
}

// spin until globaltimer >= until; when rec is set, block 0 / thread 0 records gaps
__device__ void spin_until(unsigned long long until, bool rec, unsigned long long *gaps, unsigned int *ngaps) {
  // read first, then test: if the kernel was switched out and back, record the gap even when until has already passed (short kernels are often switched out at the end)
  unsigned long long prev = gt(), now;
  do {
    now = gt();
    if (rec && now - prev > GAP_NS) {
      unsigned int i = atomicAdd(ngaps, 1u);
      if (i < MAX_GAPS) { gaps[2 * i] = prev; gaps[2 * i + 1] = now; }
    }
    prev = now;
  } while (now < until);
}

__global__ void long_kernel(unsigned long long dur_ns, unsigned long long *run, unsigned long long *gaps, unsigned int *ngaps) {
  __shared__ unsigned long long t0;
  bool rec = blockIdx.x == 0 && threadIdx.x == 0;
  if (rec) { t0 = gt(); run[0] = t0; }
  __syncthreads();
  if (blockIdx.x != 0) t0 = gt();  // other blocks can each start their own count; end times only need to line up roughly
  spin_until(t0 + dur_ns, rec, gaps, ngaps);
  if (rec) run[1] = gt();
}

__global__ void stamp(unsigned long long *o) { *o = gt(); }

static unsigned long long host_ns() {  // CLOCK_MONOTONIC_RAW: CLOCK_REALTIME is slewed by NTP (on this machine we measured it 47 µs/s off globaltimer)
  timespec t; clock_gettime(CLOCK_MONOTONIC_RAW, &t);
  return (unsigned long long)t.tv_sec * 1000000000ull + t.tv_nsec;
}

__global__ void short_kernel(unsigned long long k_ns, unsigned long long *ks, unsigned int idx, unsigned long long *gaps, unsigned int *ngaps) {
  bool rec = blockIdx.x == 0 && threadIdx.x == 0;
  unsigned long long s = gt();
  spin_until(s + k_ns, rec, gaps, ngaps);
  if (rec) { ks[2 * idx] = s; ks[2 * idx + 1] = gt(); }
}

#define CK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { fprintf(stderr, "%s: %s\n", #x, cudaGetErrorString(e)); exit(1); } } while (0)

int main(int argc, char **argv) {
  if (argc != 7) { fprintf(stderr, "see the header comment in the source for usage\n"); return 2; }
  const char *out = argv[1];
  double secs = atof(argv[2]);
  int nb = atoi(argv[3]), nt = atoi(argv[4]);
  double k_us = atof(argv[5]);
  double start_at = atof(argv[6]);

  unsigned long long *run, *gaps, *ks = nullptr;
  unsigned int *ngaps;
  CK(cudaMalloc(&run, 16));
  CK(cudaMalloc(&gaps, sizeof(unsigned long long) * 2 * MAX_GAPS));
  CK(cudaMalloc(&ngaps, 4));
  CK(cudaMemset(ngaps, 0, 4));
  CK(cudaMemset(run, 0, 16));
  unsigned int nk = k_us > 0 ? (unsigned int)(secs * 1e6 / k_us) : 0;
  if (nk) CK(cudaMalloc(&ks, sizeof(unsigned long long) * 2 * nk));
  // warmup (create the context, load the kernels)
  long_kernel<<<1, 32>>>(1000000ull, run, gaps, ngaps);
  CK(cudaDeviceSynchronize());
  CK(cudaMemset(ngaps, 0, 4));
  // mapping between globaltimer and the host clock (measured once before the run and once after)
  unsigned long long *cbuf; CK(cudaMalloc(&cbuf, 8));
  auto calib = [&](unsigned long long *c) {
    c[0] = 0; c[1] = ~0ull; c[2] = 0;
    for (int i = 0; i < 20; i++) {
      unsigned long long a = host_ns(), g;
      stamp<<<1, 1>>>(cbuf);
      CK(cudaMemcpy(&g, cbuf, 8, cudaMemcpyDeviceToHost));
      unsigned long long b = host_ns();
      if (b - a < c[1] - c[0] || i == 0) { c[0] = a; c[1] = b; c[2] = g; }
    }
  };
  unsigned long long clk[3], clk2[3];
  calib(clk);

  // wait for the agreed start time
  for (;;) {
    timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
    double now = ts.tv_sec + ts.tv_nsec * 1e-9;
    if (now >= start_at) break;
    std::this_thread::sleep_for(std::chrono::microseconds(200));
  }
  if (!nk) {
    long_kernel<<<nb, nt>>>((unsigned long long)(secs * 1e9), run, gaps, ngaps);
  } else {
    for (unsigned int i = 0; i < nk; i++)
      short_kernel<<<nb, nt>>>((unsigned long long)(k_us * 1e3), ks, i, gaps, ngaps);
  }
  CK(cudaGetLastError());
  CK(cudaDeviceSynchronize());
  calib(clk2);

  unsigned int n; unsigned long long r[2];
  CK(cudaMemcpy(&n, ngaps, 4, cudaMemcpyDeviceToHost));
  CK(cudaMemcpy(r, run, 16, cudaMemcpyDeviceToHost));
  if (n > MAX_GAPS) { fprintf(stderr, "gap count %u exceeds buffer size %d\n", n, MAX_GAPS); n = MAX_GAPS; }
  unsigned long long *hg = (unsigned long long *)malloc(sizeof(unsigned long long) * 2 * (n ? n : 1));
  CK(cudaMemcpy(hg, gaps, sizeof(unsigned long long) * 2 * n, cudaMemcpyDeviceToHost));
  FILE *f = fopen(out, "w");
  fprintf(f, "clk %llu %llu %llu\nclk %llu %llu %llu\n", clk[2], clk[0], clk[1], clk2[2], clk2[0], clk2[1]);
  if (nk) {
    unsigned long long *hk = (unsigned long long *)malloc(sizeof(unsigned long long) * 2 * nk);
    CK(cudaMemcpy(hk, ks, sizeof(unsigned long long) * 2 * nk, cudaMemcpyDeviceToHost));
    fprintf(f, "run %llu %llu\n", hk[0], hk[2 * nk - 1]);
    for (unsigned int i = 0; i < nk; i++) fprintf(f, "k %llu %llu\n", hk[2 * i], hk[2 * i + 1]);
  } else {
    fprintf(f, "run %llu %llu\n", r[0], r[1]);
  }
  for (unsigned int i = 0; i < n; i++) fprintf(f, "gap %llu %llu\n", hg[2 * i], hg[2 * i + 1]);
  fclose(f);
  return 0;
}

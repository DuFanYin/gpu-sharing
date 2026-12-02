// Within one process, when a new kernel arrives on an idle stream, how long until it starts running ("pickup latency").
//
// The effect showed up in the sentinel smoke test (2026-11-06): while the process is on the GPU, a small kernel newly launched on another stream does not start at once,
// but waits for the start of this process's next time slice. Here we measure on the GPU clock directly, without the host clock:
//   - a long kernel (1 block) on stream A keeps writing globaltimer into mapped host memory (the "GPU clock mirror"),
//     which also keeps this process's TSG busy;
//   - at random intervals the host launches on stream B a small kernel that reads globaltimer once; before the launch it reads the mirror,
//     which gives the GPU clock at launch (error about one PCIe write latency, 1–2 µs);
//   - pickup latency = globaltimer at the start of the small kernel - the mirror value at launch.
// The mirror updates only while this process is on the GPU; when it is off, reads return an old value, and such samples are marked stale (mirror stopped for > 20 µs).
//
// Usage: pickup <output file> <seconds> <stream B priority: hi|lo|same> <start time, unix seconds> [blocks for A, default 1]
//   same: stream B and stream A are the same stream (as a baseline: the small kernel would queue behind the long kernel, unusable) -> here it is instead a baseline "with no load on stream A",
//         i.e. no long kernel is started, B's kernel cannot provide the mirror itself, and only the host-side round trip is recorded.
// Output: one line per sample, "p <mirror gt at launch> <host launch ns> <small kernel start gt> <mirror fresh 0/1>".
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <random>
#include <thread>
#include <chrono>
#include <cuda_runtime.h>

__device__ __forceinline__ unsigned long long gt() {
  unsigned long long t;
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
  return t;
}

__global__ void mirror(volatile unsigned long long *m, volatile int *stop) {
  if (threadIdx.x != 0) return;
  if (blockIdx.x != 0) { while (!*stop) {} return; }
  while (!*stop) *m = gt();
}

__global__ void probe(unsigned long long *o) { *o = gt(); }

static unsigned long long host_ns() {
  timespec t; clock_gettime(CLOCK_MONOTONIC_RAW, &t);
  return (unsigned long long)t.tv_sec * 1000000000ull + t.tv_nsec;
}

#define CK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { fprintf(stderr, "%s: %s\n", #x, cudaGetErrorString(e)); exit(1); } } while (0)

int main(int argc, char **argv) {
  if (argc < 5) { fprintf(stderr, "see the header comment in the source for usage\n"); return 2; }
  FILE *f = fopen(argv[1], "w");
  double secs = atof(argv[2]);
  const char *pr = argv[3];
  double start_at = atof(argv[4]);
  int nb = argc > 5 ? atoi(argv[5]) : 1;
  int lo, hi; CK(cudaDeviceGetStreamPriorityRange(&lo, &hi));
  cudaStream_t a, b;
  CK(cudaStreamCreateWithPriority(&a, cudaStreamNonBlocking, lo));
  CK(cudaStreamCreateWithPriority(&b, cudaStreamNonBlocking, strcmp(pr, "hi") == 0 ? hi : lo));
  unsigned long long *m, *md, *o, *od; int *stop, *stopd;
  CK(cudaHostAlloc(&m, 8, cudaHostAllocMapped)); CK(cudaHostGetDevicePointer(&md, m, 0));
  CK(cudaHostAlloc(&o, 8, cudaHostAllocMapped)); CK(cudaHostGetDevicePointer(&od, o, 0));
  CK(cudaHostAlloc(&stop, 4, cudaHostAllocMapped)); CK(cudaHostGetDevicePointer(&stopd, stop, 0));
  *stop = 0; *m = 0;
  probe<<<1, 1, 0, b>>>(od); CK(cudaStreamSynchronize(b));  // warmup
  for (;;) {
    timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
    if (ts.tv_sec + ts.tv_nsec * 1e-9 >= start_at) break;
    std::this_thread::sleep_for(std::chrono::microseconds(200));
  }
  bool busy = strcmp(pr, "same") != 0;
  if (busy) {
    mirror<<<nb, 32, 0, a>>>(md, stopd);
    while (!*(volatile unsigned long long *)m) {}
  }
  fprintf(f, "params prio %s nb %d busy %d\n", pr, nb, busy);
  std::mt19937 rng(12345);
  std::uniform_int_distribution<int> gap_us(3000, 7000);
  unsigned long long end = host_ns() + (unsigned long long)(secs * 1e9);
  while (host_ns() < end) {
    *o = 0;
    unsigned long long g0 = *(volatile unsigned long long *)m, h0 = host_ns();
    probe<<<1, 1, 0, b>>>(od);
    unsigned long long g1 = *(volatile unsigned long long *)m;
    while (!*(volatile unsigned long long *)o) {}
    unsigned long long h1 = host_ns();
    // read the mirror before and after the launch: if it is moving (the two reads differ), this process was on the GPU at launch and g0 can be trusted
    fprintf(f, "p %llu %llu %llu %d %llu\n", g0, h0, *(volatile unsigned long long *)o, busy && g1 != g0, h1 - h0);
    std::this_thread::sleep_for(std::chrono::microseconds(gap_us(rng)));
  }
  *stop = 1;
  CK(cudaDeviceSynchronize());
  fclose(f);
  return 0;
}

// Pause / resume correctness check: after being paused from outside (stop / cont in rmctl.c) halfway through a kernel, and halfway through launching a string of short kernels,
// are the results still exactly correct?
//
// Usage: pausecheck <output file> <start time, unix seconds> <long kernel target seconds> <short kernel phase target seconds>
//   long kernel phase: 752 blocks × 256 threads, each thread advances its own LCG state by ITERS steps (one launch, fills all SMs).
//   short kernel phase: the same thread count, K short kernels launched back to back (about 20 µs each), each advancing IT2 steps.
//   ITERS / K are first calibrated to the target seconds before the run. Afterwards the CPU checks each thread with the LCG jump-ahead formula and outputs the number of mismatched threads.
// Output: "calib ...", "phase <name> <host start ns> <host end ns>", "verify <name> bad <mismatches> of <threads>".
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <thread>
#include <chrono>
#include <cuda_runtime.h>

#define NB 752
#define NT 256
#define N (NB * NT)
#define LA 1664525u
#define LC 1013904223u

#define CK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { fprintf(stderr, "%s: %s\n", #x, cudaGetErrorString(e)); exit(1); } } while (0)

__global__ void lcg(unsigned int *x, unsigned long long iters) {
  unsigned int i = blockIdx.x * blockDim.x + threadIdx.x;
  unsigned int v = x[i];
  for (unsigned long long k = 0; k < iters; k++) v = v * LA + LC;
  x[i] = v;
}

static unsigned long long host_ns() {
  timespec t; clock_gettime(CLOCK_MONOTONIC_RAW, &t);
  return (unsigned long long)t.tv_sec * 1000000000ull + t.tv_nsec;
}

// apply x -> a*x + c n times, mod 2^32
static unsigned int jump(unsigned int x, unsigned long long n) {
  unsigned int A = 1, C = 0, a = LA, c = LC;
  while (n) {
    if (n & 1) { A = A * a; C = C * a + c; }
    c = c * a + c; a = a * a;  // (a,c)∘(a,c)
    n >>= 1;
  }
  return A * x + C;
}

static unsigned int seed(unsigned int i) { return i * 2654435761u + 1u; }

static void reset(unsigned int *d, unsigned int *h) {
  for (unsigned int i = 0; i < N; i++) h[i] = seed(i);
  CK(cudaMemcpy(d, h, sizeof(unsigned int) * N, cudaMemcpyHostToDevice));
}

static double timed(unsigned int *d, unsigned long long iters, int reps) {
  CK(cudaDeviceSynchronize());
  unsigned long long a = host_ns();
  for (int r = 0; r < reps; r++) lcg<<<NB, NT>>>(d, iters);
  CK(cudaDeviceSynchronize());
  return (host_ns() - a) * 1e-9;
}

int main(int argc, char **argv) {
  if (argc != 5) { fprintf(stderr, "see the header comment in the source for usage\n"); return 2; }
  FILE *f = fopen(argv[1], "w");
  double start_at = atof(argv[2]), long_s = atof(argv[3]), short_s = atof(argv[4]);
  unsigned int *d, *h = (unsigned int *)malloc(sizeof(unsigned int) * N);
  CK(cudaMalloc(&d, sizeof(unsigned int) * N));
  reset(d, h);
  // calibrate: time per step of the long kernel; short kernels take about 20 µs each
  timed(d, 1 << 16, 1);
  double t1 = timed(d, 1 << 20, 1);
  unsigned long long iters = (unsigned long long)(long_s / t1 * (1 << 20));
  unsigned long long it2 = (unsigned long long)(20e-6 / t1 * (1 << 20));
  if (it2 < 1) it2 = 1;
  double tk = timed(d, it2, 200) / 200;
  unsigned long long nk = (unsigned long long)(short_s / tk);
  fprintf(f, "calib step_ns %.4f iters %llu it2 %llu short_kernel_us %.1f nk %llu\n", t1 / (1 << 20) * 1e9, iters, it2,
          tk * 1e6, nk);
  fflush(f);

  for (;;) {
    timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
    if (ts.tv_sec + ts.tv_nsec * 1e-9 >= start_at) break;
    std::this_thread::sleep_for(std::chrono::microseconds(200));
  }
  int bad_total = 0;
  for (int phase = 0; phase < 2; phase++) {
    reset(d, h);
    unsigned long long a = host_ns(), steps;
    if (phase == 0) { lcg<<<NB, NT>>>(d, iters); steps = iters; }
    else { for (unsigned long long k = 0; k < nk; k++) lcg<<<NB, NT>>>(d, it2); steps = it2 * nk; }
    CK(cudaGetLastError());
    CK(cudaDeviceSynchronize());
    unsigned long long b = host_ns();
    CK(cudaMemcpy(h, d, sizeof(unsigned int) * N, cudaMemcpyDeviceToHost));
    int bad = 0;
    for (unsigned int i = 0; i < N; i++) bad += h[i] != jump(seed(i), steps);
    bad_total += bad;
    const char *name = phase == 0 ? "long" : "short";
    fprintf(f, "phase %s %llu %llu\n", name, a, b);
    fprintf(f, "verify %s bad %d of %d\n", name, bad, N);
    fflush(f);
  }
  fclose(f);
  return bad_total ? 1 : 0;
}

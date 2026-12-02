// Several programs sharing one GPU: taking turns (time slices)
//
// Within one program, work on different streams can occupy different SMs at the same time.
// But by default, two different programs (processes) cannot use one GPU at the same time: the
// driver makes them take turns owning the whole GPU, a short stretch each, called a "time slice".
// While it is someone else's turn, your kernel is paused entirely; you do not get even one SM.
// What you will see: run alone, it is almost never paused; run two copies at the same time
// (./timeslice & ./timeslice), and each is paused about half the time.
//
// Build: nvcc -O2 -o timeslice timeslice.cu   (common.h is beside it)
#include "common.h"

// 1 thread is enough: when paused, everything the program has on the GPU stops together.
// It keeps reading the GPU clock. If too much time passes between two reads, the GPU was
// running someone else in between.
__global__ void watch(unsigned long long total_ns, unsigned long long gap_ns,
                      unsigned long long* out) {
  unsigned long long start = globaltimer(), last = start;
  unsigned long long paused_times = 0, paused_ns = 0, longest = 0;
  while (last - start < total_ns) {
    unsigned long long now = globaltimer();
    if (now - last > gap_ns) {  // two reads are normally only tens of nanoseconds apart
      paused_times++;
      paused_ns += now - last;
      longest = max(longest, now - last);
    }
    last = now;
  }
  out[0] = paused_times;
  out[1] = paused_ns;
  out[2] = longest;
  out[3] = last - start;  // how long we actually watched
}

int main() {
  unsigned long long *d_out, h[4];
  CHECK(cudaMalloc(&d_out, sizeof(h)));
  watch<<<1, 1>>>(2000000000ull, 20000, d_out);  // watch for 2 s; a gap over 20 us counts as paused
  CHECK_LAUNCH();
  CHECK(cudaMemcpy(h, d_out, sizeof(h), cudaMemcpyDeviceToHost));

  printf("  watched for 2 s: paused %llu times, %.0f ms in total (%.0f%%), longest %.2f ms\n",
         h[0], h[1] / 1e6, 100.0 * h[1] / h[3], h[2] / 1e6);
  if (h[0] == 0)
    note("never paused: we are alone on this GPU. Try running two copies at the same time");
  else
    note("paused every few milliseconds: the GPU was given to another program. With two copies running, each gets only about half");
}

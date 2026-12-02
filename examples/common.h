// common.h: small helpers for the .cu examples.
#pragma once
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cuda_runtime.h>   // the CUDA runtime: cudaMalloc, cudaMemcpy and the rest

// ---------- Error checks ----------
// Almost every CUDA call returns an error code (cudaError_t), cudaSuccess on success.
// Unchecked, a program carries on after an error and its results stop making sense.
// Usage: CHECK(cudaMalloc(...));  on error, prints the file, line, the call and the reason, then exits.
// (#call turns the code in the parentheses into a string; do { } while (0) lets the macro be used as one statement.)
#define CHECK(call)                                                        \
  do {                                                                     \
    cudaError_t err_ = (call);                                             \
    if (err_ != cudaSuccess) {                                             \
      fprintf(stderr, "error %s:%d  %s  ->  %s\n", __FILE__, __LINE__, #call, \
              cudaGetErrorString(err_));                                   \
      exit(1);                                                             \
    }                                                                      \
  } while (0)

// A <<<>>> kernel launch returns nothing; ask cudaGetLastError() afterwards whether it failed.
#define CHECK_LAUNCH() CHECK(cudaGetLastError())

// ---------- Two registers read from the GPU ----------
// __device__: this function runs on the GPU and is called only from GPU code.
// asm(...) writes one PTX instruction directly; "=r" puts the result in a 32-bit register, "=l" in a 64-bit one.

// The SM the current thread is running on (an SM is one of the GPU's compute units).
__device__ __forceinline__ unsigned smid() {
  unsigned id;
  asm volatile("mov.u32 %0, %%smid;" : "=r"(id));
  return id;
}

// The GPU's nanosecond clock. Every SM sees the same clock, so times taken by different threads compare.
__device__ __forceinline__ unsigned long long globaltimer() {
  unsigned long long t;
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
  return t;
}

// ---------- Printing ----------
// A numbered heading per step: step("...") prints [1] ..., [2] ...
inline void step(const char* fmt, ...) {
  static int n = 0;
  va_list ap;
  va_start(ap, fmt);
  printf("\n[%d] ", ++n);
  vprintf(fmt, ap);
  printf("\n");
  va_end(ap);
}

// What the output shows: note("...") prints "  -> ..."
inline void note(const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  printf("  -> ");
  vprintf(fmt, ap);
  printf("\n");
  va_end(ap);
}

// GPU memory in use on the whole card, other programs included.
// A program that starts using the GPU already holds a few hundred MiB for CUDA itself, so this never starts at 0.
inline void print_mem(const char* when) {
  size_t free_b, total_b;
  CHECK(cudaMemGetInfo(&free_b, &total_b));
  printf("  GPU memory used %6.0f MiB of %.0f MiB   (%s)\n",
         (total_b - free_b) / 1048576.0, total_b / 1048576.0, when);
}

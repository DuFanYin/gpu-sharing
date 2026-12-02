// E2: cost of CUDA VMM operations (the lend / return granularity of elastic memory depends on it).
// Usage: vmmbench <mode> [args]
//   gran                         print the allocation granularity
//   ops <size_mib> <page_mib> <reps>
//       a region of size, split into several physical handles of page size:
//       time (µs) of each of reserve / create / map / setaccess / touch (write it all once) / unmap / release, median over reps repeats
//   interfere <size_mib> <page_mib> <seconds>
//       a memory-bound kernel runs continuously on one stream (copying a 4 GiB buffer) while another thread repeatedly does map -> setaccess -> unmap -> release on a region of size;
//       outputs the kernel bandwidth (with / without the map loop) and the time distribution of the map loop
//   export <page_mib> <n>        time of create / export / import (same process) for POSIX_FD exportable handles
#include <cuda.h>
#include <cuda_runtime.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#define CK(x)                                                                    \
  do {                                                                           \
    CUresult r_ = (x);                                                           \
    if (r_ != CUDA_SUCCESS) {                                                    \
      const char* s_;                                                            \
      cuGetErrorString(r_, &s_);                                                 \
      fprintf(stderr, "%s:%d %s -> %s\n", __FILE__, __LINE__, #x, s_);           \
      exit(1);                                                                   \
    }                                                                            \
  } while (0)

static double now_us() {
  return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
static double median(std::vector<double> v) {
  std::sort(v.begin(), v.end());
  return v[v.size() / 2];
}

static CUdevice dev;
static CUcontext ctx;

static CUmemAllocationProp prop(bool exportable) {
  CUmemAllocationProp p = {};
  p.type = CU_MEM_ALLOCATION_TYPE_PINNED;
  p.location.type = CU_MEM_LOCATION_TYPE_DEVICE;
  p.location.id = 0;
  if (exportable) p.requestedHandleTypes = CU_MEM_HANDLE_TYPE_POSIX_FILE_DESCRIPTOR;
  return p;
}

__global__ void touch_kernel(unsigned long long* p, size_t n) {
  size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x;
  size_t stride = (size_t)gridDim.x * blockDim.x;
  for (; i < n; i += stride) p[i] = i;
}

__global__ void copy_kernel(const float4* __restrict__ a, float4* __restrict__ b, size_t n) {
  size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x;
  size_t stride = (size_t)gridDim.x * blockDim.x;
  for (; i < n; i += stride) b[i] = a[i];
}

struct Region {
  CUdeviceptr va = 0;
  size_t size = 0, page = 0;
  std::vector<CUmemGenericAllocationHandle> h;
};

// returns the time of each phase (µs)
static void cycle(size_t size, size_t page, bool touch, double* t) {
  Region r;
  r.size = size;
  r.page = page;
  double t0 = now_us();
  CK(cuMemAddressReserve(&r.va, size, 0, 0, 0));
  double t1 = now_us();
  CUmemAllocationProp p = prop(false);
  for (size_t off = 0; off < size; off += page) {
    CUmemGenericAllocationHandle h;
    CK(cuMemCreate(&h, page, &p, 0));
    r.h.push_back(h);
  }
  double t2 = now_us();
  for (size_t i = 0; i < r.h.size(); i++) CK(cuMemMap(r.va + i * page, page, 0, r.h[i], 0));
  double t3 = now_us();
  CUmemAccessDesc ad = {};
  ad.location.type = CU_MEM_LOCATION_TYPE_DEVICE;
  ad.location.id = 0;
  ad.flags = CU_MEM_ACCESS_FLAGS_PROT_READWRITE;
  CK(cuMemSetAccess(r.va, size, &ad, 1));
  double t4 = now_us();
  double t5 = t4;
  if (touch) {
    size_t n = size / 8;
    touch_kernel<<<1024, 256>>>((unsigned long long*)r.va, n);
    cudaDeviceSynchronize();
    t5 = now_us();
  }
  CK(cuMemUnmap(r.va, size));
  double t6 = now_us();
  for (auto h : r.h) CK(cuMemRelease(h));
  double t7 = now_us();
  CK(cuMemAddressFree(r.va, size));
  t[0] = t1 - t0;  // reserve
  t[1] = t2 - t1;  // create
  t[2] = t3 - t2;  // map
  t[3] = t4 - t3;  // setaccess
  t[4] = t5 - t4;  // touch
  t[5] = t6 - t5;  // unmap
  t[6] = t7 - t6;  // release
}

int main(int argc, char** argv) {
  if (argc < 2) return 1;
  CK(cuInit(0));
  CK(cuDeviceGet(&dev, 0));
  cudaSetDevice(0);
  cudaFree(0);
  CK(cuCtxGetCurrent(&ctx));
  char name[128];
  cuDeviceGetName(name, sizeof(name), dev);
  int maj, min;
  cuDeviceGetAttribute(&maj, CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MAJOR, dev);
  cuDeviceGetAttribute(&min, CU_DEVICE_ATTRIBUTE_COMPUTE_CAPABILITY_MINOR, dev);
  int drv;
  cuDriverGetVersion(&drv);
  fprintf(stderr, "device: %s sm_%d%d driver API %d\n", name, maj, min, drv);
  std::string mode = argv[1];
  const size_t MiB = 1 << 20;

  if (mode == "gran") {
    CUmemAllocationProp p = prop(false);
    size_t g0, g1;
    CK(cuMemGetAllocationGranularity(&g0, &p, CU_MEM_ALLOC_GRANULARITY_MINIMUM));
    CK(cuMemGetAllocationGranularity(&g1, &p, CU_MEM_ALLOC_GRANULARITY_RECOMMENDED));
    printf("granularity min %zu KiB recommended %zu KiB\n", g0 >> 10, g1 >> 10);
    return 0;
  }
  if (mode == "ops") {
    size_t size = atol(argv[2]) * MiB, page = atol(argv[3]) * MiB;
    int reps = atoi(argv[4]);
    double t[7];
    cycle(size, page, true, t);  // warmup
    std::vector<std::vector<double>> v(7);
    for (int i = 0; i < reps; i++) {
      cycle(size, page, true, t);
      for (int k = 0; k < 7; k++) v[k].push_back(t[k]);
    }
    const char* names[] = {"reserve", "create", "map", "setaccess", "touch", "unmap", "release"};
    printf("{\"size_mib\": %zu, \"page_mib\": %zu, \"pages\": %zu", size / MiB, page / MiB, size / page);
    for (int k = 0; k < 7; k++) printf(", \"%s_us\": %.1f", names[k], median(v[k]));
    double grow = median(v[1]) + median(v[2]) + median(v[3]), shrink = median(v[5]) + median(v[6]);
    printf(", \"grow_us\": %.1f, \"shrink_us\": %.1f, \"grow_gbps\": %.1f}\n", grow, shrink, size / grow / 1e3);
    return 0;
  }
  if (mode == "interfere") {
    size_t size = atol(argv[2]) * MiB, page = atol(argv[3]) * MiB;
    double secs = atof(argv[4]);
    size_t nbytes = 4ull << 30, n = nbytes / sizeof(float4);
    float4 *a, *b;
    cudaMalloc(&a, nbytes);
    cudaMalloc(&b, nbytes);
    cudaMemset(a, 1, nbytes);
    cudaStream_t s;
    cudaStreamCreateWithFlags(&s, cudaStreamNonBlocking);
    auto bw = [&](double dur, std::atomic<bool>* mapping) {
      int iters = 0;
      double t0 = now_us();
      while (now_us() - t0 < dur * 1e6) {
        copy_kernel<<<2048, 256, 0, s>>>(a, b, n);
        cudaStreamSynchronize(s);
        iters++;
      }
      double el = (now_us() - t0) / 1e6;
      return 2.0 * nbytes * iters / el / 1e9;
    };
    double base = bw(secs, nullptr);
    std::atomic<bool> stop{false};
    std::vector<double> lat;
    std::thread th([&] {
      CK(cuCtxSetCurrent(ctx));
      double t[7];
      while (!stop) {
        double t0 = now_us();
        cycle(size, page, false, t);
        lat.push_back(now_us() - t0);
      }
    });
    double loaded = bw(secs, nullptr);
    stop = true;
    th.join();
    std::sort(lat.begin(), lat.end());
    printf("{\"size_mib\": %zu, \"page_mib\": %zu, \"copy_gbps_alone\": %.1f, \"copy_gbps_with_map_loop\": %.1f, "
           "\"slowdown_pct\": %.2f, \"cycles\": %zu, \"cycle_p50_us\": %.1f, \"cycle_p99_us\": %.1f}\n",
           size / MiB, page / MiB, base, loaded, 100 * (1 - loaded / base), lat.size(), lat[lat.size() / 2],
           lat[lat.size() * 99 / 100]);
    return 0;
  }
  if (mode == "export") {
    size_t page = atol(argv[2]) * MiB;
    int n = atoi(argv[3]);
    CUmemAllocationProp p = prop(true);
    std::vector<double> c, e, im;
    for (int i = 0; i < n; i++) {
      CUmemGenericAllocationHandle h, h2;
      double t0 = now_us();
      CK(cuMemCreate(&h, page, &p, 0));
      double t1 = now_us();
      int fd;
      CK(cuMemExportToShareableHandle(&fd, h, CU_MEM_HANDLE_TYPE_POSIX_FILE_DESCRIPTOR, 0));
      double t2 = now_us();
      CK(cuMemImportFromShareableHandle(&h2, (void*)(long)fd, CU_MEM_HANDLE_TYPE_POSIX_FILE_DESCRIPTOR));
      double t3 = now_us();
      c.push_back(t1 - t0);
      e.push_back(t2 - t1);
      im.push_back(t3 - t2);
      close(fd);
      cuMemRelease(h2);
      cuMemRelease(h);
    }
    printf("{\"page_mib\": %zu, \"create_us\": %.1f, \"export_us\": %.1f, \"import_us\": %.1f}\n", page / MiB,
           median(c), median(e), median(im));
    return 0;
  }
  return 1;
}

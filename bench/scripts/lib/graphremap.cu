// E3: can the memory a CUDA graph uses be "returned and then taken back"?
// Simulates a graph's private pool: the kernels in the graph write intermediate results into a VMM region (scratch), then read them back to compute the output.
// Each round: replay -> check output -> unmap + release scratch's physical pages (the memory really goes back to the driver) -> someone else borrows this memory (cudaMalloc then free)
//      -> create + map + setaccess new physical pages at the same VA -> replay with a new input -> check.
// Usage: graphremap <scratch_mib> <page_mib> <rounds>
//       graphremap fault <scratch_mib>      <- replay without remapping (an illegal address is expected; used to confirm where the danger is)
#include <cuda.h>
#include <cuda_runtime.h>

#include <algorithm>
#include <cmath>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#define CK(x)                                                                            \
  do {                                                                                   \
    CUresult r_ = (x);                                                                   \
    if (r_ != CUDA_SUCCESS) {                                                            \
      const char* s_;                                                                    \
      cuGetErrorString(r_, &s_);                                                         \
      fprintf(stderr, "%s:%d %s -> %s\n", __FILE__, __LINE__, #x, s_);                   \
      exit(1);                                                                           \
    }                                                                                    \
  } while (0)
#define CR(x)                                                                            \
  do {                                                                                   \
    cudaError_t e_ = (x);                                                                \
    if (e_ != cudaSuccess) {                                                             \
      fprintf(stderr, "%s:%d %s -> %s\n", __FILE__, __LINE__, #x, cudaGetErrorString(e_)); \
      exit(2);                                                                           \
    }                                                                                    \
  } while (0)

static double now_us() {
  return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// scratch[i] = in[i % n] * 3 + i;   out[j] = sum over k of scratch[j + k*n] (n = input length)
__global__ void produce(const float* in, float* scratch, size_t n, size_t m) {
  for (size_t i = blockIdx.x * (size_t)blockDim.x + threadIdx.x; i < m; i += (size_t)gridDim.x * blockDim.x)
    scratch[i] = in[i % n] * 3.0f + (float)(i % 1000);
}
__global__ void consume(const float* scratch, float* out, size_t n, size_t m) {
  for (size_t j = blockIdx.x * (size_t)blockDim.x + threadIdx.x; j < n; j += (size_t)gridDim.x * blockDim.x) {
    float s = 0;
    for (size_t k = j; k < m; k += n) s += scratch[k];
    out[j] = s;
  }
}

struct Phys {
  std::vector<CUmemGenericAllocationHandle> h;
};
static CUmemAllocationProp prop() {
  CUmemAllocationProp p = {};
  p.type = CU_MEM_ALLOCATION_TYPE_PINNED;
  p.location.type = CU_MEM_LOCATION_TYPE_DEVICE;
  p.location.id = 0;
  return p;
}
static void map_all(CUdeviceptr va, size_t size, size_t page, Phys& ph) {
  CUmemAllocationProp p = prop();
  for (size_t off = 0; off < size; off += page) {
    CUmemGenericAllocationHandle h;
    CK(cuMemCreate(&h, page, &p, 0));
    CK(cuMemMap(va + off, page, 0, h, 0));
    ph.h.push_back(h);
  }
  CUmemAccessDesc ad = {};
  ad.location.type = CU_MEM_LOCATION_TYPE_DEVICE;
  ad.location.id = 0;
  ad.flags = CU_MEM_ACCESS_FLAGS_PROT_READWRITE;
  CK(cuMemSetAccess(va, size, &ad, 1));
}
static void unmap_all(CUdeviceptr va, size_t size, Phys& ph) {
  CK(cuMemUnmap(va, size));
  for (auto h : ph.h) CK(cuMemRelease(h));
  ph.h.clear();
}

int main(int argc, char** argv) {
  const size_t MiB = 1 << 20;
  bool fault = argc > 1 && std::string(argv[1]) == "fault";
  size_t scratch = atol(argv[fault ? 2 : 1]) * MiB;
  size_t page = fault ? scratch : atol(argv[2]) * MiB;
  int rounds = fault ? 1 : atoi(argv[3]);
  CR(cudaSetDevice(0));
  CR(cudaFree(0));
  CK(cuInit(0));
  size_t n = 1 << 20, m = scratch / sizeof(float);
  float *in, *out;
  CR(cudaMalloc(&in, n * 4));
  CR(cudaMalloc(&out, n * 4));
  CUdeviceptr va;
  CK(cuMemAddressReserve(&va, scratch, 0, 0, 0));
  Phys ph;
  map_all(va, scratch, page, ph);
  float* sc = (float*)va;

  cudaStream_t s;
  CR(cudaStreamCreateWithFlags(&s, cudaStreamNonBlocking));
  cudaGraph_t g;
  cudaGraphExec_t ge;
  CR(cudaStreamBeginCapture(s, cudaStreamCaptureModeGlobal));
  produce<<<1024, 256, 0, s>>>(in, sc, n, m);
  consume<<<1024, 256, 0, s>>>(sc, out, n, m);
  CR(cudaStreamEndCapture(s, &g));
  CR(cudaGraphInstantiate(&ge, g, 0));

  std::vector<float> hin(n), hout(n), ref(n);
  auto check = [&](int seed) {
    for (size_t i = 0; i < n; i++) hin[i] = (float)((i * 7 + seed) % 97) * 0.01f;
    CR(cudaMemcpy(in, hin.data(), n * 4, cudaMemcpyHostToDevice));
    CR(cudaGraphLaunch(ge, s));
    CR(cudaStreamSynchronize(s));
    CR(cudaMemcpy(hout.data(), out, n * 4, cudaMemcpyDeviceToHost));
    // CPU reference
    for (size_t j = 0; j < n; j++) {
      double acc = 0;
      for (size_t k = j; k < m; k += n) acc += (double)(hin[k % n] * 3.0f + (float)(k % 1000));
      ref[j] = (float)acc;
    }
    double maxrel = 0;
    for (size_t j = 0; j < n; j++) maxrel = std::max(maxrel, (double)fabsf(hout[j] - ref[j]) / (fabs(ref[j]) + 1e-3));
    return maxrel;
  };
  printf("{\"event\": \"baseline\", \"maxrel\": %.2e}\n", check(0));

  if (fault) {
    unmap_all(va, scratch, ph);
    printf("{\"event\": \"replay_while_unmapped\"}\n");
    fflush(stdout);
    cudaError_t e = cudaGraphLaunch(ge, s);
    if (e == cudaSuccess) e = cudaStreamSynchronize(s);
    printf("{\"event\": \"result\", \"error\": \"%s\"}\n", cudaGetErrorString(e));
    return 0;
  }

  std::vector<double> rel_us, acq_us, replay_us;
  double worst = 0;
  size_t free0, total;
  for (int r = 0; r < rounds; r++) {
    double t0 = now_us();
    unmap_all(va, scratch, ph);
    double t1 = now_us();
    size_t f1;
    cuMemGetInfo(&f1, &total);
    // someone else borrows this memory and gives it back
    void* borrow;
    CR(cudaMalloc(&borrow, scratch));
    CR(cudaMemset(borrow, 0xab, scratch));
    CR(cudaDeviceSynchronize());
    CR(cudaFree(borrow));
    double t2 = now_us();
    map_all(va, scratch, page, ph);
    double t3 = now_us();
    double rel = check(r + 1);
    double t4 = now_us();
    worst = std::max(worst, rel);
    rel_us.push_back(t1 - t0);
    acq_us.push_back(t3 - t2);
    replay_us.push_back(t4 - t3);
    if (r == 0) {
      cuMemGetInfo(&free0, &total);
      printf("{\"event\": \"freed_while_released_mib\", \"value\": %.0f}\n", ((double)f1 - (double)free0) / MiB);
    }
  }
  auto med = [](std::vector<double> v) {
    std::sort(v.begin(), v.end());
    return v[v.size() / 2];
  };
  printf("{\"event\": \"rounds\", \"scratch_mib\": %zu, \"page_mib\": %zu, \"rounds\": %d, \"worst_maxrel\": %.2e, "
         "\"release_us\": %.1f, \"reacquire_us\": %.1f, \"replay_and_check_us\": %.1f}\n",
         scratch / MiB, page / MiB, rounds, worst, med(rel_us), med(acq_us), med(replay_us));
  return 0;
}

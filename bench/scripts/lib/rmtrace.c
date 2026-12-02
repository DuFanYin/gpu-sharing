// LD_PRELOAD shim: records the RM calls related to time slices that the CUDA user-space library (libcuda) makes to the NVIDIA driver.
//   - channel group (TSG, class 0xa06c) allocation: records the handle, and right away queries GET_TIMESLICE / GET_INTERLEAVE_LEVEL itself on the same handle
//     (these are the values the kernel module records on the CPU side; this GPU is scheduled by GSP firmware, so what really reaches the hardware must be measured)
//   - every class 0xa06c control (SET_TIMESLICE 0xa06c0103, SET_INTERLEAVE_LEVEL 0xa06c0107 ...): command number and the first 16 bytes of parameters
//   - NV2080_CTRL_CMD_GPU_GET_COMPUTE_POLICY_CONFIG (0x20800195): whether libcuda reads the compute policy
//   - all other allocations are only counted (by class) and printed at exit
// RMTRACE_TIMESLICE_US=<µs>: rewrite the SET_TIMESLICE that libcuda sends to this value (SET_TIMESLICE needs no privileges; it is a process's setting for its own
//   TSG); after rewriting, GET once more to confirm the value the driver accepted.
// Struct layouts come from nvos.h / nv_escape.h / ctrla06c.h in open-gpu-kernel-modules.
// Build: gcc -O2 -shared -fPIC -o rmtrace.so rmtrace.c -ldl   Output: $RMTRACE_LOG (default stderr)
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

typedef struct { uint32_t hClient, hObject, cmd, flags; uint64_t params; uint32_t paramsSize, status; } NVOS54;
typedef struct { uint32_t hRoot, hParent, hNew, hClass; uint64_t pAlloc, pRights; uint32_t paramsSize, flags, status; } NVOS64;
#define ESC_CONTROL 0x2A
#define ESC_ALLOC 0x2B

static int (*real_ioctl)(int, unsigned long, ...);
static FILE *logf_;
static uint32_t classes[64], counts[64];
static int ncls;

static void init(void) {
  if (real_ioctl) return;
  real_ioctl = dlsym(RTLD_NEXT, "ioctl");
  const char *p = getenv("RMTRACE_LOG");
  logf_ = p ? fopen(p, "a") : stderr;
  if (!logf_) logf_ = stderr;
  setvbuf(logf_, NULL, _IOLBF, 0);
}

static void hex(const void *p, uint32_t n) {
  const unsigned char *b = p;
  for (uint32_t i = 0; i < n && i < 16; i++) fprintf(logf_, "%02x", b[i]);
}

static int control(int fd, unsigned long req, uint32_t hc, uint32_t ho, uint32_t cmd, void *params, uint32_t size) {
  NVOS54 c = {hc, ho, cmd, 0, (uint64_t)(uintptr_t)params, size, 0};
  int r = real_ioctl(fd, (req & ~(0xffUL)) | ESC_CONTROL, &c);  // direction / type bits reuse the captured alloc request; only the number changes
  return r ? -1 : (int)c.status;
}

int ioctl(int fd, unsigned long req, ...) {
  va_list ap; va_start(ap, req); void *arg = va_arg(ap, void *); va_end(ap);
  init();
  unsigned nr = req & 0xff, type = (req >> 8) & 0xff;
  uint64_t asked = 0; int rewrote = 0;
  if (type == 'F' && arg && nr == ESC_CONTROL && ((req >> 16) & 0x3fff) >= sizeof(NVOS54)) {
    NVOS54 *c = arg; const char *ov = getenv("RMTRACE_TIMESLICE_US");
    if (c->cmd == 0xa06c0103 && c->params && c->paramsSize == 8) {
      asked = *(uint64_t *)(uintptr_t)c->params;
      if (ov && *ov) { *(uint64_t *)(uintptr_t)c->params = strtoull(ov, NULL, 10); rewrote = 1; }
    }
  }
  int r = real_ioctl(fd, req, arg);
  if (type != 'F' || !arg) return r;
  if (nr == ESC_ALLOC && ((req >> 16) & 0x3fff) >= sizeof(NVOS64)) {
    NVOS64 *a = arg;
    int i; for (i = 0; i < ncls && classes[i] != a->hClass; i++);
    if (i == ncls && ncls < 64) { classes[ncls++] = a->hClass; }
    if (i < 64) counts[i]++;
    if (a->hClass == 0xa06c && r == 0 && a->status == 0) {
      uint64_t ts = 0; uint32_t il = 0xffffffff;
      unsigned long creq = (req & ~((0x3fffUL << 16) | 0xffUL)) | ((unsigned long)sizeof(NVOS54) << 16);
      int s1 = control(fd, creq, a->hRoot, a->hNew, 0xa06c0104, &ts, 8);
      int s2 = control(fd, creq, a->hRoot, a->hNew, 0xa06c0108, &il, 4);
      fprintf(logf_, "pid %d alloc TSG h=%#x parent=%#x; GET_TIMESLICE st=%d %llu us; GET_INTERLEAVE st=%d %u\n",
              getpid(), a->hNew, a->hParent, s1, (unsigned long long)ts, s2, il);
    }
  } else if (nr == ESC_CONTROL && ((req >> 16) & 0x3fff) >= sizeof(NVOS54)) {
    NVOS54 *c = arg;
    if ((c->cmd >> 16) == 0xa06c || c->cmd == 0x20800195) {
      fprintf(logf_, "pid %d control %#x h=%#x size=%u status=%u params=", getpid(), c->cmd, c->hObject, c->paramsSize, c->status);
      if (c->params) hex((void *)(uintptr_t)c->params, c->paramsSize);
      if (c->cmd == 0xa06c0103) {
        uint64_t ts = 0;
        int s = control(fd, req, c->hClient, c->hObject, 0xa06c0104, &ts, 8);
        fprintf(logf_, " SET_TIMESLICE libcuda asked %llu us%s; GET afterwards st=%d %llu us", (unsigned long long)asked,
                rewrote ? " (rewritten)" : "", s, (unsigned long long)ts);
      }
      fprintf(logf_, "\n");
    }
  }
  return r;
}

__attribute__((destructor)) static void fini(void) {
  if (!logf_) return;
  fprintf(logf_, "pid %d alloc classes:", getpid());
  for (int i = 0; i < ncls; i++) fprintf(logf_, " %#x×%u", classes[i], counts[i]);
  fprintf(logf_, "\n");
}

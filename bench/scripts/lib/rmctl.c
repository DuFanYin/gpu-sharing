// LD_PRELOAD shim: controls this process's scheduling on the GPU from outside the process, with no privileges and no driver changes.
//
// How it works: libcuda allocates channel groups (TSG, class 0xa06c) from the NVIDIA driver through ioctl, then sends RM controls on the TSG handle.
// This shim intercepts ioctl, records (fd, hClient, hTSG) for every TSG of this process, and starts a control thread that reads commands from the named pipe $RMCTL_FIFO
// and sends the following RM controls to those TSGs (public interfaces in the driver's open-source header ctrla06c.h; in the 610.43.02 export table the first four are marked NON_PRIVILEGED):
//   stop            GPFIFO_SCHEDULE(0xa06c0101) bEnable=0. The header says it removes the TSG from the runlist and disables it;
//                   on 610 + GSP we measured that it returns success but has no effect (20261106-023139-23-pause)
//   cont            GPFIFO_SCHEDULE bEnable=1 (libcuda sends exactly 01 00 00 when it enables scheduling itself)
//   preempt         PREEMPT(0xa06c0105) bWait=1: switch the TSG off the GPU at once (it takes part in rotation as usual afterwards)
//   ts <µs>         SET_TIMESLICE(0xa06c0103)
//   il <0|1|2>      SET_INTERLEAVE_LEVEL(0xa06c0107), needs CAP_SYS_NICE on 610
//   rt <0|1>        MAKE_REALTIME(0xa06c0110), needs CAP_SYS_NICE
//   raw <cmd> <hex> any class 0xa06c control, parameters given as hex bytes
// A command may be followed by "@<index>" to act only on that TSG (in allocation order, from 0); by default it acts on all.
// Each command writes one log line to $RMCTL_LOG (default stderr):
//   "cmd <name> issue_ns <CLOCK_REALTIME> ret_ns <...> tsg <i> h=<handle> st=<RM status> r=<ioctl return>"
// Also intercepts RM_FREE, so no more commands go to a TSG after it is freed. When a TSG is allocated, GET_INFO records its hardware TSG ID.
// Build: gcc -O2 -shared -fPIC -o rmctl.so rmctl.c -ldl -lpthread
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

typedef struct { uint32_t hClient, hObject, cmd, flags; uint64_t params; uint32_t paramsSize, status; } NVOS54;
typedef struct { uint32_t hRoot, hParent, hNew, hClass; uint64_t pAlloc, pRights; uint32_t paramsSize, flags, status; } NVOS64;
typedef struct { uint32_t hRoot, hObjectParent, hObjectOld, status; } NVOS00;
#define ESC_FREE 0x29
#define ESC_CONTROL 0x2A
#define ESC_ALLOC 0x2B

typedef struct { int fd, live; unsigned long creq; uint32_t hClient, h, tsgId; } Tsg;
#define MAXT 32
static Tsg tsgs[MAXT];
static int ntsg;
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static int (*real_ioctl)(int, unsigned long, ...);
static FILE *logf_;
static int started;

static uint64_t now_ns(void) {
  struct timespec t; clock_gettime(CLOCK_MONOTONIC_RAW, &t);
  return (uint64_t)t.tv_sec * 1000000000ull + t.tv_nsec;
}

static void init(void) {
  if (real_ioctl) return;
  real_ioctl = dlsym(RTLD_NEXT, "ioctl");
  const char *p = getenv("RMCTL_LOG");
  logf_ = p ? fopen(p, "a") : stderr;
  if (!logf_) logf_ = stderr;
  setvbuf(logf_, NULL, _IOLBF, 0);
}

static int control(Tsg *t, uint32_t cmd, void *params, uint32_t size, int *ret) {
  NVOS54 c = {t->hClient, t->h, cmd, 0, (uint64_t)(uintptr_t)params, size, 0};
  *ret = real_ioctl(t->fd, t->creq, &c);
  return (int)c.status;
}

static void run_cmd(char *line) {
  char name[16] = "", a1[64] = "", a2[512] = "";
  int only = -1;
  char *at = strchr(line, '@');
  if (at) { only = atoi(at + 1); *at = 0; }
  if (sscanf(line, "%15s %63s %511s", name, a1, a2) < 1) return;
  unsigned char buf[256]; uint32_t size = 0, cmd = 0;
  memset(buf, 0, sizeof buf);
  if (!strcmp(name, "stop") || !strcmp(name, "cont")) {
    cmd = 0xa06c0101; size = 3; buf[0] = name[0] == 'c';
  } else if (!strcmp(name, "preempt")) {
    cmd = 0xa06c0105; size = 8; buf[0] = 1;  // bWait=1, bManualTimeout=0, timeoutUs=0
  } else if (!strcmp(name, "ts")) {
    cmd = 0xa06c0103; size = 8; uint64_t v = strtoull(a1, NULL, 10); memcpy(buf, &v, 8);
  } else if (!strcmp(name, "il")) {
    cmd = 0xa06c0107; size = 4; uint32_t v = strtoul(a1, NULL, 10); memcpy(buf, &v, 4);
  } else if (!strcmp(name, "rt")) {
    cmd = 0xa06c0110; size = 1; buf[0] = atoi(a1) != 0;
  } else if (!strcmp(name, "raw")) {
    cmd = strtoul(a1, NULL, 16);
    for (size_t i = 0; a2[2 * i] && a2[2 * i + 1] && i < sizeof buf; i++) {
      unsigned v; sscanf(a2 + 2 * i, "%2x", &v); buf[i] = v; size = i + 1;
    }
    if ((cmd >> 16) != 0xa06c) { fprintf(logf_, "cmd raw rejected: only class 0xa06c allowed, got %#x\n", cmd); return; }
  } else {
    fprintf(logf_, "unknown command %s\n", name); return;
  }
  pthread_mutex_lock(&mu);
  int n = ntsg;
  Tsg local[MAXT]; memcpy(local, tsgs, sizeof(Tsg) * n);
  pthread_mutex_unlock(&mu);
  for (int i = 0; i < n; i++) {
    if (!local[i].live || (only >= 0 && i != only)) continue;
    unsigned char p[256]; memcpy(p, buf, sizeof p);
    int r; uint64_t t0 = now_ns();
    int st = control(&local[i], cmd, p, size, &r);
    uint64_t t1 = now_ns();
    fprintf(logf_, "cmd %s%s%s issue_ns %llu ret_ns %llu tsg %d h=%#x id=%u st=%d r=%d\n", name, a1[0] ? " " : "", a1,
            (unsigned long long)t0, (unsigned long long)t1, i, local[i].h, local[i].tsgId, st, r);
    if (cmd == 0xa06c0103) {  // read back after setting: the value the driver actually accepted (may be truncated)
      uint64_t got = 0; int r2; int st2 = control(&local[i], 0xa06c0104, &got, 8, &r2);
      fprintf(logf_, "  GET_TIMESLICE tsg %d st=%d %llu us\n", i, st2, (unsigned long long)got);
    }
  }
}

static void *ctl_thread(void *arg) {
  // Use read(), not stdio: a thread blocked in fgets holds the FILE lock, and at process exit glibc's stdio cleanup waits on it while it waits on glibc,
  // so the process never exits (this caused the "hang" in the first and second 23-pause runs on 2026-11-06).
  const char *path = arg;
  int fd = open(path, O_RDWR);  // open read-write: with no writer, reads never hit EOF
  if (fd < 0) { fprintf(logf_, "failed to open %s: %s\n", path, strerror(errno)); return NULL; }
  char buf[600]; size_t n = 0;
  for (;;) {
    ssize_t r = read(fd, buf + n, sizeof buf - 1 - n);
    if (r <= 0) { if (r < 0 && errno == EINTR) continue; break; }
    n += r;
    char *nl;
    while ((nl = memchr(buf, '\n', n))) {
      *nl = 0;
      if (buf[0]) run_cmd(buf);
      size_t used = nl - buf + 1;
      memmove(buf, nl + 1, n - used); n -= used;
    }
    if (n == sizeof buf - 1) n = 0;  // drop a line that is too long
  }
  return NULL;
}

int ioctl(int fd, unsigned long req, ...) {
  va_list ap; va_start(ap, req); void *arg = va_arg(ap, void *); va_end(ap);
  init();
  int r = real_ioctl(fd, req, arg);
  unsigned nr = req & 0xff, type = (req >> 8) & 0xff, sz = (req >> 16) & 0x3fff;
  if (type != 'F' || !arg || r != 0) return r;
  if (nr == ESC_ALLOC && sz >= sizeof(NVOS64)) {
    NVOS64 *a = arg;
    if (a->hClass != 0xa06c || a->status != 0) return r;
    unsigned long creq = (req & ~((0x3fffUL << 16) | 0xffUL)) | ((unsigned long)sizeof(NVOS54) << 16) | ESC_CONTROL;
    Tsg t = {fd, 1, creq, a->hRoot, a->hNew, 0xffffffff};
    int rr; int st = control(&t, 0xa06c0106, &t.tsgId, 4, &rr);  // GET_INFO: hardware TSG ID
    pthread_mutex_lock(&mu);
    int i = ntsg < MAXT ? ntsg++ : -1;
    if (i >= 0) tsgs[i] = t;
    int start = !started && getenv("RMCTL_FIFO");
    if (start) started = 1;
    pthread_mutex_unlock(&mu);
    fprintf(logf_, "pid %d tsg %d alloc h=%#x parent=%#x id=%u(GET_INFO st=%d) t_ns %llu\n", getpid(), i, t.h, a->hParent,
            t.tsgId, st, (unsigned long long)now_ns());
    if (start) {
      pthread_t th;
      pthread_create(&th, NULL, ctl_thread, (void *)getenv("RMCTL_FIFO"));
      pthread_detach(th);
    }
  } else if (nr == ESC_FREE && sz >= sizeof(NVOS00)) {
    NVOS00 *f = arg;
    pthread_mutex_lock(&mu);
    for (int i = 0; i < ntsg; i++)
      if (tsgs[i].live && tsgs[i].hClient == f->hRoot && (tsgs[i].h == f->hObjectOld || f->hObjectOld == f->hRoot))
        tsgs[i].live = 0;  // the TSG itself is freed, or the whole client
    pthread_mutex_unlock(&mu);
  }
  return r;
}

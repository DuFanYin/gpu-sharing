"""NVML GPM sampling: one row per GPU every INTERVAL seconds, until killed. Does not need root (when the driver has RmProfilingAdminOnly=1,
nsys GPU metrics need root, GPM does not). Per GPU, not per process.

CSV output (stdout): unix time, GPU, SM active %, SM occupancy %, memory bandwidth utilization %, FP16 utilization %, tensor core utilization %
- SM active: the share of SMs with resident warps; SM occupancy: resident warps as a share of the maximum resident warps.
- utilization.gpu (nvidia-smi) only says "whether any kernel is running"; a kernel that uses only a few SMs still counts as 100%.
"""

import os
import sys
import time

import pynvml as n

INTERVAL = float(os.environ.get("GPM_INTERVAL", "0.1"))
METRICS = [
    n.NVML_GPM_METRIC_SM_UTIL,
    n.NVML_GPM_METRIC_SM_OCCUPANCY,
    n.NVML_GPM_METRIC_DRAM_BW_UTIL,
    n.NVML_GPM_METRIC_FP16_UTIL,
    n.NVML_GPM_METRIC_ANY_TENSOR_UTIL,
]


def main() -> None:
    n.nvmlInit()
    handles = [n.nvmlDeviceGetHandleByIndex(i) for i in range(n.nvmlDeviceGetCount())]
    prev = {}
    for i, h in enumerate(handles):
        prev[i] = n.nvmlGpmSampleAlloc()
        n.nvmlGpmSampleGet(h, prev[i])
    cur = {i: n.nvmlGpmSampleAlloc() for i in prev}
    print("ts,gpu,sm_util,sm_occupancy,dram_bw_util,fp16_util,tensor_util", flush=True)
    while True:
        time.sleep(INTERVAL)
        ts = time.time()
        for i, h in enumerate(handles):
            try:
                n.nvmlGpmSampleGet(h, cur[i])
                mg = n.c_nvmlGpmMetricsGet_t()
                mg.version = n.NVML_GPM_METRICS_GET_VERSION
                mg.numMetrics = len(METRICS)
                mg.sample1, mg.sample2 = prev[i], cur[i]
                for k, m in enumerate(METRICS):
                    mg.metrics[k].metricId = m
                n.nvmlGpmMetricsGet(mg)
                vals = [
                    f"{mg.metrics[k].value:.1f}" if mg.metrics[k].nvmlReturn == 0 else ""
                    for k in range(len(METRICS))
                ]
                print(f"{ts:.3f},{i}," + ",".join(vals), flush=True)
                prev[i], cur[i] = cur[i], prev[i]
            except n.NVMLError as e:  # one failed read does not stop sampling
                print(f"# {ts:.3f} gpu{i} {e}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()

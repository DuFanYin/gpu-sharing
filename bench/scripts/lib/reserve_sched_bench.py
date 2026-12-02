"""CPU scheduler microbenchmark for vllm-omni#10508 (asked for in review on 11-25): the time schedule() takes when one step admits a burst of N short requests.

Uses `_scheduler` from the PR's own tests (the real OmniARScheduler and KV allocator; only the model config is fake), on the CPU in a container.
Two arms: off = no preemption reserve (the same scheduling as main), on = with it (the implementation in the source under test).
For each N: a new scheduler, N requests (16-token prompt, max_tokens 16), enough KV blocks (2 per request at its end),
timing the first schedule() (all N admitted together) and the second (all running, none newly admitted); 1 warm-up, then the median of REPS.
Asserts both arms admit exactly the same set of requests. Prints one line of JSON per N.
Usage: python reserve_sched_bench.py <N,N,...> [REPS]
"""

import json
import statistics
import sys
import time

sys.path.insert(0, ".")
from tests.core.sched import test_omni_recompute_preemption as t  # noqa: E402
from vllm_omni.core.sched import omni_ar_scheduler  # noqa: E402

PROMPT, MAX_TOKENS, BLOCK = 16, 16, 16


def build(n, reserve):
    original = omni_ar_scheduler.install_preemption_reserve
    if not reserve:
        omni_ar_scheduler.install_preemption_reserve = lambda *args: None
    try:
        scheduler = t._scheduler(
            num_blocks=2 * n + 2,
            max_model_len=256,
            max_num_seqs=n,
            max_num_batched_tokens=PROMPT * n,
            block_size=BLOCK,
        )
    finally:
        omni_ar_scheduler.install_preemption_reserve = original
    for i in range(n):
        scheduler.add_request(t._request(f"r{i}", PROMPT, MAX_TOKENS))
    return scheduler


def once(n, reserve):
    scheduler = build(n, reserve)
    t0 = time.perf_counter_ns()
    first = scheduler.schedule()
    t1 = time.perf_counter_ns()
    admitted = sorted(first.num_scheduled_tokens)
    t._step(scheduler, first)
    t2 = time.perf_counter_ns()
    scheduler.schedule()
    t3 = time.perf_counter_ns()
    return (t1 - t0) / 1e3, (t3 - t2) / 1e3, admitted


def main():
    sizes = [int(x) for x in sys.argv[1].split(",")]
    reps = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    for n in sizes:
        row = {"n": n}
        sets = {}
        for arm, reserve in (("off", False), ("on", True)):
            once(n, reserve)  # warm-up
            burst, steady = [], []
            for _ in range(reps):
                b, s, admitted = once(n, reserve)
                burst.append(b)
                steady.append(s)
                sets.setdefault(arm, admitted)
                assert admitted == sets[arm], f"{arm}: admissions differ between repetitions"
            row[f"{arm}_burst_us"] = round(statistics.median(burst), 1)
            row[f"{arm}_steady_us"] = round(statistics.median(steady), 1)
        assert sets["off"] == sets["on"], "the two arms admitted different requests"
        assert len(sets["on"]) == n, f"only {len(sets['on'])} of {n} admitted in one step"
        row["admitted"] = n
        row["burst_added_us"] = round(row["on_burst_us"] - row["off_burst_us"], 1)
        row["burst_ratio"] = round(row["on_burst_us"] / row["off_burst_us"], 2)
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()

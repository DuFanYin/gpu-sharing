"""One-line summary of a vllm bench serve result JSON. Usage: summary.py <bench-*.json> <label>"""

import json
import sys

r = json.load(open(sys.argv[1]))
print(
    f"{sys.argv[2]}: {r['completed']} req · out {r['output_throughput']:.0f} tok/s · "
    f"TTFT p50 {r['median_ttft_ms']:.0f} p99 {r['p99_ttft_ms']:.0f} ms · "
    f"TPOT p50 {r['median_tpot_ms']:.2f} p99 {r['p99_tpot_ms']:.2f} ms · "
    f"ITL p99 {r['p99_itl_ms']:.2f} ms"
)

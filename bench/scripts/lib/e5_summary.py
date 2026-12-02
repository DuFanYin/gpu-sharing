"""E5 summary: per-burst latency of one omni-colocate run (burst mode), plus the elastic controller's lend / return events and a KV timeline for each stage.
Usage: python3 e5_summary.py <local run directory>"""
import glob
import json
import os
import re
import statistics
import sys

d = sys.argv[1]


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))]


# ---- per burst (burst names a48 / b32 / m64; the old format is plain numbers)
bursts = [ln.split() for ln in open(os.path.join(d, "bursts.txt"))] if os.path.exists(os.path.join(d, "bursts.txt")) else []
old = bool(bursts) and bursts[0][2].isdigit()
reqs = {}
if os.path.exists(os.path.join(d, "burst-req.txt")):
    for ln in open(os.path.join(d, "burst-req.txt")):
        m = re.match(r"req (\w+?)-(\d+)([abtu]?): (.*)", ln)
        if not m:
            continue
        tok = m.group(1)[1:] if old else m.group(1)
        kind = m.group(3) or "a"
        m2 = re.match(r"([0-9.]+)s text (\d+) chars audio (\d+) bytes(.*)", m.group(4))
        if m2 and "ERROR" not in m2.group(4) and (int(m2.group(3)) > 0 or (kind == "t" and int(m2.group(2)) > 0)):
            reqs.setdefault(tok, []).append((kind, float(m2.group(1)), int(m2.group(3)), None))
        else:
            err = "preempt" if "preempted" in ln else ("timeout" if "timed out" in ln.lower() else "other")
            reqs.setdefault(tok, []).append((kind, float(m2.group(1)) if m2 else None, 0, err))
print(f"{'burst':>6} {'kind':>4} {'ok':>7} {'fail(preempt/other)':>19} {'wall s':>7} {'p50 s':>7} {'p90 s':>7} {'max s':>7}")
spans = {}
for i in range(0, len(bursts) - 1, 2):
    t0, _, tok = bursts[i]
    t1 = bursts[i + 1][0]
    spans[tok] = (float(t0), float(t1))
    rs = reqs.get(tok, [])
    for kind in sorted({r[0] for r in rs}) or ["a"]:
        rk = [r for r in rs if r[0] == kind]
        ok = [r[1] for r in rk if r[3] is None]
        npre = sum(r[3] == "preempt" for r in rk)
        noth = sum(r[3] not in (None, "preempt") for r in rk)
        lat = f"{pct(ok, .5):7.1f} {pct(ok, .9):7.1f} {max(ok):7.1f}" if ok else ""
        print(f"{tok:>6} {kind:>4} {len(ok):>3}/{len(rk):<3} {npre:>9}/{noth:<9} {float(t1) - float(t0):7.1f} {lat}")

# ---- elastic controller
ev = []
for f in glob.glob(os.path.join(d, "elastic", "*.jsonl")):
    for ln in open(f):
        try:
            ev.append({**json.loads(ln), "_stage": os.path.basename(f).rsplit("-", 1)[0]})
        except Exception:
            pass
ev.sort(key=lambda r: r["t"])
if ev:
    starts = {r["stage"]: r for r in ev if r.get("event") == "start" and "cap" in r}
    for s, r in starts.items():
        print(f"\n{s}: capacity {r['cap']} blocks ({r['kv_gib']} GiB), {r['bpb'] / 1024:.0f} KiB per block, base {r['base']} blocks, floor {r['floor']} blocks, "
              f"{r['segments']} segments, physical chunk {r['chunk_mib']} MiB")
    t0 = min(v[0] for v in spans.values()) if spans else ev[0]["t"]
    print("\nevents (relative to the start of the first burst):")
    for r in ev:
        if r.get("event") in ("s", "vmm_alloc"):
            continue
        extra = {k: v for k, v in r.items() if k not in ("t", "event", "_stage")}
        print(f"  {r['t'] - t0:+8.2f} s {r['_stage']:8s} {r['event']:15s} {json.dumps(extra)[:170]}")
    # blocks and usage of each stage over time (max per burst)
    per = {}
    for f in glob.glob(os.path.join(d, "elastic", "*.jsonl")):
        name = os.path.basename(f).rsplit("-", 1)[0]
        rows = [json.loads(ln) for ln in open(f) if '"event": "s"' in ln]
        if rows:
            per[name] = rows
    if per and spans:
        print(f"\n{'burst':>6} " + " ".join(f"{n + ' blocks max/min':>20} {n + ' used max':>12} {n + ' preempt':>8}" for n in sorted(per)))
        for c, (a, b) in spans.items():
            cols = []
            for n in sorted(per):
                w = [r for r in per[n] if a <= r["t"] <= b]
                if not w:
                    cols.append(f"{'-':>20} {'-':>12} {'-':>8}")
                    continue
                cols.append(f"{max(r['n'] for r in w):>10}/{min(r['n'] for r in w):<9} {max(r['used'] for r in w):>12} "
                            f"{w[-1]['preempted'] - w[0]['preempted']:>8}")
            print(f"{c:>6} " + " ".join(cols))

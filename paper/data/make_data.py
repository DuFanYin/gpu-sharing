"""Generate the paper's CSVs from the run directories (standard library only).
Usage: python3 data/make_data.py <local/gpu-sharing/runs> <output dir> (`make data` passes both)
Which runs belong to which configuration is listed in GROUPS (by run ID suffix)."""
import csv
import glob
import os
import re
import sys

runs_dir, out = sys.argv[1], sys.argv[2]

# configuration name → run ID suffixes (glob)
GROUPS = {
    "static_noadmit": ["*-r2-s3", "*-r2-s3b", "*-r3-s3"],  # S3, no admission control (ablation)
    "static": ["*-r11-sa", "*-r11-sb", "*-r11-sc"],     # S3 (0.70/0.20/0.05) + final Talker admission control (same code as v10; review comment W1)
    "static_oldadmit": ["*-r6-sa", "*-r6-sb", "*-r6-sc"],  # S3 + old admission control (max over the last 32 requests; superseded)
    "static_e72": ["*-r12-eb", "*-r12-ec"],              # 0.72/0.20/0.05 + Code2Wav eager + final admission control: crashed once in three runs (r12-ea); only the two runs that did not crash are here
    "elastic": ["*-r8-ea", "*-r8-eb", "*-r8-ec"],       # elastic v8 + admission control (no I3, no "squeeze")
    "elastic_v9": ["*-r9-ea", "*-r9-eb", "*-r9-ec"],    # v8 + I3 (no cancelling of stale drains, no "squeeze")
    "elastic_i3": ["*-r10-ea", "*-r10-eb", "*-r10-ec"],  # v10 (final): + I3 + cancelling stale drains + "squeeze"
    # extra experiments after the second review (r15)
    "static_s1rcp": ["*-r15-s1a", "*-r15-s1b", "*-r15-s1c"],  # 0.75/0.15/0.05 + admission control + one Code2Wav recapture after startup (strongest static split)
    "static_rcp72": ["*-r15-a2a", "*-r15-a2b", "*-r15-a2c"],  # 0.72/0.20/0.05 + admission control + recapture after startup (hands out the memory saved by recapture; 0.75/0.18 r16-s1t* crashed in all three runs)
    "elastic_noadmit": ["*-r15-dna", "*-r15-dnb"],            # v10 without Talker admission control
    "elastic_rcp": ["*-r15-erca", "*-r15-ercb", "*-r15-ercc"],  # v10 + one Code2Wav recapture after startup, baseline = S3's KV
    "elastic_s1": ["*-r16-eb1a", "*-r16-eb1b", "*-r16-eb1c"],   # final version: same as above, baseline = S1*'s KV (Thinker 7.41 / Talker 5.88 GiB)
}
STATIC_CANDIDATES = ["static", "static_s1rcp", "static_rcp72"]  # "the best static split per phase" is picked from these groups by mean phase wall time
BURSTS = ["a48", "a64", "b32", "b48", "t32", "t64", "m64"]
REQ = re.compile(r"req (\w+?)-(\d+)([abtu]?): ([0-9.]+)s text (\d+) chars audio (\d+) bytes(.*)")


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))] if xs else float("nan")


def finished(d):
    """The run reached its end (tools/record writes `end:` into meta.txt once the script returns, even when the
served model crashed) and its bursts were recorded. Runs that were stopped halfway have neither."""
    try:
        meta = open(os.path.join(d, "meta.txt")).read()
    except OSError:
        return False
    return os.path.exists(os.path.join(d, "burst-req.txt")) and any(line.startswith("end:") for line in meta.splitlines())


def load(d):
    b = [ln.split() for ln in open(os.path.join(d, "bursts.txt"))]
    wall = {b[i][2]: float(b[i + 1][0]) - float(b[i][0]) for i in range(0, len(b) - 1, 2)}
    ok, tot, lat = {}, {}, {}
    for ln in open(os.path.join(d, "burst-req.txt")):
        m = REQ.match(ln)
        tok = ln.split("-")[0][4:]
        tot[tok] = tot.get(tok, 0) + 1
        if m and "ERROR" not in m.group(7) and (int(m.group(6)) > 0 or (m.group(3) == "t" and int(m.group(5)) > 0)):
            ok[tok] = ok.get(tok, 0) + 1
            lat.setdefault(tok, []).append(float(m.group(4)))
            if tok.startswith("m"):  # split the alternating phase by request type as well (m64a = its long-speech requests, m64b = unique long prompts)
                lat.setdefault(tok + m.group(3), []).append(float(m.group(4)))
    return wall, ok, tot, lat


data = {}
for g, pats in GROUPS.items():
    dirs = sorted(d for p in pats for d in glob.glob(os.path.join(runs_dir, p)))
    dirs = [d for d in dirs if finished(d)]
    data[g] = [load(d) for d in dirs]
    print(f"{g}: {len(dirs)} runs")

os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "e6_bursts.csv"), "w", newline="") as f:
    w = csv.writer(f)
    hdr = ["burst"]
    for g in GROUPS:
        hdr += [f"{g}_wall", f"{g}_wall_min", f"{g}_wall_max", f"{g}_ok", f"{g}_n", f"{g}_p50", f"{g}_p90"]
    hdr += ["best_static", "best_static_wall"]
    w.writerow(hdr)
    for t in BURSTS:
        row = [t]
        for g in GROUPS:
            rs = data[g]
            walls = [r[0][t] for r in rs if t in r[0] and r[1].get(t, 0) > 0]
            lats = [x for r in rs for x in r[3].get(t, [])]
            row += [round(sum(walls) / len(walls), 1) if walls else "nan", round(min(walls), 1) if walls else "nan",
                    round(max(walls), 1) if walls else "nan", sum(r[1].get(t, 0) for r in rs), sum(r[2].get(t, 0) for r in rs),
                    *((round(pct(lats, .5), 1), round(pct(lats, .9), 1)) if t != "m64" else ("nan", "nan"))]  # percentiles over the two m64 request types mixed together are meaningless
        means = {g: row[1 + 7 * list(GROUPS).index(g)] for g in STATIC_CANDIDATES}
        means = {g: v for g, v in means.items() if v != "nan"}
        best = min(means, key=means.get)
        row += [best, means[best]]
        w.writerow(row)
print("wrote", os.path.join(out, "e6_bursts.csv"))

# m64 split by request type: per-configuration latency of type a (long speech) and type b (unique long prompt)
with open(os.path.join(out, "e6_m64_kinds.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["group", "kind", "n", "p50", "p90"])
    for g in GROUPS:
        for k in "ab":
            lats = [x for r in data[g] for x in r[3].get("m64" + k, [])]
            w.writerow([g, k, len(lats), round(pct(lats, .5), 1), round(pct(lats, .9), 1)])
print("wrote", os.path.join(out, "e6_m64_kinds.csv"))


# E1a motivation figure: Thinker / Talker KV usage over time (long answers, bursts 1→4→16→32; 0.75/0.15/0.05)
E1A = "*-memtrace-long"
STAGES = {"stage0": "thinker", "stage1": "talker"}
d = sorted(glob.glob(os.path.join(runs_dir, E1A)))[-1]
t0 = float(open(os.path.join(d, "bursts.txt")).readline().split()[0])
series = {}
for path in glob.glob(os.path.join(d, "memtrace", "*.csv")):
    lines = open(path).read().splitlines()
    name = next((ln for ln in lines if ln.startswith("# name")), "")
    st = next((v for k, v in STAGES.items() if k in name), None)
    if st is None:
        continue
    for row in csv.DictReader([ln for ln in lines if not ln.startswith("#")]):
        if row["kv_usage"]:
            b = round((float(row["t"]) - t0) * 2) / 2  # 0.5 s bins, max within each bin
            if b >= -5:
                series.setdefault(st, {})[b] = max(series.get(st, {}).get(b, 0.0), 100 * float(row["kv_usage"]))
ts = sorted(set(series["thinker"]) & set(series["talker"]))
with open(os.path.join(out, "e1a_kv.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["t", "thinker", "talker"])
    for t in ts:
        w.writerow([t, round(series["thinker"][t], 1), round(series["talker"][t], 1)])
with open(os.path.join(out, "e1a_bursts.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["t", "n"])
    for ln in open(os.path.join(d, "bursts.txt")):
        x = ln.split()
        if x[1] == "burst":
            w.writerow([round(float(x[0]) - t0, 1), x[2]])
print("wrote e1a_kv.csv", len(ts), "points from", os.path.basename(d))

# experiment 3 (more realistic load: unique prompts, mixed Poisson arrivals, streaming TTFT / TTFA): 3 runs per configuration, summary script bench/scripts/lib/e7_load.py
import subprocess  # noqa: E402

E7 = {"ebb": "*-r13-e?", "static": "*-r13-s?", "s1rcp": "*-r15-s1[uvw]", "ebbrcp": "*-r15-erc[uvw]",
      "rcp72": "*-r15-a2[uvw]", "ebbs1": "*-r16-eb1[uvw]"}
def done(pat):
    return sorted(d for d in glob.glob(os.path.join(runs_dir, pat)) if finished(d))


args = [f"{g}=" + ",".join(done(pat)) for g, pat in E7.items() if done(pat)]
here = os.path.dirname(os.path.abspath(__file__))
subprocess.run([sys.executable, os.path.join(here, "..", "..", "bench", "scripts", "lib", "e7_load.py"), *args,
                "--csv", os.path.join(out, "e7_load.csv")], check=True, stdout=subprocess.DEVNULL)
print("wrote", os.path.join(out, "e7_load.csv"))

# second review: Poisson arrival-rate sweep (Poisson segment only; 0.4 uses the Poisson segment of experiment 3). One row per rate × configuration: time to first token (all requests) / time to first audio (long speech u) percentiles, and the median time to first audio of u requests in the last quarter of arrivals
import re  # noqa: E402

# rate → configuration → runs (ebb = v10, static = S3 + admission control; s1rcp / ebbrcp were only measured at 0.4 and 0.5)
RATES = {"0.1": {"ebb": "*-r15-pe01", "static": "*-r15-ps01"}, "0.2": {"ebb": "*-r15-pe02", "static": "*-r15-ps02"},
         "0.3": {"ebb": "*-r15-pe03", "static": "*-r15-ps03"},
         "0.4": {"ebb": "*-r13-e?", "static": "*-r13-s?", "s1rcp": "*-r15-s1[uvw]", "ebbrcp": "*-r15-erc[uvw]"},
         "0.5": {"ebb": "*-r15-pe05", "static": "*-r15-ps05", "s1rcp": "*-r15-s1p05", "ebbrcp": "*-r15-erp05"}}
with open(os.path.join(out, "e8_rate.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["rate", "group", "runs", "n", "ok", "ttft_p50", "ttft_p90", "ttfa_p50", "ttfa_p90", "ttfa_q4_p50"])
    for rate, pats in RATES.items():
        for g, pat in pats.items():
            dirs = done(pat)
            if not dirs:
                continue
            recs = []
            for d in dirs:
                rr = []
                for ln in open(os.path.join(d, "burst-req.txt")):
                    m = re.match(r"req P\w+?-(\d+)([abtu]): ", ln)
                    if not m:
                        continue
                    tf = re.search(r"ttft ([0-9.]+)", ln)
                    ta = re.search(r"ttfa ([0-9.]+)", ln)
                    rr.append((int(m.group(1)), "ERROR" not in ln, float(tf.group(1)) if tf else None,
                               float(ta.group(1)) if ta and m.group(2) == "u" else None))  # time to first audio counts only long speech (u), as in Table 2
                rr.sort()
                q4 = {i for i, *_ in rr[3 * len(rr) // 4:]}
                recs += [(x, x[0] in q4) for x in rr]
            ok = [x for x, _ in recs if x[1]]
            tf = [x[2] for x in ok if x[2] is not None]
            ta = [x[3] for x in ok if x[3] is not None]
            ta4 = [x[3] for x, last in recs if last and x[1] and x[3] is not None]
            w.writerow([rate, g, len(dirs), len(recs), len(ok), round(pct(tf, .5), 2), round(pct(tf, .9), 2),
                        round(pct(ta, .5), 2), round(pct(ta, .9), 2), round(pct(ta4, .5), 2)])
print("wrote", os.path.join(out, "e8_rate.csv"))

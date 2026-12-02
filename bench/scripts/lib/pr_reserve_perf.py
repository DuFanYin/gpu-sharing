"""Client and summary for the vllm-omni#10508 normal-load performance measurement (standard library only, runs on the host).

run: in one service lifetime, runs burst-A (the first round after start), long (one long answer), then burst-B (same as A),
    scraping /metrics every 0.5 s. Writes requests.jsonl (per request), phases.json, metrics.jsonl.
summarize: reads those three files and serve.log and writes a table per phase (summary.md) and summary.json.
"""

import base64
import concurrent.futures as cf
import io
import json
import os
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from datetime import datetime

PARA = (
    "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, "
    "gulls circling low over the harbor, a fishing boat returning early with its nets half empty, "
    "the bell buoy ringing faster as the tide turned. "
)
SHORT = {
    "model": "m",
    "messages": [{"role": "user", "content": PARA * 150 + "\n\nSummarize the notes above, then describe a sunrise over the sea."}],
    "modalities": ["text", "audio"],
    "max_tokens": 512,
}
LONG = {
    "model": "m",
    "messages": [{"role": "user", "content": "Tell me a long, detailed story about a lighthouse keeper and a storm that lasts three days. "
                  "Describe every hour of the storm. Make it at least 1500 words."}],
    "modalities": ["text", "audio"],
    "max_tokens": 2048,
}
METRICS = ("vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:kv_cache_usage_perc")


def wav_seconds(b64):
    raw = base64.b64decode(b64)
    with wave.open(io.BytesIO(raw)) as w:
        return w.getnframes() / w.getframerate()


def one(url, body, phase, idx):
    t0 = time.time()
    rec = {"phase": phase, "idx": idx, "start": t0}
    try:
        try:
            out = json.load(urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=1800))
        except urllib.error.HTTPError as e:
            out = json.load(e)
    except Exception as e:  # noqa: BLE001
        out = {"error": {"message": f"{type(e).__name__}: {e}"}}
    rec["e2e_s"] = time.time() - t0
    audio = None
    text_tokens = None
    finish = []
    for ch in out.get("choices", []):
        finish.append(ch.get("finish_reason"))
        a = (ch.get("message") or {}).get("audio")
        if a and a.get("data"):
            try:
                audio = wav_seconds(a["data"])
            except Exception as e:  # noqa: BLE001
                rec["audio_err"] = str(e)[:80]
    if out.get("usage"):
        text_tokens = out["usage"].get("completion_tokens")
    rec.update(audio_s=audio, completion_tokens=text_tokens, finish=finish)
    rec["ok"] = bool(out.get("choices")) and bool(audio)
    if not rec["ok"]:
        rec["error"] = (out.get("error") or {}).get("message", str(out))[:200]
    return rec


def parse_metrics(text):
    vals = {}
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        for m in METRICS:
            if line.startswith(m + "{") or line.startswith(m + " "):
                st = re.search(r'stage="([^"]+)"', line)
                key = f"{m.split(':')[1]}[{st.group(1) if st else '-'}]"
                vals[key] = vals.get(key, 0.0) + float(line.rsplit(" ", 1)[1])
    return vals


def poll(base, path, stop):
    with open(path, "a") as f:
        while not stop.is_set():
            t = time.time()
            try:
                vals = parse_metrics(urllib.request.urlopen(base + "/metrics", timeout=2).read().decode())
                f.write(json.dumps({"t": t, **vals}) + "\n")
                f.flush()
            except Exception:  # noqa: BLE001
                pass
            stop.wait(max(0.0, 0.5 - (time.time() - t)))


def run(port, conc, out):
    base = f"http://127.0.0.1:{port}"
    url = base + "/v1/chat/completions"
    stop = threading.Event()
    th = threading.Thread(target=poll, args=(base, f"{out}/metrics.jsonl", stop), daemon=True)
    th.start()
    phases = []
    with open(f"{out}/requests.jsonl", "w") as f:
        for phase, body, n in (("burst-A", SHORT, conc), ("long", LONG, 1), ("burst-B", SHORT, conc)):
            t0 = time.time()
            with cf.ThreadPoolExecutor(n) as pool:
                recs = list(pool.map(lambda i: one(url, body, phase, i), range(n)))
            t1 = time.time()
            for r in recs:
                f.write(json.dumps(r) + "\n")
            ok = sum(r["ok"] for r in recs)
            phases.append({"phase": phase, "n": n, "start": t0, "end": t1})
            print(f"{phase}: {n} requests, {t1 - t0:.1f} s, ok {ok}/{n}"
                  + (f", audio {recs[0]['audio_s']} s, tokens {recs[0]['completion_tokens']}" if n == 1 else ""), flush=True)
            time.sleep(10)
    stop.set()
    th.join()
    json.dump(phases, open(f"{out}/phases.json", "w"), indent=1)


LOG_TS = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6})\d*Z ")


def log_events(serve_log, year):  # serve.log comes from `docker logs -t` (UTC prefix)
    ev = []
    for line in open(serve_log, errors="replace"):
        line = re.sub(r"\x1b\[[0-9;]*m", "", line)
        kind = "held" if "Preemption reserve: admission held" in line else "preempt" if "Preempting request" in line else None
        if not kind:
            continue
        m = LOG_TS.match(line)
        if m:
            ev.append((datetime.fromisoformat(m.group(1) + "+00:00").timestamp(), kind))
    return ev


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summarize(out):
    phases = json.load(open(f"{out}/phases.json"))
    reqs = [json.loads(l) for l in open(f"{out}/requests.jsonl")]
    samples = [json.loads(l) for l in open(f"{out}/metrics.jsonl")] if os.path.exists(f"{out}/metrics.jsonl") else []
    year = datetime.fromtimestamp(phases[0]["start"]).year
    events = log_events(f"{out}/serve.log", year) if os.path.exists(f"{out}/serve.log") else []
    rows = []
    for ph in phases:
        rs = [r for r in reqs if r["phase"] == ph["phase"]]
        ok = [r for r in rs if r["ok"]]
        wall = ph["end"] - ph["start"]
        lat = [r["e2e_s"] for r in ok]
        audio = sum(r["audio_s"] or 0 for r in ok)
        win = [s for s in samples if ph["start"] <= s["t"] <= ph["end"]]
        ev = [k for t, k in events if ph["start"] - 1 <= t <= ph["end"] + 1]
        row = {"phase": ph["phase"], "n": ph["n"], "ok": len(ok), "failed": len(rs) - len(ok), "wall_s": round(wall, 1),
               "req_per_s": round(len(ok) / wall, 3), "audio_s_per_s": round(audio / wall, 2), "audio_s_total": round(audio, 1),
               "e2e_p50_s": round(pct(lat, 50), 1) if lat else None, "e2e_p99_s": round(pct(lat, 99), 1) if lat else None,
               "held_log_lines": ev.count("held"), "preempt_log_lines": ev.count("preempt"),
               "errors": sorted({r.get("error", "")[:80] for r in rs if not r["ok"]})}
        for st in sorted({k[k.index("[") + 1:-1] for s in win for k in s if "[" in k}):
            run_ = [s.get(f"num_requests_running[{st}]") for s in win if f"num_requests_running[{st}]" in s]
            wait_ = [s.get(f"num_requests_waiting[{st}]") for s in win if f"num_requests_waiting[{st}]" in s]
            kv = [s.get(f"kv_cache_usage_perc[{st}]") for s in win if f"kv_cache_usage_perc[{st}]" in s]
            busy = [x for x in run_ if x > 0]
            row[f"stage{st}"] = {"running_max": max(run_, default=None), "running_median_busy": statistics.median(busy) if busy else None,
                                 "waiting_max": max(wait_, default=None), "kv_usage_max": round(max(kv), 3) if kv else None,
                                 "samples": len(win)}
        rows.append(row)
    json.dump(rows, open(f"{out}/summary.json", "w"), indent=1)
    with open(f"{out}/summary.md", "w") as f:
        f.write("| phase | ok/n | wall s | req/s | audio-s/s | e2e p50 / p99 s | held / preempt log lines | Talker running max / median(busy), waiting max, KV max |\n|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            t = r.get("stage1", {})
            f.write(f"| {r['phase']} | {r['ok']}/{r['n']} | {r['wall_s']} | {r['req_per_s']} | {r['audio_s_per_s']} | {r['e2e_p50_s']} / {r['e2e_p99_s']} "
                    f"| {r['held_log_lines']} / {r['preempt_log_lines']} | {t.get('running_max')} / {t.get('running_median_busy')}, {t.get('waiting_max')}, {t.get('kv_usage_max')} |\n")
        for r in rows:
            if r["errors"]:
                f.write(f"\n{r['phase']} errors: {r['errors']}\n")
    print(open(f"{out}/summary.md").read())


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    else:
        summarize(sys.argv[2])

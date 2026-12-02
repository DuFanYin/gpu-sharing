"""Load client for omni-colocate (used instead of the BURSTS curl loop when LOAD_SPEC is set). Standard library only.

Request kinds (same letters as BURSTS):
  a  the same long prompt (≈7.4k tokens), 512 tokens, text + audio (prefix cache hits)
  u  different for every request: a unique number at the start (prefix cache misses), length random between LONG_MIN..LONG repeats, three questions (answers of different lengths), text + audio
  b  unique long prompt, 64 tokens, text + audio
  t  unique long prompt, 512 tokens, text only
All requests stream (stream: true) and record the time of the first text chunk (TTFT) and the first audio chunk (TTFA).

LOAD_SPEC: space-separated phases, run in order, with GAP seconds between phases
  u48            send 48 u requests at once (same syntax as BURSTS)
  P300r0.4       Poisson arrivals for 300 s, mean 0.4 per s, kinds drawn from MIX (default u:0.4,t:0.3,b:0.3)
Output (appended under $OUT): bursts.txt (same as BURSTS), burst-req.txt (same format, with ttft / ttfa at the end of each line)
Usage: python3 omni_load.py <port> <out_dir> (LOAD_SPEC, GAP, LONG, LONG_MIN, MIX, SEED are read from the environment)
"""
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request

PORT, OUT = sys.argv[1], sys.argv[2]
SPEC = os.environ["LOAD_SPEC"].split()
GAP = float(os.environ.get("GAP", "10"))
LONG = int(os.environ.get("LONG", "150"))
LONG_MIN = int(os.environ.get("LONG_MIN", "50"))
MIX = [(k, float(w)) for k, w in (x.split(":") for x in os.environ.get("MIX", "u:0.4,t:0.3,b:0.3").split(","))]
rng = random.Random(int(os.environ.get("SEED", "1")))
PARA = (
    "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, "
    "gulls circling low over the harbor, a fishing boat returning early with its nets half empty, "
    "the bell buoy ringing faster as the tide turned. "
)
QUESTIONS = [
    "Summarize the notes above in two sentences.",
    "Summarize the notes above, then describe a sunrise over the sea.",
    "Summarize the notes above, then tell a long story about the keeper and the storm that followed.",
]
lock = threading.Lock()


def body(kind, rid):
    if kind == "a":
        content = PARA * LONG + "\n\nSummarize the notes above, then describe a sunrise over the sea."
        return {"messages": [{"role": "user", "content": content}], "modalities": ["text", "audio"], "max_tokens": 512}
    tag = f"Ticket {rid}-{rng.randrange(10**9)}. "
    if kind == "u":
        content = tag + PARA * rng.randint(LONG_MIN, LONG) + "\n\n" + rng.choice(QUESTIONS)
        return {"messages": [{"role": "user", "content": content}], "modalities": ["text", "audio"], "max_tokens": 512}
    if kind == "b":
        content = tag + PARA * LONG + "\n\nSummarize the notes above in one sentence."
        return {"messages": [{"role": "user", "content": content}], "modalities": ["text", "audio"], "max_tokens": 64}
    content = tag + PARA * LONG + "\n\nSummarize the notes above, then write a long story about the keeper."
    return {"messages": [{"role": "user", "content": content}], "modalities": ["text"], "max_tokens": 512}


def run_one(tok, i, kind, fh):
    rid = f"{tok.replace('.', 'p')}-{i}{kind}"  # phase names in the record use only \w (P300r0.4 -> P300r0p4)
    with lock:
        b = body(kind, rid)
    b.update({"model": "m", "stream": True})
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", json.dumps(b).encode(),
                                 {"Content-Type": "application/json"})
    t0 = time.time()
    ttft = ttfa = None
    text = audio = 0
    err = ""
    try:
        with urllib.request.urlopen(req, timeout=1800) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                d = json.loads(data)
                if "error" in d:
                    err = str(d["error"])[:200]
                    break
                for ch in d.get("choices", []):
                    c = (ch.get("delta") or {}).get("content") or ""
                    if not c:
                        continue
                    if ch.get("audio_metadata") is not None:
                        audio += len(c) * 3 // 4  # base64 -> bytes
                        ttfa = ttfa or time.time() - t0
                    else:
                        text += len(c)
                        ttft = ttft or time.time() - t0
    except urllib.error.HTTPError as e:
        err = e.read()[:200].decode("utf-8", "replace")
    except Exception as e:  # dropped connection, etc.
        err = repr(e)[:200]
    dt = time.time() - t0
    if not err and (audio == 0 if kind != "t" else text == 0):
        err = "empty output"
    tail = f" ttft {ttft:.2f} ttfa {ttfa:.2f}" if ttft is not None and ttfa is not None else (f" ttft {ttft:.2f}" if ttft is not None else "")
    line = f"req {rid}: {dt:.1f}s text {text} chars audio {audio} bytes{' ERROR ' + err if err else ''}{tail}\n"
    with lock:
        fh.write(line)
        fh.flush()


def stamp(event, tok):
    with open(os.path.join(OUT, "bursts.txt"), "a") as f:
        f.write(f"{time.time():.3f} {event} {tok.replace('.', 'p')}\n")


with open(os.path.join(OUT, "burst-req.txt"), "a") as fh:
    for tok in SPEC:
        threads = []
        stamp("burst", tok)
        m = re.fullmatch(r"P(\d+)r([0-9.]+)", tok)
        if m:  # Poisson arrivals
            dur, rate = float(m.group(1)), float(m.group(2))
            t_end, i = time.time() + dur, 0
            while True:
                time.sleep(rng.expovariate(rate))
                if time.time() >= t_end:
                    break
                i += 1
                r, acc = rng.random() * sum(w for _, w in MIX), 0.0
                kind = next(k for k, w in MIX if (acc := acc + w) >= r)
                th = threading.Thread(target=run_one, args=(tok, i, kind, fh))
                th.start()
                threads.append(th)
        else:
            kind, n = tok[0], int(tok[1:])
            for i in range(1, n + 1):
                k = ("a" if i % 2 else "b") if kind == "m" else kind
                th = threading.Thread(target=run_one, args=(tok, i, k, fh))
                th.start()
                threads.append(th)
        for th in threads:
            th.join()
        stamp("done", tok)
        time.sleep(GAP)

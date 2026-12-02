import concurrent.futures as cf
import json
import time
import urllib.error
import urllib.request
from collections import Counter

PARA = (
    "The lighthouse keeper wrote down the weather every hour: wind from the west, swell rising, "
    "gulls circling low over the harbor, a fishing boat returning early with its nets half empty, "
    "the bell buoy ringing faster as the tide turned. "
)
BODY = json.dumps({
    "model": "m",
    "messages": [{"role": "user", "content": PARA * 150 + "\n\nSummarize the notes above, then describe a sunrise over the sea."}],
    "modalities": ["text", "audio"],
    "max_tokens": 512,
}).encode()


def request(_):
    req = urllib.request.Request("http://127.0.0.1:8000/v1/chat/completions", BODY, {"Content-Type": "application/json"})
    try:
        out = json.load(urllib.request.urlopen(req, timeout=1200))
    except urllib.error.HTTPError as e:
        out = json.load(e)
    if "choices" in out:
        return "ok"
    return out.get("error", {}).get("message", str(out))[:60]


for n in (48, 64):
    t0 = time.time()
    with cf.ThreadPoolExecutor(n) as pool:
        results = Counter(pool.map(request, range(n)))
    print(f"{n} concurrent, {time.time() - t0:.1f} s: {dict(results)}", flush=True)
    time.sleep(10)

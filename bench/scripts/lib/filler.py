"""Filler load for symmetric measurement: starts before the run and waits; as soon as the GO file appears it sends requests at a fixed concurrency without pause, and exits when STOP appears.

Replaces `vllm bench serve` as filler: each time it starts, that tool imports and first generates all random prompts (conc×1000 prompts of 512 tokens
take tens of seconds), and during that time, after the measured engine finishes, the other engine actually has the whole GPU to itself (a lesson from how we measured in phase 3). Here
the prompts are random token ids directly, with no tokenization; the startup cost is paid before measurement begins.

Usage: filler.py --port P --model M --input-len IL --output-len OL --concurrency C --go F --stop F
Output (stdout): go time, time the first request is sent, stop time, number of completed requests.
"""

import argparse
import asyncio
import os
import random
import time

import aiohttp


async def worker(session, url, body_of, stop, counters):
    while not os.path.exists(stop):
        try:
            async with session.post(url, json=body_of()) as r:
                await r.read()
                counters["done"] += 1
        except (aiohttp.ClientError, asyncio.TimeoutError):
            counters["errors"] += 1
            await asyncio.sleep(0.1)


async def main() -> None:
    ap = argparse.ArgumentParser()
    for a in ("--port", "--input-len", "--output-len", "--concurrency"):
        ap.add_argument(a, type=int, required=True)
    for a in ("--model", "--go", "--stop"):
        ap.add_argument(a, required=True)
    args = ap.parse_args()
    url = f"http://localhost:{args.port}/v1/completions"
    rng = random.Random(1)

    def body_of():
        return {
            "model": args.model,
            "prompt": [rng.randrange(1000, 100000) for _ in range(args.input_len)],
            "max_tokens": args.output_len,
            "ignore_eos": True,
            "temperature": 0,
        }

    timeout = aiohttp.ClientTimeout(total=600)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        print(f"ready {time.time():.3f}", flush=True)
        while not os.path.exists(args.go):
            if os.path.exists(args.stop):
                print("stopped before go", flush=True)
                return
            await asyncio.sleep(0.05)
        print(f"go {time.time():.3f}", flush=True)
        counters = {"done": 0, "errors": 0}
        tasks = [asyncio.create_task(worker(session, url, body_of, args.stop, counters))
                 for _ in range(args.concurrency)]
        print(f"first-request {time.time():.3f}", flush=True)
        while not os.path.exists(args.stop):
            await asyncio.sleep(0.2)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        print(f"stop {time.time():.3f} done={counters['done']} errors={counters['errors']}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())

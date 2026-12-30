"""Lightweight async load benchmark for API health & list endpoints.

Usage:
    uv run python tests/load_test.py --url http://localhost:8000/api/v1/health/ready --requests 200 --concurrency 20
"""

import argparse
import asyncio
from time import monotonic

import httpx


async def run_load(url: str, total: int, concurrency: int) -> None:
    sem = asyncio.Semaphore(concurrency)
    latencies: list[float] = []
    errors = 0

    async with httpx.AsyncClient(timeout=10.0) as client:

        async def hit() -> None:
            nonlocal errors
            async with sem:
                start = monotonic()
                try:
                    resp = await client.get(url)
                    if resp.status_code >= 400:
                        errors += 1
                except httpx.HTTPError:
                    errors += 1
                latencies.append((monotonic() - start) * 1000.0)

        await asyncio.gather(*(hit() for _ in range(total)))

    latencies.sort()
    p50 = latencies[int(0.50 * len(latencies))]
    p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))]
    print(f"Requests: {total} | Errors: {errors} | P50: {p50:.1f}ms | P95: {p95:.1f}ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000/api/v1/health/ready")
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    args = parser.parse_args()
    asyncio.run(run_load(args.url, args.requests, args.concurrency))

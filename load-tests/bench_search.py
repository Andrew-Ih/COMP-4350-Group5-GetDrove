"""Times trip search on its own (#192), for before-and-after numbers.

Logs in the first riders from data/riders.csv (written by seed_load.py), then runs every
rider's search ``--rounds`` times with ``--concurrency`` at once, and prints the median,
95th percentile and slowest time, and how many trips the searches found.

    LOAD_PASSWORD=... uv run python load-tests/bench_search.py --concurrency 10

Local stack only, like the seed.
"""

import argparse
import asyncio
import csv
import os
import statistics
import sys
import time
from pathlib import Path

import httpx

DATA = Path(__file__).parent / "data"
LOCAL_HOSTS = {"localhost", "127.0.0.1"}


def pct(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * p))]


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", default="http://localhost")
    parser.add_argument("--riders", type=int, default=60)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--concurrency", type=int, default=1)
    args = parser.parse_args()
    if httpx.URL(args.site).host not in LOCAL_HOSTS:
        raise SystemExit("Benchmarks run against the local stack only.")
    password = os.environ.get("LOAD_PASSWORD")
    if not password:
        raise SystemExit("Set LOAD_PASSWORD to the password seed_load.py used.")

    with (DATA / "riders.csv").open(encoding="utf-8") as f:
        riders = list(csv.reader(f))[: args.riders]

    async with httpx.AsyncClient(base_url=args.site, timeout=60) as client:
        tokens = []
        for email, *_ in riders:
            response = await client.post(
                "/api/accounts/auth/login", json={"email": email, "password": password}
            )
            response.raise_for_status()
            tokens.append(response.json()["accessToken"])

        gate = asyncio.Semaphore(args.concurrency)
        times: list[float] = []
        found: list[int] = []
        errors = 0

        async def search(token: str, lat: str, lng: str, arrive_by: str) -> None:
            nonlocal errors
            async with gate:
                start = time.perf_counter()
                response = await client.get(
                    "/api/trips/search",
                    headers={"Authorization": f"Bearer {token}"},
                    params={"lat": lat, "lng": lng, "direction": "to_campus", "time": arrive_by},
                )
                times.append((time.perf_counter() - start) * 1000)
                if response.status_code == 200:
                    found.append(len(response.json()))
                else:
                    errors += 1

        started = time.perf_counter()
        await asyncio.gather(
            *(
                search(token, lat, lng, arrive_by)
                for _ in range(args.rounds)
                for token, (_, lat, lng, arrive_by) in zip(tokens, riders, strict=True)
            )
        )
        seconds = time.perf_counter() - started

    print(
        f"{len(times)} searches, concurrency {args.concurrency}: "
        f"median {statistics.median(times):.0f} ms, p95 {pct(times, 0.95):.0f} ms, "
        f"max {max(times):.0f} ms, {len(times) / seconds:.1f} searches/s, errors {errors}; "
        f"trips found per search: avg {statistics.mean(found):.1f}, max {max(found)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

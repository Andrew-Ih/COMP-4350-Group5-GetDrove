# Profiling trip search (#192)

> Back to [README](../../README.md) · Follows: [Load test, Sprint 3](load-test-sprint3.md) · Issue: [#192](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/192)

**Result:** with 10 searches at once, trip search now handles **about twice as many searches a
second** (6.4–7.3 before, 12.3–14.4 after), and its median time is **about half** (1.2–1.4 s
before, 0.62–0.70 s after). A single search went from 127 to 95 ms (median) and from 400 to about
200 ms (95th percentile). Two changes did it:
- **Routing** remembers the road names it uses to label pickups, and keeps more connections open to the OSRM routing engine.
- **Trips** prices every matching trip in one call to Payments instead of one call per trip.

## 1. Why search

The [load test](load-test-sprint3.md) found trip search to be the slowest request users make often.
It had the slowest single request in both runs (1.7 s and 1.4 s), and its 95th percentile was 2–4 times that of any
other screen. A search goes through three services, one after another:

1. **Trips** reads the trips that leave in the rider's time window.
2. **Accounts** returns the rider's blocks.
3. **Routing** works out which of those trips the rider can walk to, and names each pickup point.
4. **Payments** prices the ride for every trip that matched.

## 2. Method

Everything ran on the same local stack as the load test: two CPU cores, production memory limits,
and the same seeded data (100 trips, 400 riders). Searches found 5.6 trips on average and 39 at most.

| Tool | What it showed |
|---|---|
| [`load-tests/bench_search.py`](../../load-tests/bench_search.py) | Search on its own: 60 seeded riders, each searching 5–6 times, one at a time or 10 at once. Median, 95th percentile, searches a second, errors |
| Service logs (`duration_ms` on every request) | How long each service took inside one search |
| [py-spy](https://github.com/benfred/py-spy) | Where Routing's and Trips' CPU went. It ran in a sidecar container sharing the service's process space, since the service images have no pip (#545): `docker run --pid=container:getdrove-routing-1 --cap-add SYS_PTRACE python:3.13-slim`, then `py-spy record --pid 1 --format raw` during a 10-at-once benchmark |
| `EXPLAIN ANALYZE` | Whether either database query was the problem |

The raw py-spy profiles (collapsed stacks) are in [`profiling-results/`](profiling-results/).

## 3. Findings

### Time inside one search (10 searches at once, before)

| Call | Average |
|---|---|
| Trips: the whole search | 1,503 ms |
| Routing: match the trips | **768 ms** |
| Payments: one quote per matching trip | 28 ms each, **5.6 calls per search** (1,680 calls for 300 searches) |
| Accounts: blocks | 26 ms |

Routing's match took half the time. The rest was Trips waiting on its own work, mostly the Payments
calls.

### Where the CPU went (py-spy)

**Routing** (1,952 samples):
- **22%** was in `choose → OSRMRoutingEngine.road_name`. Every match asks OSRM for the nearest named
  road, to label the pickup ("Pembina Highway"), once per matching trip, on every search. The points
  it asks about are a trip's fixed route samples, so the answers never change.
- **10%** was opening connections: `connect_tcp` 6.3% and `getaddrinfo` (a DNS lookup) 3.5%. httpx
  keeps 20 idle connections per client by default. With 10 searches asking OSRM about every trip at
  once, it kept closing connections and opening new ones.
- 8% was the corridor query, and 7% was turning its rows into objects (`Row._mapping`).

**Trips** (1,884 samples):
- **37%** was in `SearchTrips._cost → HTTPPricingService.quote`: one HTTP request to Payments per
  matching trip, up to 39 for one search. That's more than any other part of a search, including the
  database.

### The databases (`EXPLAIN ANALYZE`)

Neither query is the problem:
- **Trips:** the time-window query takes **0.36 ms**. It's a sequential scan, which is the right plan
  for a table of 183 rows.
- **Routing:** the corridor query takes **13 ms** warm, with all 100 trips and a rider in Osborne
  Village. It uses the spatial index `ix_route_samples_point` (GiST): the index narrows 19,855 route
  samples to 605, and 384 are within 800 m. The first query on a new database connection takes 50–63
  ms, mostly planning while PostGIS loads. The connection pool avoids that cost after the first query.

No index or query changes were needed.

## 4. The fixes

### Routing: remember road names, keep connections open

- **A road-name cache** (`RoadNameCache` in `routing/adapters/osrm.py`), shared by every request in
  the service.
  - **What it keeps:** OSRM's answer for each point, including "no named road nearby". It never keeps
    a failure: while OSRM is down the label falls back to the default as before, and the point is
    asked again later.
  - **Size:** at most 50,000 points (`ROUTING_ROAD_NAME_CACHE_POINTS`), a few megabytes. When it's
    full, the least recently used point is dropped.
  - **Staleness:** names only change when the OSRM map is rebuilt, which restarts Routing too.
- **Connection limits:** each OSRM client keeps up to 100 connections open
  (`ROUTING_OSRM_MAX_CONNECTIONS`), up from httpx's 20 idle.

Tests: 4 new tests for the cache (no second call for a known point, "no name" is remembered, a
failure isn't, least-recently-used eviction). All 421 Routing tests pass.

### Payments and Trips: one price call per search

- **New endpoint:** `POST /internal/quotes/batch` in Payments.
  - It takes up to 100 distances (`distancesMeters`) and returns one quote for each, in the same order.
  - It uses the same function as `POST /internal/quotes`, and a test checks the two always give the
    same price. That matters because search shows the batch price and asking for a seat charges the
    single one.
  - The contract is regenerated (`contracts/openapi/payments.json`, `web/.../generated/payments.ts`).
- **Trips** calls it once per search through `PricingService.quote_many`. Over 100 matching trips,
  the request is split into chunks.
  - If Payments returns the wrong number of quotes, Trips treats it as no answer, so a price can never
    land on the wrong trip.
- **One behaviour change:** before, one failed price left only that trip without a price. Now a
  failed call leaves every trip in that search without a price. Either way the trips are still
  shown, which is what search promised ("a price is a nice to have").

Tests: new contract tests for the batch endpoint (order, same price as the single quote, configured
rate, five kinds of bad input), adapter tests for `quote_many` (one call, splitting at 100, a short
answer, failures), and a search test that checks every trip is priced in one call. Trips: 893 pass;
Payments: 322 pass.

## 5. Before and after

`bench_search.py`, 60 riders × 6 searches. "10 at once" is several runs, shown as the range.

**10 searches at once**

| | Before (5 runs) | Routing fix only (2 runs) | Both fixes (5 runs) |
|---|---|---|---|
| Searches a second | 6.4–7.3 | 9.2–9.8 | **12.3–14.4** |
| Median | 1,208–1,359 ms | 884–887 ms | **621–698 ms** |
| 95th percentile | 2,934–4,044 ms | 2,178–2,296 ms | **1,235–2,099 ms** |
| Errors | 0 in 1,680 | 0 in 720 | 1 in 1,800 (see below) |

**One search at a time**

| | Before | Routing fix only | Both fixes |
|---|---|---|---|
| Median | 127 ms | 113 ms | **95 ms** |
| 95th percentile | 400 ms | 364 ms | **196–210 ms** |

**Time inside one search** (10 at once, averages)

| Call | Before | Routing fix only | Both fixes |
|---|---|---|---|
| Trips: whole search | 1,503 ms | 983 ms | **663–777 ms** |
| Routing: match | 768 ms | 211 ms | 416–477 ms |
| Payments | 5.6 calls × 28 ms | 5.6 calls × 30 ms | **1 call × 15–18 ms** |

Routing's match time went back up after the second fix, from 211 ms to 416–477 ms. That's because Trips now finishes its own work
sooner and sends Routing about 13 searches a second instead of 9.5. Routing runs one worker, so the
extra requests wait their turn. **Routing is now the slowest part of a search.**

## 6. What's left

- **The next bottleneck is Routing.** It runs one uvicorn worker on a 2-vCPU server. Options, in order of effort:
  - two workers (one per vCPU). One uses about 150 MB, so two should fit in its 384 MB limit;
  - caching walking times for points the rider has already searched from;
  - matching in fewer OSRM calls.
- **One failed search after the fix.** In about 1,800 searches after both fixes, one returned 503
  from Trips after 195 ms, with no error in Routing's or Accounts' logs at that moment. That points
  to a dropped connection on Trips' side, but Trips doesn't log which call failed. Before the fixes
  there were none in 1,680, though searches were also half as frequent. Next step: log the
  failing dependency on a 503, then look again.
- **The 50-user JMeter run hasn't been repeated** with these changes. At the load test's rate, search
  was already under 1 s, so this work mostly adds headroom: search can now take about twice as many
  riders at once before it slows down.

## 7. Reproduce

```sh
docker compose -f compose.yaml -f load-tests/compose.load.yml --profile payments-test up -d --build
LOAD_PASSWORD=<10+ characters> uv run python load-tests/seed_load.py
LOAD_PASSWORD=<same> uv run python load-tests/bench_search.py --concurrency 1 --rounds 6
LOAD_PASSWORD=<same> uv run python load-tests/bench_search.py --concurrency 10 --rounds 6
```

Results vary from run to run on a laptop, so run 10-at-once a few times and compare ranges.

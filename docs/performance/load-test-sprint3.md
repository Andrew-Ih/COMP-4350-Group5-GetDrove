# Load test, Sprint 3 (#191)

> Back to [README](../../README.md) · Targets: [non-functional expectations](../product/non-functional.md) · Tool choice: [ADR 0014](../architecture/adr/0014-security-and-load-testing.md)

**Result:** GetDrove handled the course baseline (20 users, 200 requests a minute) and our own
target (50 users for 5 minutes) with **no errors**. The 95th percentile was 114 ms and 94 ms. Every performance target in the
non-functional expectations was met. The slowest frequent request is **trip search**,
because of how many other services it calls. The heaviest CPU work is **login**, because password
hashing is slow on purpose. Neither is close to a limit at our expected size.

## 1. Tool and environment

| | |
|---|---|
| Tool | Apache JMeter 5.6.3, command-line mode, on Java 21 |
| Test plan | [`load-tests/getdrove.jmx`](../../load-tests/getdrove.jmx), with how to run it in [`load-tests/README.md`](../../load-tests/README.md) |
| System under test | The full stack in Docker Compose (Traefik, web, 5 services, Postgres 17, Redis, 2 OSRM), built from `develop` at `54766d5` |
| Sized like production | [`compose.load.yml`](../../load-tests/compose.load.yml) pins every container to **2 CPU cores** and gives it its **production memory limit**, to match the live server (e2-standard-2: 2 vCPU, 8 GB): 384 MB per service and web, 1 GB Postgres, 512 MB per OSRM |
| Machine | Laptop, AMD Ryzen 5 5500U (6 cores / 12 threads), 7 GB RAM, Windows 11, Docker Desktop 29.9. JMeter ran on the cores the app couldn't use. `cpuset: "0,1"` picks two logical CPUs, which on this Ryzen may be the two threads of one physical core. A GCP vCPU is also one hardware thread, so that's a fair match for the server's 2 vCPUs |
| Payments | Saved cards were checked against **stripe-mock**, not Stripe (no live keys in a load test) |
| Date | 2026-12-06 |

We tested locally, not against the live site, because a load test writes accounts, trips and seat
requests and would slow the app for real users. The cost is that network latency to the cloud is
not included.

## 2. Data and workload

**Seed** ([`load-tests/seed_load.py`](../../load-tests/seed_load.py)): the planned size from the
non-functional expectations:
- 500 users: 100 approved drivers, 400 riders, 1 admin;
- 100 trips to campus on one weekday morning, leaving 7:20–8:15;
- a saved card for every rider;
- 150 pending seat requests.

Homes are spread over 20 Winnipeg neighbourhoods, and 300 riders live near a driver. The test
simulates the **morning rush**, our busiest time.

**Users** (each logs in once, then repeats the loop until the run ends):

| Group | Share | Each loop |
|---|---|---|
| Riders | 80% | Ride page, profile, notifications, own requests; poll a pending request if they have one; **search** for trips arriving on time; open the first match (pickups with prices, route, walk to the pickup). 20% of riders without a request **ask for a seat** (Payments checks the price and card), then cancel |
| Drivers | 20% | Profile, notifications; open their trip: **seat requests with detour quotes**, trip day, route; earnings. 10% of the time, **post a trip** home (route computation), then cancel it |

Seat requests and trips made during the test are cancelled straight away, so every run starts from
the same data. Place search (it calls an outside service) and sign-up (it sends emails) were left out.

**Load:**
- A Constant Throughput Timer paces all users together.
- Users start over a 1-minute ramp-up, then the load holds for 5 minutes.
- Results below are for those 5 minutes, except login, which only happens during the ramp-up.

| Run | Users | Target rate |
|---|---|---|
| Baseline (course requirement) | 20 (16 riders, 4 drivers) | 200 requests a minute |
| Peak (our target) | 50 (40 riders, 10 drivers) | 500 requests a minute |

## 3. Results

| | Baseline, 20 users | Peak, 50 users |
|---|---|---|
| Requests (5 minutes) | 998 | 2,488 |
| **Throughput** | **200 / min** (3.3 / s) | **499 / min** (8.3 / s) |
| Average response | 41 ms | 37 ms |
| Median | 26 ms | 25 ms |
| 90th / 95th / 99th percentile | 71 / 114 / 232 ms | 72 / 94 / 191 ms |
| Slowest request | 1,719 ms (search) | 1,396 ms (search) |
| **Error rate** | **0%** | **0%** |

Response time did not grow with 2.5 times the load. The server was mostly idle at both levels (see CPU below).

### By step (95th percentile, ms)

| Step | Baseline | Peak | Target |
|---|---|---|---|
| Login (during ramp-up) | 495 | 1,894 | |
| Ask for a seat | 265 | 378 | |
| **Search** | **367** | **191** | screens < 1 s |
| Post a trip (route computation) | 142 | 119 | < 3 s |
| Trip detail (pickups and prices) | 94 | 97 | screens < 1 s |
| Trip day | 72 | 89 | screens < 1 s |
| **Seat requests with detour quotes** | **28** | **50** | **< 1 s** |
| Everything else (ride page, notifications, profile, routes, walk, earnings, polls) | 27–35 | 26–44 | screens < 1 s |

Full tables (samples, average, median, 90th, 95th and 99th percentiles, slowest request and errors for every step):
[baseline](load-test-results/baseline-summary.csv), [peak](load-test-results/peak-summary.csv).

### CPU and memory

Sampled every 3 seconds with `docker stats`. 100% CPU means one full core, out of the two
available.

| Container | Peak: CPU avg | Peak: CPU max | Peak: memory max | Limit |
|---|---|---|---|---|
| accounts | 9.6% | **97.3%** (logins) | 189 MB | 384 MB |
| trips | 6.7% | 35.1% | 146 MB | 384 MB |
| web | 6.4% | 66.3% | 71 MB | 384 MB |
| routing | 5.7% | 20.6% | 150 MB | 384 MB |
| postgres | 4.0% | 16.4% | 143 MB | 1 GB |
| payments | 3.2% | 31.2% | 83 MB | 384 MB |
| notifications | 2.5% | 28.1% | 100 MB | 384 MB |
| osrm-foot | 1.9% | 10.9% | 302 MB | 512 MB |

The rest (Traefik, Redis, osrm-car) stayed under 13% CPU and well under their limits. No container
came near its memory limit. The raw samples are in
[`load-test-results/`](load-test-results/), with the JMeter results (`.jtl`). To rebuild the JMeter
HTML dashboard, run `jmeter -g peak.jtl -o report`.

## 4. Bottleneck

**Trip search** is the slowest request that users make often. It produced the slowest request in
both runs (1.7 s and 1.4 s), and its 95th percentile is 2–4 times that of any other screen. One search:
1. reads trips from the Trips database;
2. asks Accounts for the rider's blocks;
3. asks Routing which trips the rider can walk to (walking routes from osrm-foot);
4. asks **Payments for a price once per matching trip**. A rider in a busy area had 13 matches, so 13
   calls for one search.

The four steps run one after another. The price calls in the last step run in parallel, but their
number grows with the number of matching trips. So search does more work, and puts more load on
Payments, as the app gets busier.

**Login** is the most CPU-heavy request. The CPU spike to 97% in Accounts came when all 50 users
logged in during the 1-minute ramp-up. Each login hashes the password with Argon2id (64 MB, slow on
purpose: [ADR 0020](../architecture/adr/0020-password-hashing.md)). Login's 95th percentile rose
from 0.5 s to 1.9 s as concurrent logins went up. That's the trade-off the ADR expected. Users log in rarely, so it doesn't
affect day-to-day use.

**Routing was not the bottleneck**, contrary to what the non-functional expectations predicted:
- a trip's route is computed once, when it's posted (142 ms at the 95th percentile in the baseline, 119 ms at peak);
- after that it's read back (30 ms);
- Routing's CPU stayed under 21% at peak.

## 5. Conclusion

- **50 users for 5 minutes with no errors or timeouts: met.** 0 errors in either run.
- **Detour quotes under 1 s: met** (28 ms at the 95th percentile in the baseline, 50 ms at peak).
- **Screens under 1 s: met** (the slowest, search, is 367 ms at the 95th percentile, in the baseline).
- **Route computation under 3 s: met** (142 ms at the 95th percentile in the baseline, 119 ms at peak).
- **500 users and 100 trips a day:** seeded at that size. Response times were the same at 20 and at 50 users, apart from login during the ramp-up ([section 4](#4-bottleneck)).

At our expected size, GetDrove is limited by the work in individual requests, not by CPU or
memory. The next step is to profile search and cut its per-trip Payments calls (#192).

**Limits of this test:**
- It ran on a laptop sized to match the server, not on the server itself, so cloud network latency
  isn't included.
- Stripe was replaced by stripe-mock.
- The local stack has no login rate limit. Production allows 10 logins a minute per IP at the gateway
  (since #530, in `infra/docker-compose.prod.yml` only). All 50 JMeter users log in from one IP in the
  first minute, so on the live configuration most of those logins would get 429. That's another reason
  this test can't be pointed at the live site as it is.
- It covers the morning peak only. The afternoon peak sends similar requests in the other direction.
- Two earlier runs were thrown out because the laptop went into standby partway through.

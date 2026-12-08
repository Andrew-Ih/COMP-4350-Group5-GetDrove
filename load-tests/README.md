# Load test (#191)

A JMeter test of the morning rush. It runs against the **local stack only**, capped to the live
server's size. Never seed or load-test the live site.

| File | What it is |
|---|---|
| `compose.load.yml` | Overrides `compose.yaml` to match the server: two CPU cores and production memory limits for every container. Payments checks saved cards against stripe-mock. |
| `seed_load.py` | Seeds 500 users (100 approved drivers, 400 riders, 1 admin), one trip to campus per driver on the next weekday morning, a saved card for every rider, and about 150 pending seat requests. Writes `data/riders.csv` and `data/drivers.csv`. |
| `getdrove.jmx` | The JMeter test plan. |

## What a user does in the test

**Riders** (80% of users by default), on each loop:
1. Open the ride page and check their profile, notifications and requests.
2. Poll a pending request, if they have one (the app does this every 10 seconds).
3. Search for trips that get them to campus on time.
4. Open the first match: pickups with prices, the route, and the walk to the pickup.
5. Some of the time, ask for a seat and then cancel, so the data stays the same between runs. Asking checks the saved card through Payments.

**Drivers** (20% of users by default), on each loop:
1. Check their profile and notifications.
2. Open their trip: requests with detour quotes, the trip day page, and the route.
3. Check their earnings.
4. Some of the time, post a trip home and then cancel it. This measures route computation.

Each user logs in once (Argon2id, deliberately slow) and keeps their token. A Constant Throughput
Timer paces all users together at the `rpm` property.

Not tested:
- **Place search:** it calls the outside Nominatim service.
- **Sign-up:** it sends emails.

## Run it

```sh
# 1. The capped stack, with stripe-mock
docker compose -f compose.yaml -f load-tests/compose.load.yml --profile payments-test up -d --build

# 2. Seed. Safe to rerun; anything already there is skipped.
LOAD_PASSWORD=<10+ characters> uv run python load-tests/seed_load.py

# 3. Baseline: 20 users at 200 requests a minute, 1 minute ramp-up + 5 minutes
cd load-tests
jmeter -n -t getdrove.jmx -Jpassword=<same password> -Jriders=16 -Jdrivers=4 -Jrpm=200 \
  -l results/baseline.jtl -e -o results/baseline-report

# 4. Peak: 50 users at the same rate per user
jmeter -n -t getdrove.jmx -Jpassword=<same password> -Jriders=40 -Jdrivers=10 -Jrpm=500 \
  -l results/peak.jtl -e -o results/peak-report
```

While a run is going, record CPU and memory per container in a second terminal:

```sh
while true; do docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}}' \
  | sed "s/^/$(date +%T),/" >> load-tests/results/stats.csv; sleep 5; done
```

`data/` and `results/` are gitignored.

**The trips expire.** The seed posts trips for the next weekday. Once that day has passed, reset the
database (`docker compose down -v`) and seed again.

## Properties (`-J`)

| Property | Default | Meaning |
|---|---|---|
| `password` | (none) | The `LOAD_PASSWORD` the seed used |
| `riders`, `drivers` | 16, 4 | Users in each group |
| `rpm` | 200 | Requests a minute, across all users |
| `rampup` | 60 | Seconds to start every user |
| `duration` | 360 | Seconds for the whole run, ramp-up included |
| `askPercent` | 20 | How often a rider with no pending request asks for a seat |
| `postPercent` | 10 | How often a driver posts a trip home |
| `host`, `port`, `protocol` | localhost, 80, http | Where the stack is |
| `data` | data | Folder with the CSVs |

## Caveats

- The saved-card check talks to stripe-mock, not Stripe. Real Stripe would add its network round trip to "ask for a seat".
- JMeter runs on the same machine. `compose.load.yml` keeps the app on cores 0 and 1, so JMeter uses the others.

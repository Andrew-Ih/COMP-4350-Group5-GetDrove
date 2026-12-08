# Edge and error case sweep (#193)

We tried to break every public endpoint the way a careless or hostile client would, and
checked that every error comes back as a clear Problem Details response. The sweep is a
script, so it can be run again after any change:
[`scripts/edge_case_sweep.py`](../../scripts/edge_case_sweep.py), with the hand-written
cases in [`scripts/edge_case_sweep_cases.py`](../../scripts/edge_case_sweep_cases.py).

**Result (6 December 2026, local stack with Accounts and Routing rebuilt from
`task/173-blocks-and-reports`, reusing the other running local services):**
524 checks on 77 endpoints, zero failures. Two share-link checks were exempted as not built yet (#79); share links were built afterwards (#551), so the exemption is removed and the sweep checks them like every other endpoint on its next run, before the release.
There were no 500s, no internal details in any response, and every error was Problem Details. We found one bug,
which is fixed (Payments crashed when no Stripe key was set). One finding is accepted (the API
docs are public, which the team chose), and share links answer 501 because they aren't built
yet. The checklist for every endpoint is in
[edge-case-sweep-results.md](edge-case-sweep-results.md).

This rerun includes the hand-written cases. The CLI now shares its case registry
with `edge_case_sweep_cases`, fixing a duplicate-module import that previously
skipped those cases when running the script directly. All four block/report
endpoint rows pass; blocking yourself returns `422 cannot_block_self`, and
reporting yourself returns `422 cannot_report_self`.

## 1. What it checks

The script reads the five contracts in `contracts/openapi/`, so a new endpoint is swept
automatically. It goes through the gateway, like the app does.

**On every public endpoint** (the generic cases):

| Case | Expected |
|---|---|
| No token | `401` |
| Forged tokens: garbage, a tampered signature, `alg: none`, another user's ID or a later expiry under the original signature | `401` |
| A path ID that isn't a UUID, or a document kind that doesn't exist | `422` |
| An ID that doesn't exist | `404` (or `403`) |
| A body that isn't JSON, a list, a string, an empty object, 2 MB of text | `422` (or `413`) |
| A form upload sent as JSON | `422` |

**Hand-written cases** (wrong user, wrong state, bad values in valid JSON):

- **Sign-up and login:** an email that isn't a UofM one, a short password, an email that's already registered. A wrong password and an unknown email get the same answer. A made-up verification token and a made-up refresh cookie are refused.
- **Roles:** a rider calling admin routes, or opening someone's licence. A driver whose application is still pending tries to post a trip.
- **Trips:** 0 or 7 seats, a departure in the past or without a timezone, a place outside Winnipeg, a latitude out of range, an unknown direction. In search: a latitude that isn't a number, a time that isn't a time, a missing direction.
- **Someone else's trip:** another driver tries to cancel, start, complete, or see its requests and trip day. Someone not on the trip reads or writes its chat. A driver asks for a seat on their own trip.
- **The wrong order:** completing a trip that hasn't started, starting it a week early, marking a pickup before it starts, cancelling twice, asking for a seat on a cancelled trip.
- **Accounts:** 9 stars, rating a trip you weren't on, blocking or reporting yourself, a blank car with a nonsense plate, an `.exe` uploaded as a licence.
- **Routing:** a walk from Toronto, a latitude out of range, an empty place search, a 5,000-character one.
- **The gateway:** every service's `/internal` routes must not be reachable from outside, including with `//`, `/./`, a percent-encoded `%69nternal` and `INTERNAL`. Each service's API docs pages (`/docs`, `/redoc`, `/openapi.json`) must be served, as docs/api/README.md promises.

**Every response must:**
- have the expected status, and one the contract documents for that endpoint;
- be `application/problem+json` with a `code`, and a `status` that matches;
- never be a 5xx, except a documented `503`;
- contain nothing internal: tracebacks, SQL, file paths, library names.

## 2. What we found

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | **Payments crash-looped on a local stack without a Stripe key.** `docker-compose.yml` passes an unset `PAYMENTS_STRIPE_SECRET_KEY` as `""`, and the settings check refused it because it doesn't start with `sk_test_`. Payments is meant to run without Stripe (card endpoints answer `503 payments_unavailable`), so anyone without a key couldn't use the local stack. The live site has a key, so it wasn't affected. | Medium | **Fixed in #193**: an empty key now means "no Stripe". `test_an_empty_key_means_no_stripe_instead_of_a_crash` sets the variable to `""` the way Compose does; it failed before the fix. |
| 2 | **The API docs are public.** Each service's Swagger UI (`/docs`), ReDoc (`/redoc`) and `openapi.json` are reachable through the gateway, locally and on the live site, for example `https://getdrove.duckdns.org/api/accounts/docs`. They list the `/internal` routes. Those routes still aren't reachable from outside (every attempt above failed), and the same contracts are in the repository, so this shows the API's shape but no data. | Low | **Accepted.** They're public on purpose: [docs/api/README.md](../api/README.md) points readers to them, and says the internal endpoints show up there but the gateway never exposes them. The same information is in `contracts/` in the repository, so hiding the pages wouldn't make it private. Hiding them would mean changing the live gateway's config before the final release for close to no gain. The sweep now checks that the pages *are* served, and that their `/internal` routes stay unreachable. |
| 3 | **Endpoints that weren't built yet answered `501`:** share links (`POST /trips/{id}/share`, `GET /trips/shared/{token}`, #79). `501` isn't in their contracts. | n/a | **Built since** (#551). They already refused missing and forged tokens; the exemption is removed (`NOT_BUILT` is empty), so the next run checks them in full. |

Nothing else failed. In particular:
- no request produced a 500;
- every forged token was refused by all five services;
- no response leaked internals;
- no `/internal` route could be reached from outside. The gateway refuses the plain paths and the `//` and `/./` forms. The percent-encoded `%69nternal` and upper-case `INTERNAL` forms do get past Traefik, because its `PathPrefix` is case-sensitive and doesn't decode them, but the services have no such route and answer 404. So nothing is reachable either way, but for those two it's the service, not the gateway, that stops them.

## 3. What the sweep leaves to other tests

- **Seat request states:** accepting someone else's request, accepting twice, a full trip, after departure, on a cancelled trip. Locally, a seat request needs a saved card, which needs a real Stripe test key, so the sweep can't make requests. Trips' API tests cover these rules (`services/trips/tests/`: `test_only_the_trips_driver_can_accept`, `test_accepting_when_no_seat_is_left_returns_seat_taken`, `test_accepting_twice_publishes_once`, `test_accepting_on_a_cancelled_trip_is_not_reported_as_seat_taken`, `test_a_finished_request_cannot_be_declined`, and others), and so do the seat concurrency tests.
- **Real Stripe:** the sandbox tests (#436).
- **The login rate limit:** live only (#190). It isn't swept locally.

## 4. Running it

It needs the local stack (`docker compose up --build -d`). It logs in as its own copies of the demo people (`getdrove.sweep.*`), so the demo data is left alone. Create them once with a password of your choice (10+ characters, local only). The accounts seed reads `demo.json` with the emails and plates changed.

macOS / Linux / Git Bash:

```bash
export SWEEP_PASSWORD='<a local password, 10+ characters>'
sed -e 's/getdrove[.]demo[.]/getdrove.sweep./g' -e 's/"plate": "GD/"plate": "SW/g' infra/seed/demo.json > sweep.json
docker compose exec -T -e SEED_PASSWORD="$SWEEP_PASSWORD" -e SEED_DEMO_ADMIN=true accounts python -m accounts.infrastructure.seed < sweep.json
rm sweep.json
uv run python scripts/edge_case_sweep.py --markdown docs/testing/edge-case-sweep-results.md
```

PowerShell:

```powershell
$env:SWEEP_PASSWORD = "<a local password, 10+ characters>"
(Get-Content infra\seed\demo.json -Raw) -replace 'getdrove\.demo\.', 'getdrove.sweep.' -replace '"plate": "GD', '"plate": "SW' |
  docker compose exec -T -e SEED_PASSWORD=$env:SWEEP_PASSWORD -e SEED_DEMO_ADMIN=true accounts python -m accounts.infrastructure.seed
uv run python scripts/edge_case_sweep.py --markdown docs/testing/edge-case-sweep-results.md
```

It prints each failure and a summary, and exits with 1 if anything failed. It only changes the sweep people's own data (it posts trips and cancels them), so it can be run again. **Never run it against the live site:** it logs in more often than the rate limit allows, and it posts trips.

To add a case, write a function in `edge_case_sweep_cases.py` with `@state_case`. It gets the `Sweep`, which can log in as any of the people (`s.auth("maya")`) and send requests (`s.send(...)`). It records each result with `s.report.add(endpoint, case, check(response, {expected statuses}))`.

# Accounts service

**Owner:** Fola

Sign-up with UofM email, verification, login and tokens, driver documents and approval, profiles, ratings, blocks and reports.

## Run locally

From the repo root:

```bash
uv sync
uv run --package accounts uvicorn accounts.infrastructure.main:app --reload --port 8001
```

Then open http://localhost:8001/health and the API docs at http://localhost:8001/docs.

Accounts needs PostgreSQL (`ACCOUNTS_DATABASE_URL`) and Redis (`ACCOUNTS_REDIS_URL`); the defaults point at the ones Docker Compose starts on localhost (`docker compose up postgres redis`). Without Redis, endpoints still work, but the outbox relay logs a warning every second and events wait in the outbox until Redis is back.

## Test and check

```bash
uv run pytest services/accounts
uv run mypy services/accounts/src
cd services/accounts && uv run lint-imports
```

The tests in `tests/integration/` start a throwaway PostgreSQL with testcontainers, so **Docker must be running**; without it they're skipped with a message. They set up the `accounts` user and schema the way `infra/postgres/init` does and run the real migrations.

## Database migrations

Tables live in the `accounts` Postgres schema:

| Table | What it holds |
|---|---|
| `users` | One row per student. Email stored lowercase and unique; password as an Argon2id hash ([ADR 0020](../../docs/architecture/adr/0020-password-hashing.md)). |
| `verification_tokens` | Email verification links (SHA-256 hashes only). Used ones are kept so a used link (400) can be told apart from an expired one (410). |
| `refresh_tokens` | "Stay logged in" tokens (SHA-256 hashes only), with `replaced_by_id` to detect a stolen token being reused. |
| `driver_profiles` | One row per student who has applied to drive or saved a vehicle (#8): status (`pending`, `approved`, `rejected`), vehicle, who decided and why. No row means status `none`. The documents themselves are in document storage; only their keys are here. |
| `reputation` | Ratings (as a sum and a count), completed trips, no-shows and late cancellations, for public profiles and Trips' lookup (#143, #168, #170, #134). No row means all zeros. |
| `rating_completions`, `rating_windows`, `ratings` | Completed trips as Accounts saw them, each driver and rider pair's 7-day rating window, and the ratings themselves (#167, [ADR 0031](../../docs/architecture/adr/0031-double-blind-ratings.md)) |
| `blocks`, `reports` | Who blocked whom, and reports, never shown to the reported user (#173) |
| `outbox` | Events waiting to be sent to Redis ([libs/events](../../libs/events/README.md)). |

After changing `adapters/persistence/tables.py`, with the database running and `ACCOUNTS_DATABASE_URL` set:

```bash
cd services/accounts
uv run alembic revision --autogenerate -m "add phone number"
uv run alembic upgrade head
```

- **Read the generated file before committing it.** `migrations/env.py` limits autogenerate to the `accounts` schema so it doesn't try to drop PostGIS's or other services' tables, but check anyway.
- **Never edit a migration once it's merged**: it may already have run on teammates' machines and the live server. Add a new one instead.
- A new column on a table that has data needs to allow blanks or have a default, or the migration fails on existing rows.
- `test_tables_py_and_the_migrations_agree` fails if `tables.py` changes without a migration.

## Making an admin

Admins approve or reject drivers (#127). There's no endpoint for it: someone who can run
commands where Accounts runs gives an existing account the role. Locally, with the stack
running:

```bash
docker compose exec accounts python -m accounts.infrastructure.make_admin ada@myumanitoba.ca
```

On the live server, the same command from `/opt/getdrove` with
`docker compose -f docker-compose.prod.yml exec ...`. The student must have an account
already, and gets the admin role at their next login (or within 15 minutes, when their
access token is refreshed).

### Removing an admin

```bash
docker compose exec accounts python -m accounts.infrastructure.remove_admin ada@myumanitoba.ca
```

The opposite of `make_admin` (#468), run the same way. It refuses to remove the last
admin, so the site always keeps one: make someone else an admin first. The role is gone
at their next token refresh, but a session they already have open keeps it until its
access token expires (up to 15 minutes). Someone who isn't an admin is left as they are.

## Layout

| Folder | What goes there |
|---|---|
| `src/accounts/domain/` | Entities, value objects, rules, domain errors. Pure Python. |
| `src/accounts/application/` | Use cases, and the ports (`ports.py`) they need. |
| `src/accounts/adapters/` | FastAPI routers (`api/`), SQLAlchemy tables and repositories (`persistence/`), HTTP clients, event consumers. |
| `src/accounts/infrastructure/` | App factory (`main.py`), settings, dependency wiring. |
| `tests/` | Tests, mirroring the layers. |

import-linter enforces that inner layers never import outer ones, and that `domain` and `application` never import FastAPI, SQLAlchemy or settings.

## API

The contract is [`contracts/openapi/accounts.json`](../../contracts/openapi/accounts.json): sign-up, verification, login and sessions, `GET /me` and the JWKS endpoint; driver status, documents and vehicle, and the admin review; public profiles; ratings; blocks and reports. Implementations must match it exactly, including error `code` values. The full list is in the [API documentation](../../docs/api/README.md#endpoints-at-a-glance).

`GET /internal/users?ids=...` gives names, ratings, no-shows and drivers' vehicles, for Trips (no emails). `GET /internal/blocks?userId=...` gives everyone a user blocked or was blocked by, for Trips' search and seat requests (#174). `GET /internal/contacts?ids=...` (1 to 50 IDs) gives first names and emails, for Notifications' emails ([#146](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/146)). Unknown IDs are left out. `/internal` paths are only reachable inside Docker (`http://accounts:8000/internal/...`); the gateway doesn't expose them.

## Events

| Event | Published when | Consumers |
|---|---|---|
| [`UserRegistered`](../../contracts/events/user-registered.v1.json) | A student signs up ([#4](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/4)) | Notifications sends the verification email ([#93](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/93)) |
| [`VerificationEmailRequested`](../../contracts/events/verification-email-requested.v1.json) | A student asks for a new link ([#5](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/5)); not for unknown or already-verified emails | Notifications sends the same email ([#93](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/93)) |

| [`DriverApproved`](../../contracts/events/driver-approved.v1.json), [`DriverRejected`](../../contracts/events/driver-rejected.v1.json) | An admin decides a driver application (#127) | Trips (its approved-driver list), Notifications |
| [`UserBlocked`](../../contracts/events/user-blocked.v1.json) | Someone blocks another user, once per block (#173) | None: Trips asks `/internal/blocks` when it needs to |

Events are saved to the `outbox` table in the same transaction as the change, then sent to the `events.accounts` Redis stream.

Accounts consumes Trips' events from `events.trips` (consumer group `accounts`), each handled once:

| Event | What Accounts does |
|---|---|
| `TripCompleted` | Counts the completed trip for the driver and picked-up riders, and opens their rating windows (#167, #168) |
| `RiderNoShow` | Adds one to the rider's no-show count (#170) |
| `DriverLateCancellation` | Adds one to the driver's late-cancellation count (#134) |

## Ratings (#167)

`POST /ratings` and `GET /ratings/pending` use the gateway prefix `/api/accounts`.
Accounts consumes `TripCompleted` from `events.trips`. The completion projection and
pair windows commit with the consumer's event-ID marker; retries cannot extend a
window. Missing direction is retained as unknown, with no rating windows or prompts
and no historical backfill. Eligible historical pairs receive 409 `rating_closed`;
ineligible pairs still receive 403 `not_on_trip`, and self-ratings retain their 422 error.
Only the driver and picked-up riders form rating pairs.

Each driver-rider window serializes submissions using a row lock. The unique
`(trip_id, rater_id, ratee_id)` constraint is a second safeguard. A reciprocal submission
releases that pair atomically; otherwise its ratings become visible at completion +
72 hours. Submission closes exactly at completion + seven days. Neither API exposes
another person's hidden rating or whether they submitted.

## Reputation (#168)

The public profile and `GET /internal/users` refresh rating sum/count from the shared
`RatingRepository.visible_received(user_ids, now)` query before returning, then commit
the same totals to `reputation`. Rating submission also refreshes both participants in
its transaction, including reciprocal and immediately-visible late submissions.
`Reputation.rating` retains the two-decimal average, or null with count zero when unrated.
Hidden ratings affect neither the public average nor its count. Trips' existing batch
HTTP lookup uses the internal endpoint, so driver request lists receive the same values;
no `RiderSummary.tripCount` field is added.

Time-only release at exactly completion + 72 hours needs no new event, submission or
background worker. An idle stored cache row retains its last observation until a rating
submission or profile read refreshes it; every public/internal read refreshes before
returning. Direct reads of this cache must not substitute for the clock-aware source.
Aggregation is implemented once in `application/reputation.py`, with batch queries and
writes rather than one query per rider.

Unchanged profile reads compare cached totals with the authoritative visible-only query
without writes or row locks, including unrated users with no reputation row. A changed
observation locks the requested users' rows in UUID order, samples the clock again and
recomputes before persisting; the optimistic snapshot is never written. SQL also avoids
an UPDATE (including `updated_at`) if another writer already stored the same totals.
Responses retain their sampled authoritative totals rather than substituting a cache
observation that changes concurrently. Changed batches may initialize zero rows as
stable lock keys. Queries and writes remain
batched, with no per-user query loop. Closing a read-only transaction with COMMIT creates
no reputation data write.

Rating sum/count updates preserve completed-trip and no-show counts; atomic completion
increments preserve rating totals. Only local database work runs under the ordered locks.
The existing public late-cancellation placeholder is unchanged (#134); this task adds no
no-show or late-cancellation counting/display feature.

The existing `TripCompleted` handler updates counters, its completion snapshot and rating
windows in the consumer transaction containing `processed_events`. Counter updates run
for each new event ID, independently of the per-trip rating-window guard. They include
the driver and distinct picked-up riders, exclude no-shows, and count the driver for an
empty/all-no-show roster. Missing direction still increments counts but creates no rating
windows/prompts. Repeated event IDs are skipped by the existing consumer; distinct IDs
for the same trip count separately under D5. Failure rolls back counters and event state
together. No second consumer, accounting ledger or worker is introduced.

### Deployment dependency

#168 must be present when the #167 consumer first handles completions if D5 accounting
is to include every event. Previously acknowledged `TripCompleted` events will not
replay automatically, and the per-trip snapshot cannot reconstruct per-event counts.
No historical backfill, direction inference or replay mechanism is added here.

The repository's latest recorded successful production deployment uses `fa711a9`
(before #523); the normal workflow deploys main, while develop only builds images.
There is no recorded production deployment of #167 alone. Live container versions and
out-of-band deployments could not be verified from repository evidence, so that remains
an unresolved rollout concern. Confirm the deployed Accounts version and any already
processed completions before release; do not assume missing counts will repair themselves.

#168 needs no new migration: the existing reputation columns and constraints support
both aggregates and counters. API/event contracts and generated frontend types are unchanged.

Migration `a167d0b1e001` (after `22fbf82057ee`) adds `rating_completions`,
`rating_windows`, `ratings`, and the shared consumer's `processed_events` and
`failed_events`. Apply it before starting the updated Accounts service. No existing
rows or contracts change, and no new events are published.

## No-shows (#170)

Accounts also consumes `RiderNoShow` from `events.trips` and adds one to the rider's
`no_show_count` in `accounts.reputation`, in the consumer's transaction. The consumer
skips event IDs it has already handled, so a redelivered event doesn't count twice. The
count shows on the rider's profile (`noShowCount`) and in the internal user lookup.

## Late cancellations (#134)

`DriverLateCancellation` from `events.trips` (a trip cancelled less than an hour before
departure) adds one to the driver's `late_cancellation_count` in `accounts.reputation`, the
same way. It shows on the public profile as `lateCancellationCount`.

Neither count is backfilled. `RiderNoShow` and `DriverLateCancellation` events from before
these handlers were deployed were already acknowledged by the `accounts` consumer group, so
counts start from the deploy.

## Blocking and reporting (#173)

Authenticated users can block with `PUT /api/accounts/blocks/{userId}` and unblock
with `DELETE` at the same path (both return 204). Repeated calls are harmless;
unblocking removes only the caller's outgoing block. Self-blocking returns
422 `cannot_block_self`; an unknown target returns 404 `user_not_found`.
`GET /api/accounts/blocks` lists the caller's outgoing blocks, newest first.

`POST /api/accounts/reports` stores a private report with `userId`, a reason
(`unsafe_driving`, `no_show`, `harassment`, `inappropriate`, or `other`), optional
`tripId`, and optional trimmed `details` (up to 1,000 characters). It returns only
an ID and creation time. Repeated reports are allowed and the trip ID is stored
without verification. Self-reporting returns 422 `cannot_report_self`. Reports
have no public read endpoint and do not publish notifications to the reported user.

Blocks and `UserBlocked` outbox events commit in one transaction. Concurrent
retries create one block and one event; unblocking and blocking again creates a
new event. `GET /internal/blocks?userId=...` returns the distinct union of incoming
and outgoing block partners for Trips. It is excluded from the public gateway.
Trips search and seat-request enforcement is the separate consumer task #174;
existing bookings, cancellation, chat, history and ratings stay unchanged.

The `a173b10c0001` migration adds `accounts.blocks` and `accounts.reports`.

### Known limitation: report retention

Reports currently reference the reporter with `ON DELETE CASCADE`. Deleting a
reporter's account therefore also deletes the reports they submitted about other
users. Reports are also deleted when the reported account is deleted. Preserving
safety records after account deletion would require a separate retention decision
and migration, such as making the reporter reference nullable with `ON DELETE SET NULL`.

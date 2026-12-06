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
| `reputation` | Ratings (as a sum and a count), completed trips and no-shows, for public profiles and Trips' lookup (#143). No row means all zeros. Recorded from Sprint 3. |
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

The contract is [`contracts/openapi/accounts.json`](../../contracts/openapi/accounts.json): sign up, verify, resend verification, log in, refresh, log out, `GET /me` and the JWKS endpoint. Implementations must match it exactly, including error `code` values.

`GET /internal/contacts?ids=...` (1 to 50 IDs) gives first names and emails, for Notifications' emails ([#146](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/146)). Unknown IDs are left out. `/internal` paths are only reachable inside Docker (`http://accounts:8000/internal/...`); the gateway doesn't expose them.

## Events

| Event | Published when | Consumers |
|---|---|---|
| [`UserRegistered`](../../contracts/events/user-registered.v1.json) | A student signs up ([#4](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/4)) | Notifications sends the verification email ([#93](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/93)) |
| [`VerificationEmailRequested`](../../contracts/events/verification-email-requested.v1.json) | A student asks for a new link ([#5](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/5)); not for unknown or already-verified emails | Notifications sends the same email ([#93](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/93)) |

Events are saved to the `outbox` table in the same transaction as the change, then sent to the `events.accounts` Redis stream.

## Ratings (#167)

`POST /ratings` and `GET /ratings/pending` use the gateway prefix `/api/accounts`.
Accounts consumes `TripCompleted` from `events.trips`. The completion projection and
pair windows commit with the consumer's event-ID marker; retries cannot extend a
window. Missing direction is retained as unknown, with no rating windows or prompts
and no historical backfill. Only the driver and picked-up riders form rating pairs.

Each driver-rider window serializes submissions using a row lock. The unique
`(trip_id, rater_id, ratee_id)` constraint is a second safeguard. A reciprocal submission
releases that pair atomically; otherwise its ratings become visible at completion +
72 hours. Submission closes exactly at completion + seven days. Neither API exposes
another person's hidden rating or whether they submitted.

`RatingRepository.visible_received(user_ids, now)` is the visible-only read boundary
for #168. Its clock predicate includes ratings released by time alone, without another
submission or a background write. A late rating is visible from its own creation,
never backdated. #168 must use that predicate for aggregation and handle timed releases;
this task does not update reputation or completed-trip counters. Counter deduplication
remains per event ID (D5), independently of the per-trip replay guard used to prevent
reopening rating windows.

### Integration with #168

Reuse the existing `TripCompleted` handler and consumer transaction. Each envelope's
ID, trip, driver, picked-up rider IDs, departure/completion times and nullable direction
are retained immutably in `trip_completion_events`, even if that trip already has a
rating snapshot. Repeated event IDs add nothing. Different event IDs remain separate
(D5), including historical events without direction and trips with no eligible riders.
The first per-trip `rating_completions` snapshot alone controls rating eligibility;
later envelopes cannot reopen its windows or backfill its direction.

#168 can process the retained facts in its own database transaction, recording which
completion event IDs its counters have applied. That lets it include facts received
before #168 was deployed without replaying Redis or reimplementing event parsing,
participant selection or transport deduplication. The consumer's `processed_events`
marker means facts were retained, not that reputation was updated. #168 must keep
those two responsibilities separate. It need not register a second stream handler
(which would replace the existing handler for that event type/version).

For averages, group `visible_received(user_ids, now)` by ratee and use each rating ID
once to compute sum/count. Profile/internal-profile reads must use this clock-aware
source (or refresh stored aggregates from it) to reflect the exact 72-hour boundary.
Submission-triggered updates alone would miss timed releases; a periodic refresh alone
could lag that boundary. Do not read unfiltered ratings or wait for a new event.
Effective visibility is `max(created_at, reveals_at)`, matching the query's two timestamp
predicates. #167 adds no counters, aggregation, accounting workers or visibility events.

Migration `a167d0b1e001` (after `22fbf82057ee`) adds `trip_completion_events`,
`rating_completions`, `rating_windows`, `ratings`, and the shared consumer's `processed_events` and
`failed_events`. Apply it before starting the updated Accounts service. No existing
rows or contracts change, and no new events are published.

# Trips service

**Owner:** Andrew

Posting trips (one-off and recurring), search, seat requests, accept/decline, auto-accept, seats, trip execution and share links.

## Run locally

From the repo root:

```bash
uv sync
uv run --package trips uvicorn trips.infrastructure.main:app --reload --port 8002
```

Then open http://localhost:8002/health and the API docs at http://localhost:8002/docs.

## Test and check

```bash
uv run pytest services/trips
uv run mypy services/trips/src
cd services/trips && uv run lint-imports
```

## Database migrations

Tables live in the `trips` Postgres schema. With the database running and `TRIPS_DATABASE_URL` set:

```bash
cd services/trips
uv run alembic revision --autogenerate -m "create users table"   # after changing adapters/persistence/tables.py
uv run alembic upgrade head
```

## Layout

| Folder | What goes there |
|---|---|
| `src/trips/domain/` | Entities, value objects, rules, domain errors. Pure Python. |
| `src/trips/application/` | Use cases, and the ports (`ports.py`) they need. |
| `src/trips/adapters/` | FastAPI routers (`api/`), SQLAlchemy tables and repositories (`persistence/`), HTTP clients, event consumers. |
| `src/trips/infrastructure/` | App factory (`main.py`), settings, dependency wiring. |
| `tests/` | Tests, mirroring the layers. |

import-linter enforces that inner layers never import outer ones, and that `domain` and `application` never import FastAPI, SQLAlchemy or settings.

## API

See the [Trips OpenAPI contract](../../contracts/openapi/trips.json).

## Events

`TripPosted`, `TripCancelled`, and `DriverLateCancellation` are recorded transactionally
and relayed to `events.trips`.

## Cancelling a trip (#132)

`POST /{trip_id}/cancel` (gateway path `POST /api/trips/{trip_id}/cancel`) requires
authentication. Only the trip's driver can cancel it. The trip must be scheduled and its
departure must be in the future. The endpoint returns the updated trip with status
`cancelled`. It returns `403 not_trip_driver` for another user, `404 trip_not_found`
for an unknown trip, and `409 trip_not_cancellable` when the trip can no longer be cancelled.

Cancelled trips disappear from search and remain visible in the driver's upcoming My trips
until departure. The cancellation closes pending and accepted seat requests and clears
their pickup order. The trip, requests, and outbox records commit together.

- [`TripCancelled` v1](../../contracts/events/trip-cancelled.v1.json) carries the trip,
  driver, departure time, series ID if applicable, and affected rider IDs. Payments can
  release holds, Notifications can tell riders, and Routing can remove the route.
- [`DriverLateCancellation` v1](../../contracts/events/driver-late-cancellation.v1.json)
  also records the cancellation time when the driver cancels less than one hour before
  departure.

Trips also consumes Accounts' events from `events.accounts` (consumer group `trips`), so
it needs Redis to run:

| Event | What Trips does |
|---|---|
| `DriverApproved` | Adds the driver to `approved_drivers`, so they can post trips (#11, [ADR 0023](../../docs/architecture/adr/0023-approved-drivers-read-model.md)) |
| `DriverRejected` | Removes them from it |

Each event is handled once (`processed_events`); one that keeps failing is parked in
`failed_events` after 5 tries ([libs/events](../../libs/events/README.md)).

## Who can post (#11)

Only approved drivers: `POST /api/trips` answers `403 driver_not_approved` for anyone not
in `approved_drivers`. Approval is decided in Accounts (an admin approves the driver's
documents) and reaches Trips through the `DriverApproved` event, usually within a second.
Locally, to let a test account post, approve it through Accounts: upload documents and a
vehicle on the driver page, then approve it as an admin (`make_admin`, see the Accounts
README).

## Posting one-off trips (#94)

`POST /` (gateway: `POST /api/trips/`) requires authentication and keeps the
existing API contract. Routing responses must contain the requested `tripId` and
non-negative integer metrics that fit PostgreSQL INTEGER columns. Malformed
responses, timeouts, and HTTP failures return `503 routing_unavailable`.
The local Routing URL defaults to `http://localhost:8003`, matching Routing's
documented development port; Docker supplies `TRIPS_ROUTING_URL` separately.

A successful request commits the Trip and a `TripPosted` outbox record in one
PostgreSQL transaction. Failures roll both back. The application depends on a
framework-free `TripEvents` port; the adapter uses the existing events library.
The lifespan runs its outbox relay against `TRIPS_REDIS_URL` (default
`redis://localhost:6379/0`). Redis outages leave events pending for retry and do
not undo committed trips.

`TripPosted` version 1 is published on `events.trips` with payload
`{"tripId": "<UUID>"}` and the standard event envelope/correlation ID. It contains
no home coordinates, address labels, or driver identity. Consumers must handle
redelivery idempotently. The producer payload is defined in `adapters/events.py`;
agree any additional fields with consumers before extending this contract.

### Database tests

With Docker running, the database tests start their own throwaway PostgreSQL
(testcontainers, the `trips_database` fixture in `tests/conftest.py`), with a `trips`
user and schema like `infra/postgres/init` and the real migrations applied. There's
nothing to set up; without Docker they're skipped with a message. Tests commit to verify
visibility through another connection and clean up their own Trip/outbox rows.
Routing is mocked; these tests do not exercise a live Routing server or Redis.

### Cross-service consistency: team decision required

The PostgreSQL transaction cannot roll back a route already stored by Routing.
A database/outbox failure after Routing succeeds can leave an orphan route. A
Routing timeout is ambiguous: the remote write may finish after the client stops
waiting. Retrying the public POST creates a new Trip ID and can create duplicates
if the original PostgreSQL commit succeeded but its response was lost.

Recommended follow-up: agree a stable request idempotency key and a durable
compensation/reconciliation workflow with the Routing team. Failed route writes
need retryable cleanup (including retention of private route geometry); a single
best-effort delete is insufficient when cleanup itself fails. Routing's existing
same-Trip-ID replacement contract helps internal retries, but does not make the
public POST idempotent. The outbox makes Trip/event persistence atomic, not the
Routing write. No compensation API, automatic public-POST retry, pending-Trip
workflow, or Routing service change is introduced here.

Routing computes the route with OSRM (#24). If Routing or OSRM is down, the
Trips adapter maps the failure to the existing 503 response and nothing is saved.

## Searching for trips (#97)

`GET /search?lat=&lng=&direction=&time=` (gateway: `GET /api/trips/search`) requires authentication and returns the trips that pass near the rider, soonest departure first.

1. **Candidates** (this service): scheduled trips in the rider's direction with a free seat that haven't left yet, excluding the rider's own. Going to campus, `time` is when the rider wants to arrive: trips arriving in the hour before it. Leaving campus, it's when they want to leave: trips departing in the hour after it. Both ends are included.
2. **Matching** (Routing, `POST /internal/matches`): which candidates the rider can walk to, with a pickup point on the route, the walking time, and how far the rider rides. No candidates means Routing isn't called.
3. **Cost** (Payments, `POST /internal/quotes`): the rider's share for how far they ride. Going to campus that's from the pickup to campus (Routing's `riderDistanceMeters`); leaving campus it's from campus to the drop-off (the trip's distance minus it). A price is optional: if Payments fails or is slow (2 s timeout), the trip is still shown with `cost: null`. Until the quote endpoint lands (#99), Payments answers 501, so every cost is null.

Each result is the trip as a rider sees it: the driver's own end (`origin` going to campus, `destination` leaving it) is null, so their home area is never shown. If Routing can't answer, the search fails with 503 `routing_unavailable`; an empty list is a normal result. The rider's location is only passed to Routing, never stored.

Settings: `TRIPS_PAYMENTS_URL` (default `http://localhost:8004`; Docker Compose sets `http://payments:8000`).

`TRIPS_ACCOUNTS_URL` (default `http://localhost:8001`; Docker Compose sets `http://accounts:8000`) is the Accounts service, used for the riders' names, ratings and no-shows on the driver's request list (#139).

## Trip detail (#30)


`GET /{tripId}?lat=&lng=&exclude=` (gateway: `GET /api/trips/{tripId}`) requires authentication and returns one trip, whatever its status:

- **`trip`:** the driver's own end (`origin` going to campus, `destination` leaving it) is `null` for everyone but the trip's driver, as in search.
- **`pickups`:** with the rider's `lat` and `lng`, up to 3 pickup points from Routing (`POST /internal/pickup-points`, #29), best first, each with its walking time and the rider's `cost`. Priced like search (`ride_meters`: from the pickup to campus going to campus, from campus to the drop-off leaving it), so the first point and its cost match what search showed for the same trip and spot. `exclude` (the IDs of points the rider rejected, #136) is passed on to Routing, which then offers the next best.
  - Empty without `lat`/`lng`, for the trip's own driver (they can't ride it), for a trip that isn't scheduled any more, and for a trip with no stored route (Routing's 404).
  - If Payments can't price a point, it's still shown, with `cost: null`.
- **`vehicle`** and **`myRequest`** are `null` for now: they come with seat requests (#34) and the driver's vehicle from Accounts.

404 `trip_not_found` for an unknown trip, 422 if only one of `lat` and `lng` is sent, 503 `routing_unavailable` if Routing can't work out the pickup points. The rider's location is only passed to Routing, never stored.

## Trip day and execution (#156)

The shared Sprint 3 contracts define `GET /{tripId}/day`, `POST /{tripId}/start`,
`POST /{tripId}/passengers/{requestId}/picked-up`, `/no-show`, and
`POST /{tripId}/complete`. Each returns `TripDay`; gateway prefix: `/api/trips`.
All require authentication. Only the owning driver can mutate the selected occurrence.
The driver sees the full roster; an accepted rider sees only their own passenger entry,
the total passenger count, and the driver's name, rating, and vehicle. Neither view
contains private home coordinates, walking time, contact details, or fares.

Starting is allowed at exactly departure minus 30 minutes and any time later. It
changes scheduled to in_progress, snapshots accepted requests into `trip_passengers`
as waiting, and expires pending requests using the database clock. Booking statuses
remain separate from execution outcomes. A waiting passenger can be marked picked_up
or no_show, once. Completion requires an in_progress trip and no waiting passengers;
an empty trip can start and complete. Repeated or invalid actions return the shared
409 codes and create no further events. Normal booking changes recheck the trip
after acquiring its lock, so they cannot change the roster after a concurrent start.

The existing trip-row lock serializes lifecycle, cancellation, and booking actions.
Trip state, passenger state, pending expiry, and `TripStarted`, `RiderPickedUp`,
`RiderNoShow`, or `TripCompleted` outbox rows commit together. Events use the shared
v1 payloads without locations or contact details. Delivery is at least once;
downstream consumers must deduplicate. The start roster survives later payment-failure
updates to a booking; #156 does not change Payments' behavior or decide compensation.

The read and updated mutation responses batch profile lookups through the existing
Accounts `/internal/users` contract and reuse the vehicle lookup. Missing required
profiles or an Accounts outage return `503 accounts_unavailable`. Enrichment runs
outside the database transaction, so failure leaves state and the outbox unchanged.
After enrichment, the trip is locked again and authorization, state and roster are
revalidated. If an accept, cancellation or payment failure changed the roster, the
lock is released and the new snapshot is enriched before retrying. Only the final
validated transition and event are written in the transaction. Polling likewise
revalidates access after enrichment. No remote HTTP call holds a trip lock.
After three changing-roster snapshots, the request returns 503 accounts_unavailable
with a retry message and no lifecycle writes, rather than retrying indefinitely.

Routing's shared `GET /internal/trips/{tripId}/pickup-plan` supplies planned order and
times. A missing, unavailable, invalid, or roster-mismatched plan produces null order
and times; stored pickup order still determines fallback display order. No planned
times are fabricated. On from_campus trips, `plannedPickupAt` is the time at the
rider's drop-off, as the shared schema specifies; departure is the campus pickup.

Follow-ups requiring the other owners: implement Routing #160/#161 (including its
accepted-stop input and freeze/reconciliation behavior), Payments #71/#155, Accounts
#167/#170, and Notifications #158/chat closure. No new expiry event is defined here;
notifications to pending riders whose requests expire at start need team agreement.
Any no-show waiting period or change to rating eligibility also needs agreement.
Pre-existing in_progress/completed rows have unknown lifecycle timestamps (null);
the migration does not fabricate historical start times or emit historical events.
An old in_progress row without a recorded start returns 409 trip_not_in_progress
for passenger marking or completion, with a reconciliation message. Legacy rows
without a roster need reconciliation before their execution history is available;
accepted bookings are not guessed to have been picked up or no-shows.

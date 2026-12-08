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

Every change below is saved with its event in the outbox, in one transaction, and relayed to
`events.trips` ([libs/events](../../libs/events/README.md)). The full table of events and
their consumers is in the [API documentation](../../docs/api/README.md#events).

| Publishes | When |
|---|---|
| `TripPosted` | A trip is posted |
| `SeatRequested`, `RequestAccepted`, `RequestDeclined`, `RequestCancelled` | Seat requests and decisions (auto-accept publishes `RequestAccepted` directly) |
| `TripCancelled`, `DriverLateCancellation` | A trip is cancelled; the second only within an hour of departure |
| `TripStarted`, `RequestExpired`, `RiderPickedUp`, `RiderNoShow`, `TripCompleted` | The trip day (#156) |

| Consumes | From | What Trips does |
|---|---|---|
| `DriverApproved`, `DriverRejected` | `events.accounts` | Keeps `approved_drivers` ([ADR 0023](../../docs/architecture/adr/0023-approved-drivers-read-model.md)) |
| `PaymentFailed` | `events.payments` | Marks the request `payment_failed` and frees the seat |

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

### Known limitation: a route can outlive a failed post

The PostgreSQL transaction cannot roll back a route already stored by Routing.
A database/outbox failure after Routing succeeds can leave an orphan route. A
Routing timeout is ambiguous: the remote write may finish after the client stops
waiting. Retrying the public POST creates a new Trip ID and can create duplicates
if the original PostgreSQL commit succeeded but its response was lost.

Not done, and listed as technical debt: a stable request idempotency key and a durable
compensation/reconciliation workflow with the Routing team. Failed route writes
need retryable cleanup (including retention of private route geometry); a single
best-effort delete is insufficient when cleanup itself fails. Routing's existing
same-Trip-ID replacement contract helps internal retries, but does not make the
public POST idempotent. The outbox makes Trip/event persistence atomic, not the
Routing write. No compensation API, automatic public-POST retry, pending-Trip
workflow, or Routing service change exists. In practice the orphan route is harmless (no trip
points to it), and duplicates need the response to be lost after a successful commit.

Routing computes the route with OSRM (#24). If Routing or OSRM is down, the
Trips adapter maps the failure to the existing 503 response and nothing is saved.

## Searching for trips (#97)

`GET /search?lat=&lng=&direction=&time=` (gateway: `GET /api/trips/search`) requires authentication and returns the trips that pass near the rider, soonest departure first.

1. **Candidates** (this service): scheduled trips in the rider's direction with a free seat that haven't left yet, excluding the rider's own. Going to campus, `time` is when the rider wants to arrive: trips arriving in the hour before it. Leaving campus, it's when they want to leave: trips departing in the hour after it. Both ends are included.
2. **Block checks** (Accounts, `GET /internal/blocks?userId=...`): remove candidates whose driver blocked the rider or was blocked by them (#174). The lookup is required even when there are no candidates; unknown block status returns 503 `accounts_unavailable`.
3. **Matching** (Routing, `POST /internal/matches`): which candidates the rider can walk to, with a pickup point on the route, the walking time, and how far the rider rides. No candidates means Routing isn't called.
4. **Cost** (Payments, `POST /internal/quotes/batch`): the rider's share for how far they ride, for every match in one call (#192; more than 100 matches are sent in chunks). Going to campus that's from the pickup to campus (Routing's `riderDistanceMeters`); leaving campus it's from campus to the drop-off (the trip's distance minus it). A price is optional: if Payments fails or is slow (2 s timeout), the trips are still shown with `cost: null`. A reply with the wrong number of quotes counts as no reply, so a price can never land on the wrong trip.

Each result is the trip as a rider sees it: the driver's own end (`origin` going to campus, `destination` leaving it) is null, so their home area is never shown. If Routing can't answer, the search fails with 503 `routing_unavailable`; an empty list is a normal result. The rider's location is only passed to Routing, never stored.

Settings: `TRIPS_PAYMENTS_URL` (default `http://localhost:8004`; Docker Compose sets `http://payments:8000`).

`TRIPS_ACCOUNTS_URL` (default `http://localhost:8001`; Docker Compose sets `http://accounts:8000`) is the Accounts service, used for block checks (#174) and the riders' names, ratings and no-shows on the driver's request list (#139).

## Blocked users in search and seat requests (#174)

Trips uses Accounts' `GET /internal/blocks?userId=...` contract from #173. Accounts
returns `userId` and `blockedUserIds`, combining incoming and outgoing blocks. Trips
checks that the response belongs to the requested user and validates every UUID.
It performs a fresh lookup for each search and each eligible new seat request;
block lists are not cached in Trips.

- **Search:** `GET /api/trips/search` excludes every trip whose driver is in the
  rider's combined block list, before sending candidates to Routing or pricing
  their matches. This applies in both travel directions. If every candidate is
  blocked, the result is an empty list and Routing and Payments are not called.
- **Seat requests:** after the existing trip-eligibility checks,
  `POST /api/trips/{tripId}/requests` returns 403 `blocked` if either the rider or
  driver blocked the other. The check happens before Payments, Routing, saving a
  request or publishing an event. It also applies when auto-accept is enabled;
  a refused request takes no seat.
- **Accounts unavailable:** a timeout, non-200 status, malformed block list or
  response for another user returns 503 `accounts_unavailable`. Unknown block
  status never becomes an unfiltered search, an empty successful search or a
  saved request. Search checks this even when its database found no candidates.

Unrelated blocks do not prevent a search match or a new request. Existing pending
and accepted bookings, cancellation, chat, history and rating access are unchanged.
Block status reflects Accounts' state when the lookup runs; this does not cancel
bookings created before a later block.

Accounts' #173 block lookup must be deployed before enabling this Trips version.
This change uses the merged contracts and requires no new Trips migration, public
API shape or event schema. Adapter tests cover empty, invalid and unavailable
responses. Search and seat-request tests cover both block directions, unrelated
users, refusal without saved requests/events, and auto-accept enabled or disabled.

`TRIPS_AUTO_ACCEPT_MAX_NO_SHOWS` (default `2`) is the most no-shows a rider can have and still
be auto-accepted (#171). It's the same for every driver. A rider over it, or one whose count
Accounts can't give, waits for the driver, who sees the count on the request and can still
accept. With auto-accept on, Accounts is now asked for every new request, not only when the
driver set a minimum rating.

## Trip detail (#30)

`GET /{tripId}?lat=&lng=&exclude=` (gateway: `GET /api/trips/{tripId}`) requires authentication and returns one trip, whatever its status:

- **`trip`:** the driver's own end (`origin` going to campus, `destination` leaving it) is `null` for everyone but the trip's driver, as in search.
- **`pickups`:** with the rider's `lat` and `lng`, up to 3 pickup points from Routing (`POST /internal/pickup-points`, #29), best first, each with its walking time and the rider's `cost`. Priced like search (`ride_meters`: from the pickup to campus going to campus, from campus to the drop-off leaving it), so the first point and its cost match what search showed for the same trip and spot. `exclude` (the IDs of points the rider rejected, #136) is passed on to Routing, which then offers the next best.
  - Empty without `lat`/`lng`, for the trip's own driver (they can't ride it), for a trip that isn't scheduled any more, and for a trip with no stored route (Routing's 404).
  - If Payments can't price a point, it's still shown, with `cost: null`.
- **`vehicle`:** the driver's car with its plate, for the trip's driver and riders with an accepted request only (from Accounts' `/internal/users`); `null` for everyone else.
- **`myRequest`:** your pending or accepted request on this trip, if you have one.

404 `trip_not_found` for an unknown trip, 422 if only one of `lat` and `lng` is sent, 503 `routing_unavailable` if Routing can't work out the pickup points. The rider's location is only passed to Routing, never stored.

## Trip day and execution (#156)

`GET /{tripId}/day` returns status, the driver and car, and passengers with planned
pickup times. The driver sees the roster; an accepted rider sees only their entry.
Private home locations, walking time, contact details and fares are not returned.

Only the trip's driver can `POST /{tripId}/start`,
`POST /{tripId}/passengers/{requestId}/picked-up` or `/no-show`, and
`POST /{tripId}/complete`. Starting is allowed from 30 minutes before departure:
accepted requests become waiting passengers and pending requests expire.
Each expired pending request publishes `RequestExpired` alongside `TripStarted`.
Passenger outcomes are separate from booking status and cannot be reversed. All passengers
must be marked before completion; an empty roster is allowed. Invalid or repeated
actions return 409. Each action affects one occurrence.

Lifecycle writes and their outbox events commit in one transaction under the trip
row lock. Response enrichment happens after commit: 503 `accounts_unavailable`
means the names cannot be loaded, but the action is already recorded. Poll `/day`
to recover its state; repeating the action returns 409 without another event.
GET does not lock the trip. Routing's pickup plan supplies order and planned times;
if unavailable or mismatched, these fields are null and stored order is retained.
On from_campus trips, `plannedPickupAt` is the drop-off time; departure is pickup
on campus. All paths use the gateway prefix `/api/trips` and require authentication.

## Auto-accept and the no-show limit (#41, #171)

A driver's auto-accept rules (`GET`/`PUT /api/trips/auto-accept`) accept a new request in
the same transaction it's created in when it adds less than the chosen detour, the rider's
rating is high enough (riders with no ratings yet pass) and a seat is free. A rider with
more no-shows than `TRIPS_AUTO_ACCEPT_MAX_NO_SHOWS` (default 2, so 3 or more) is never
auto-accepted: their request waits for the driver. If Accounts can't say how many no-shows
a rider has, the request waits too, so auto-accept never fails open.

## Share links (#79, #81)

`POST /{tripId}/share` gives an accepted rider a link to a public page about their trip;
`GET /shared/{token}` (no login) shows it. The token is the trip ID, the request ID and an
expiry, signed with HMAC-SHA256 using `TRIPS_SHARE_SECRET` (required in production, at least
32 characters). There's no table: each time the link is opened, Trips checks the signature
and expiry, then that the trip is scheduled or in progress and the rider is still on it.
Otherwise it answers `410 share_link_expired`, or `404` for a link we never issued. The
page only shows the contract's allowlisted fields: first names, the car, the pickup label,
times and status ([ADR 0032](../../docs/architecture/adr/0032-share-links-as-signed-tokens.md)).
`TRIPS_PUBLIC_URL` is the site the link points to.

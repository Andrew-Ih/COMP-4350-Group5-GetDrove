# API contracts

The agreed interfaces between services and the frontend (issue #108). A contract is written **before** the code behind it, so the frontend and other services can build against it straight away.

| Folder | What's in it |
|---|---|
| `openapi/<service>.json` | Each service's OpenAPI spec, generated from its code. Paths are relative to `/api/<service>` (the spec's `servers` entry). |
| `events/<event>.v<N>.json` | JSON Schema of each shared event, generated from `libs/events/src/events/catalog/`. |

You can also browse each service's contract in Swagger UI: `http://localhost/api/<service>/docs` with Docker Compose running, or `http://localhost:<port>/docs` when running one service with uv.

## How to write a contract

1. In your service, add the Pydantic request/response models to `adapters/api/schemas.py`, with `examples`, and the routes to a router in `adapters/api/`. Handlers return **501 Not Implemented** until the real code is written. Trips (`services/trips/src/trips/adapters/api/`) is the reference example.
2. Document every error the endpoint can return with `responses={...}` and its `code`.
3. Regenerate the specs and commit them with your change:
   ```bash
   uv run python scripts/export_openapi.py
   ```
4. Open a PR. **The consumers of the contract approve it** before anyone builds against it (for example, the frontend approves public endpoints; Trips approves Routing's internal endpoints).
5. Changing a contract later works the same way: change the code, regenerate, and get the consumers' approval. Never rename or remove a field or error `code` without telling the team.

## Keeping contracts and code in sync

The files in `contracts/` are generated from the code, and CI checks they still match (#178):

| Check | What it compares | Fix when it fails |
|---|---|---|
| Backend checks: **Contracts match the code** | Each service's OpenAPI spec (from FastAPI) and each event's JSON Schema (from `libs/events`) with `contracts/openapi/` and `contracts/events/`. A file whose endpoint or event was removed also fails it. | `uv run python scripts/export_openapi.py`, then commit the changed files |
| Frontend checks: **API types match the contracts** | `web/src/shared/api/generated/` with `contracts/openapi/` | `cd web && npm run api:generate`, then commit |

So when you change an API or an event:

1. Change the code (schemas, routes, `responses={...}`, or the event in `libs/events`).
2. Regenerate: `uv run python scripts/export_openapi.py`, then `cd web && npm run api:generate`.
3. Commit the code and the regenerated files together. The contract diff is what reviewers check, and the consumers approve it as above.

Both checks also run locally with `bash scripts/check.sh`.

## Conventions (all services)

| Topic | Rule |
|---|---|
| URLs | Public: `/api/<service>/...` through the gateway, plural nouns (`/api/trips`, `/api/trips/{id}/requests`). Service-to-service: `/internal/...`, never exposed by the gateway. |
| JSON fields | **camelCase** (Pydantic models use a camelCase alias generator) |
| IDs | UUIDs |
| Times | ISO 8601 **with a timezone**, sent in UTC: `2026-10-20T13:10:00Z` |
| Money | Integer **cents** plus `currency` (`"CAD"`): `{"amountCents": 420, "currency": "CAD"}` |
| Distances and durations | Integer `...Meters` and `...Seconds` |
| Places | `{"label": "Osborne St & River Ave", "lat": 49.881, "lng": -97.144}` |
| Auth | `Authorization: Bearer <access token>` from Accounts; missing or invalid token gives 401, not allowed gives 403 |
| Status codes | 200 read · 201 created · 204 no content · 401 · 403 · 404 · 409 conflict · 422 invalid input · 503 a dependency is down |
| Errors | Problem Details (RFC 9457, `application/problem+json`) with a stable `code` and the `requestId`; 422s list the invalid fields in `errors`. See [libs/common-web](../libs/common-web/README.md). |
| Empty results | An empty list with 200, not 404 |
| Lists that can grow large | `?limit=&cursor=` pagination, with `nextCursor` in the response (for example `GET /api/payments/earnings/trips`) |
| Privacy | Never return a user's home address or exact location to another user; drivers' and riders' private ends of a trip are `null` for others |
| Events | The envelope from [libs/events](../libs/events/README.md); payloads carry IDs and only the data consumers need |

## Sprint 1 contracts

| Contract | Service | Consumers | Status |
|---|---|---|---|
| Post trip, my trips, trip detail, search | Trips | Frontend | Built |
| Signup, verify, resend, login, refresh, logout, `GET /me`, JWKS | Accounts | Frontend, all services (JWKS) | Built |
| `UserRegistered` event (`libs/events/src/events/catalog/`) | Accounts | Notifications | Built |
| `VerificationEmailRequested` event (`libs/events/src/events/catalog/`) | Accounts | Notifications | Built |
| Compute route, find matches, route geometry | Routing | Trips, frontend (geometry) | Built |
| Price quote (internal) | Payments | Trips | Built |

## Sprint 2 contracts (#262)

All of these are implemented; the task in brackets built each one.

| Contract | Service | Consumers | Status |
|---|---|---|---|
| Recurring trips (#17), cancel a trip or series (#132, #18), trip detail with pickup points, price, and the vehicle and plate for accepted riders (#140), seat requests: request, accept, decline, cancel, one request, the driver's list (#137–#139), rider's trips `GET /requests/mine` (#130), past trips `?when=past`, auto-accept rules (#42) | Trips | Frontend | Built |
| Driver status, documents and vehicle (#9, #10, #125), admin approval, which needs a saved vehicle (#127), public profile (#143) | Accounts | Frontend | Built |
| Internal user lookups: `/internal/users` (names, ratings, drivers' vehicles; no email) and `/internal/contacts` (email) (#143, #146) | Accounts | Trips, Notifications | Built |
| Pickup points (#29, #30), detours (#36, #38), `driverId` and `direction` on `/internal/routes` (#135) | Routing | Trips | Built |
| Leaving out rejected pickup points: `exclude` on `POST /internal/pickup-points` and `GET /api/trips/{tripId}` (#292, for #29 and #136) | Routing, Trips | Trips, frontend | Built |
| Finding a place by its address: `POST /api/routing/places` (#257, ADR 0027) | Routing | Frontend | Built |
| Leaving out rejected pickup points when requesting a seat: `exclude` on `POST /api/trips/{tripId}/requests` (#299, for #136 and #137) | Trips | Frontend | Built |
| Payments down when requesting a seat: 503 `payments_unavailable` on `POST /api/trips/{tripId}/requests` (#301, for #137) | Trips | Frontend | Built |
| Accounts down on the driver's request list: 503 `accounts_unavailable` on `GET /api/trips/{tripId}/requests` (#309, for #139) | Trips | Frontend | Built |
| A series' first departure must be on one of its weekdays: `POST /api/trips/series` (#315, for #16 and #17) | Trips | Frontend | Built |
| Card setup and saved cards (#151), internal "has a card" check | Payments | Frontend, Trips | Built |
| Notifications list, mark read, mark all read (#145) | Notifications | Frontend | Built |
| `SeatRequested`, `RequestAccepted`, `RequestDeclined`, `RequestCancelled`, `TripCancelled`, `DriverLateCancellation` | Trips | Payments, Notifications, Routing, Accounts | Built |
| `DriverApproved`, `DriverRejected` | Accounts | Trips, Notifications | Built |
| `PaymentHeld`, `PaymentFailed`, `PaymentReleased` | Payments | Trips, Notifications | Built |
| Which way an accepted trip goes: optional `direction` on `RequestAccepted`, so `pickupLabel` can be told apart as the pickup (to campus) or the drop-off (from campus) (#352, for #146 and #149) | Trips | Notifications | Built |

Changes to Sprint 1 contracts: `Trip` gains `seriesId`; `GET /api/trips/{tripId}` returns a
`TripDetail` instead of a `Trip`; `GET /api/trips/mine` only takes `role=driver` (a rider's
trips are `GET /api/trips/requests/mine`) and gains `when`; `POST /api/trips` can return
`403 driver_not_approved`; route geometry hides the driver's end from everyone but the driver.

## Sprint 3 contracts

All of these are implemented; the task in brackets built each one.

| Contract | Service | Consumers | Status |
|---|---|---|---|
| The trip day: `GET /api/trips/{tripId}/day`, `POST .../start`, `POST .../passengers/{requestId}/picked-up` and `/no-show`, `POST .../complete` (#156, for #157 and #162) | Trips | Frontend | Built |
| `TripStarted`, `RiderPickedUp`, `RiderNoShow`, `TripCompleted` (#156) | Trips | Payments (#71, #155), Accounts (#170), Notifications (#158, #62), Routing (#161) | Built |
| Optional `direction` on `TripCompleted` v1, populated for new completions so Accounts can list pending ratings (#167, #168) | Trips | Accounts | Built |
| `RequestExpired`: a pending request expires when the driver starts the trip first (#156), and the bell's `request_expired` type (#158) | Trips, Notifications | Notifications, frontend | Built |
| The bell's trip-day types: `trip_started`, `rider_picked_up`, `rider_no_show`, `trip_completed` (#158) | Notifications | Frontend | Built |
| Earnings: `GET /api/payments/earnings` and `/earnings/trips` (#164, for #166); removing a card: `DELETE /api/payments/methods/{id}` (#464) | Payments | Frontend | Built |
| `PaymentCaptured`: a rider was charged after the trip (#71) or as a no-show (#155) | Payments | Payments' earnings (#163), Notifications | Built |
| Trip chat: `GET` and `POST /api/notifications/trips/{tripId}/messages` (#62, for #64) | Notifications | Frontend | Built |
| Pickup plan: `GET /internal/trips/{tripId}/pickup-plan` (#160, for #156 and #162) | Routing | Trips | Built |
| Walking route to a pickup: `POST /api/routing/walk` (#471) | Routing | Frontend | Built |
| Ratings: `POST /api/accounts/ratings`, `GET /ratings/pending` (#167, for #169); blocks: `GET /blocks`, `PUT`/`DELETE /blocks/{userId}`; reports: `POST /reports` (#173, for #175); `noShowCount` and `lateCancellationCount` on public profiles (#172, #134) | Accounts | Frontend | Built |
| Who a user blocked or was blocked by: `GET /internal/blocks?userId=` (#174) | Accounts | Trips | Built |
| `UserBlocked` (#173) | Accounts | None: Trips asks `/internal/blocks` on each search and request instead (#174) | Built |
| Sharing a trip: `POST /api/trips/{tripId}/share` and the no-login `GET /api/trips/shared/{token}` (#79, #80, #81, for the share page); `403 blocked` on requesting a seat (#174) | Trips | Frontend | Built |
| Pricing several trips in one call: `POST /internal/quotes/batch`, up to 100 distances (#192, found by profiling search) | Payments | Trips | Built |

### Decisions: ratings and safety (#74)

These decisions were agreed upon during the #522 review. Feature implementation remains
in the tasks above.

| Decision | Rule |
|---|---|
| D1: historical completions | Missing/null `TripCompleted.direction` stays unknown: record the completion for reputation counting, but create no pending ratings. No historical backfill or guessed direction. |
| D2/D3: no-show threshold | One configurable Trips backend threshold applies across all drivers, default **3**. Exclude from auto-accept when `noShowCount >= threshold`. Use a lifetime count, with no reset or appeal. If the count is unknown, leave the otherwise valid request pending for manual review. No per-driver threshold. |
| D4: rating deadline | Accept while `now < completedAt + 7 days`; `closesAt` is exclusive. Ineligible pair: 403 `not_on_trip`; no completion event received: 409 `trip_not_completed`; window closed: 409 `rating_closed`. Keep existing duplicate/self-rating codes. |
| D5: completed-trip counts | Count the driver and `picked_up` riders only, once per event ID. No-show riders get no completed trip. The driver counts even with no picked-up riders (including all-no-show trips). Deduplicate by event ID only. |
| D6/D7: blocking | Affect search and new requests only, in both directions. Existing pending/accepted bookings remain unchanged. Preserve ordinary cancellation rules, chat, history and rating access. |
| D8: reports | Store the optional `tripId` as supplied, without verifying the referenced trip. Repeated reports are allowed. No moderation API this sprint. Reports remain private to the team, not the reported user. |
| D9: share revocation | Return 410 `share_link_expired` after rider cancellation, removal or no-show, trip completion/cancellation, or token expiry. A no-show invalidates the link even if booking status remains accepted. |
| D10: share expiry/privacy | Expire two hours after planned arrival, or two hours after departure if planned arrival is unavailable. Preserve the existing `SharedTrip` field allowlist; no contacts, home addresses, coordinates or other riders. |

Ratings are unique per `(trip, authenticated rater, ratee)`, so a driver may rate each
eligible rider. Visibility is independent per driver–rider pair: both submissions or
`now >= completedAt + 72 hours`, including when the other person never rates. A late
submission is visible from creation. Hidden ratings affect neither public average nor
count. Accounts' ratings and reputation implementation must share this visibility rule.

Keep PUT/DELETE blocks and the single-user internal lookup returning both block
directions. Required block checks fail closed with 503 `accounts_unavailable`, not an
unfiltered/empty successful search or a saved pending request. This differs from an
unknown no-show count, which allows manual pending review.

`TripCompleted` stays v1 under the [additive-field rule](../libs/events/README.md).
New producers always populate the completed occurrence's direction. Older readers ignore
the addition; newer readers accept missing/null. Existing consumer transactions and
event-ID deduplication remain unchanged; do not rewrite old envelopes or replay side effects.

Redacting share tokens from the application's request logs was agreed here as a follow-up
and **not done** before the release: common-web still logs raw paths, so an active token
can appear in the services' logs (Traefik keeps no access log). It's listed in the
[known limitations](../sprint3.md#known-limitations).

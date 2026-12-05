# Feature #74: ratings and safety contract readiness

Contract-first review of stories #75–#78 and their twelve tasks, against develop
`05ecbd9`. This is a proposal for team review, not an implementation or a claim that the
remaining endpoints work. Ratings, blocks, reports and sharing still return their existing
501 stubs. Existing profile/reputation reads and request handling remain implemented.

Sources: the [feature](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/74),
stories [#75](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/75),
[#76](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/76),
[#77](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/77),
[#78](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/78),
their linked tasks, `contracts/openapi/{accounts,trips}.json`, shared event models,
current producers/consumers, and the merged #169 frontend. No GitHub issues were edited.
Service ownership and internal-only access follow ADRs 0005 and 0006; additive event fields
follow `libs/events/README.md`.

## Readiness matrix

"Ready" below means an interface exists, not that the feature is implemented. Decisions
refer to the approval list at the end. All public paths include the gateway prefix.

| Story | Task | Contract / current implementation | Readiness and dependencies |
|---|---|---|---|
| #75 | #167 double-blind ratings | `POST /api/accounts/ratings`, `GET /api/accounts/ratings/pending`; 501 stubs; `TripCompleted` v1 | Direction and pair uniqueness amended; historical reconciliation and deadline boundary need decisions D1/D4. Accounts consumer, persistence and timed visibility still needed. |
| #75 | #168 reputation | Public `GET /api/accounts/users/{userId}/profile`, internal `/internal/users`; implemented reads, zero/default counters | `tripCount` now survives the Trips request-list mapping. Shared visibility source and count semantics D5 must precede aggregation. No extra external event is required inside Accounts. |
| #75 | #169 rate screen | Already merged; generated `RateRequest`, `Rating`, `PendingRating`; one form per trip/ratee | Existing payloads and nullable `visibleFrom` remain compatible. Real APIs depend on #167; mocks are not evidence of server expiry/visibility enforcement. |
| #76 | #170 no-show counts | `RiderNoShow` v1 includes trip/request/rider/driver IDs and marking time; Accounts reputation has `noShowCount` | Event and read fields ready. Consumer must increment exactly once; counting itself is not implemented here. D5 covers corrections/retention. |
| #76 | #171 auto-accept exclusion | Existing driver `GET/PUT /api/trips/auto-accept`; no per-driver no-show field | Proposed global backend configuration, D2/D3 unresolved. Manual requests remain possible; no domain policy/configuration is implemented here. |
| #76 | #172 show own count | Public profile (authenticated, including one's own user ID) and driver's `RiderSummary` already carry `noShowCount` | Ready; `/me` is identity only, so use the existing profile endpoint for one's own count. Profile display/component work remains; counts depend on #170. |
| #77 | #173 blocks/reports | `GET /api/accounts/blocks`, `PUT/DELETE /blocks/{userId}`, `POST /reports`, internal `GET /internal/blocks?userId=`; 501 stubs; `UserBlocked` v1 | Existing methods retained. Issue wording is stale. D6/D8 need approval before behaviour on existing requests or report trip context is implemented. |
| #77 | #174 filtering | Authenticated Trips search and seat request endpoints, internal block union | 403 `blocked` already documented for requests; 503 `accounts_unavailable` now documents fail-closed lookup failure. Runtime filtering remains unimplemented. D6/D7 govern other operations. |
| #77 | #175 UI actions | Existing block/report request/response schemas and errors | Ready for basic actions; do not expose incoming-block identities or report contents. Feedback for existing bookings depends on D6. |
| #78 | #79 create link | `POST /api/trips/{tripId}/share`, accepted rider only; 501 stub | Existing signed-token response retained. Needs D9/D10 for booking revocation and missing planned arrival; no token generation added here. |
| #78 | #80 public share | No-login `GET /api/trips/shared/{token}`; 501 stub; explicit public field allowlist | 200 status narrowed to scheduled/in_progress; ended trips are 410. Accounts dependency 503 documented. Frontend is not implemented here. D9/D10 affect implementation. |
| #78 | #81 expire link | Same public endpoint: invalid 404, ended/expired 410 `share_link_expired` | Ended-status contradiction resolved in favour of the existing 410 contract and story expiry criterion. Booking revocation/caching details require D9. |

## Gaps and amendments

### G1. Completed-trip direction and historical events (#167)

The existing event has all eligibility IDs, passenger outcomes and departure/completion
times, but lacked the direction required by `PendingRating`. The preserved amendment
adds optional nullable `direction` to v1 (`to_campus` / `from_campus`); new Trips outbox
events always use the completed occurrence's value. Older readers ignore it. New readers
accept missing/null as unknown. Payments, Routing and Notifications keep their existing
behaviour; no consumer is asked to reject an older event merely for this field.

Proposed reliable historical policy (D1; no backfill code in this branch):

1. Retain the original event ID, completion time, eligible participants and unknown
   metadata. Do not discard the event, guess from coordinates, or change the public API
   direction to null. Unknown direction need not prevent #168 from counting a completion.
2. Defer the affected pending-list entries, retain an observable reconciliation backlog,
   and alert operators; do not silently claim the trip was ineligible or fully processed
   for every downstream purpose.
3. Reconcile from an audited, Trips-owned export/approved service interface keyed by
   the exact occurrence ID, recording provenance. Accounts must not query Trips tables.
   There is no currently approved token-free completion-metadata endpoint. Do not invent
   one or mint an end-user token inside a consumer to work around that gap.
4. Apply reconciliation idempotently to unknown metadata only; conflicting directions
   require investigation. Preserve original 72-hour and 7-day clocks, so reconciliation
   never reopens an expired window. It must not replay Payments or Notifications side effects.

Deploy the new producer first to limit the backlog. Reading old data is supported now;
reconciliation and any new internal interface require team agreement before #167 claims
complete historical pending-list support. Neither old envelopes nor event IDs are rewritten.

### G2. Pair uniqueness, visibility and reputation (#167–#169)

The story/task phrase "one rating per trip" must mean a unique
`(trip_id, authenticated_rater_id, ratee_id)`. Drivers may rate multiple eligible riders;
riders rate their driver, never siblings. No-shows cannot rate or be rated. A separate
driver–rider pair is the visibility unit. One rider's reciprocal rating cannot reveal
another rider's rating. These clarifications preserve #169's existing trip/ratee key.

The contract now explicitly uses completion time for both windows. At or after
`completedAt + 72 hours`, an existing rating is visible even if the counterpart never
submits. If both submit earlier, both become visible at the second submission. A rating
created after 72 hours is immediately visible from its creation time, not before it
exists. `visibleFrom` stays null while hidden; it is not a predicted future release date.
The exact 7-day submission boundary is D4.

Public profiles, internal user lookups and driver request summaries must exclude hidden
ratings from both average and count. No ratings-reading API exposing hidden content is
added. `POST /ratings` returns only the caller's own submission; pending entries must not
leak the other person's rating or whether they submitted. No home/contact data is needed.

#168 needs a shared Accounts visibility predicate/release operation, not a second
approximation. A time-driven release or authoritative time-aware query must handle the
72-hour threshold with no later submission, request or event. Transactional coupling of
visibility and reputation is an implementation requirement; a new cross-service event
is unnecessary because both belong to Accounts. Cached aggregates must never include
hidden ratings or remain hidden indefinitely just because no HTTP request arrives.
Reads must honour the effective 72-hour boundary even if a background release is delayed.

The merged #169 frontend already sends one ratee per request and tolerates nullable
`visibleFrom`. Its demo mocks use departure-based deadlines and always return null
visibility; those simplified mocks must not become the backend specification. Updating
mock semantics is optional follow-up, not a new UI/ratings implementation in this branch.

### G3. Reputation transport and no-show policy (#168, #170–#172)

Accounts already returns `tripCount` in public/internal profiles, but Trips discarded it
before constructing `RiderSummary`. The amendment passes the stored value through the
HTTP adapter, application DTO, API mapping, generated types and mock fixtures. Invalid
counts from Accounts fail validation; they are not turned into invented counts.
No aggregate, counter increment, profile display or new database table is implemented.
`RiderNoShow` is #170's count source; the outcome also appearing in `TripCompleted` must
not increment the same no-show again. Cancellation, an expired pending request, and a
payment failure are not no-show events.

Own counts can be read from the existing authenticated `/users/{ownId}/profile`; no
duplicate `/me/reputation` endpoint is needed. The identity-only `/me` shape stays unchanged.

Proposed #171 configuration (D2/D3): a non-negative integer threshold configured once in
the Trips backend (candidate environment name `TRIPS_AUTO_ACCEPT_NO_SHOW_THRESHOLD`),
applied to the rider's platform-wide count for every driver. Do not add a per-driver
threshold to `AutoAcceptRules` or the settings UI. The numeric default and whether
"over" means `count > threshold` or `count >= threshold` are not selected here.
Do not infer a rolling time window or count reset rule.

Proposal for unknown no-show data: skip auto-accept and leave the otherwise valid request
pending for manual review, rather than treating unknown as zero. This is separate from
an unknown block relationship, which must fail the request with 503. Existing manual
acceptance is not subject to an automatic no-show ban. D3 includes this availability policy.
Counters delivered through events are eventually consistent: a known count can lag a new
mark until Accounts consumes it. No instantaneous cross-service ban is promised here;
if that stronger guarantee is required, its freshness/interface design needs review.

### G4. Blocking, availability, pending bookings and privacy (#173–#175)

Keep the approved PUT/DELETE endpoints; #173's POST wording and two-user
`userA`/`userB` lookup are outdated. The internal single-user lookup returns the
deduplicated union of outgoing and incoming blocks. `GET /blocks` lists only one's own
outgoing blocks. DELETE removes only that outgoing edge: it cannot undo the other user's
block. Empty 200 is a known unblocked result; timeout, 501/5xx, invalid/missing data or an
unverifiable response must not be interpreted as an empty list.

The proposed #174 fail-closed contract is explicit on search and seat creation: return
503 `accounts_unavailable`, not an unfiltered result, a saved pending request, or an empty
200 pretending success. Preserve `routing_unavailable` / `payments_unavailable`. A known
block still yields 403 `blocked` for a request and excludes search matches in either
direction. Documenting this does not implement block lookups in the current handlers.

Pending/accepted bookings created before a block are unresolved (D6). A new request can
be checked, but a prior pending request may later be manually accepted; merely filtering
new requests does not settle this race. Choose whether acceptance rechecks blocks, and
whether to leave, decline or cancel outstanding bookings. Any cancellation must reuse
existing booking/payment events; `UserBlocked` alone must not silently release holds.
Do not silently add a 403 block gate to manual acceptance before approving that policy
and its errors (including 503 if it needs Accounts). Ordinary cancellation must remain usable.

Search, new requests, direct detail URLs, My trips/history, already accepted passengers,
chat and rating/report access are different operations. Extending filtering to those
other views needs D7; do not erase history or deny access needed to cancel/report a ride.
The concrete #174 checks concern a driver and a prospective rider. Whether two blocked
riders may join the same third driver's trip is also D7, not an implicit new exclusion rule.
There is no cross-service transaction between an Accounts block and Trips acceptance;
the implementation must document its check/commit ordering and concurrency guarantee.

`UserBlocked` contains IDs and time only and is an audit event, not a complete block-cache
invalidation protocol. There is no unblock event. A cache cannot enforce both directions
reliably merely by subscribing to `UserBlocked`; a cache/unblock consistency design would
need review. The existing synchronous lookup avoids adding a new event contract now.
Internal block lists must never be routed by the public gateway or exposed to clients.
"They aren't told" in the block description means no proactive notification: the
documented 403 `blocked` response can still reveal that a relationship prevents booking.
Do not promise an undetectable block while retaining that error contract.

Reports remain authenticated POSTs with known reason, optional trip and bounded details.
Only the receipt ID/time is returned; no API exposes them to the reported user, and no
notification or public report event is required. Reporting does not itself increment a
no-show count. Validation of optional trip context is D8; do not require sharing a trip
for all reports, since #77 explicitly permits any user to report another.

### G5. Public share lifecycle and privacy (#79–#81)

Keep `GET /api/trips/shared/{token}`; #80's `/api/public/share/{token}` is stale. The
authoritative contract is 200 for scheduled/in_progress only, and 410
`share_link_expired` immediately for completion/cancellation or token expiry. #78's
request to *show* completed status conflicts with its own expiry criterion and #81;
the existing endpoint's 410 behaviour takes precedence. No "completed" JSON snapshot is
returned after expiry. Signed tokens must still check authoritative current state.

The existing `expiresAt` rule is planned arrival plus two hours, also invalidated earlier
by completion/cancellation. Missing planned arrival, late trips and no-show sharers need
D9/D10. An accepted rider may create a link; drivers, pending/declined riders and outsiders
cannot. Creation after completion/cancellation is 409 `trip_not_shareable`.

Proposed revocation policy (D9): bind a token to the exact trip, rider and seat request;
when that request is cancelled/removed, public reads return the same generic 410 without
revealing why. Every old link must observe this even though generating another link does
not revoke previous ones. No signed token format, revocation code or storage is implemented.

The public response remains an explicit field allowlist: status/direction, departure,
driver first name, vehicle including its plate, sharer's first name, their public meeting
label, planned pickup/arrival and campus label. No emails, last names, phone numbers,
home addresses, coordinates, route geometry, internal IDs, other riders or report/block
data. A pickup/drop-off label must be a public meeting point, not blindly copied from a
private origin/destination. D10 covers consent and safe labels where an address is private.
Accounts-unavailable 503 is documented if public details cannot be loaded; do not invent
a person's name or leak a raw dependency response.

Bearer tokens are secrets: never log full share URLs/tokens; avoid referrer leakage,
search indexing and shared caches. Public reads/410 responses must not be served from
stale caches past revocation. Malformed token length remains 422, invalid token 404,
valid-but-ended/expired 410; no login requirement is introduced. Ended responses must
not include the old public trip fields. Whether an unknown/deleted trip is 404 or 410
for a previously valid token belongs to D9.
The existing common-web `_log_request` and unexpected-error handler currently log raw
paths, including a `/shared/{token}` value. Gateway/access logging also needs review.
Token-path redaction is a concrete security prerequisite before #80 can ship, not proof
that the generic logger is already safe. It is an implementation/infrastructure change,
not a new event or endpoint, and is deliberately not implemented in this contract branch.

## Decisions requiring team approval

| ID | Required agreement | Classification / affected tasks |
|---|---|---|
| D1 | Historical metadata source, authorized reconciliation procedure, ownership/monitoring and deploy/backfill order; no fabricated direction or reopened clocks | Historical pending-list blocker, #167; #168 can count known participants without direction |
| D2 | Global no-show threshold default and `>` versus `>=` boundary | Product-policy blocker, #171 |
| D3 | Unknown count -> manual pending proposal; lifetime versus rolling/reset/appeal policy (no reset or rolling rule invented) | Product-policy blocker, #170/#171 |
| D4 | Exact seven-day submission boundary, missing/deleted counterpart behaviour and error precedence when no completion has arrived | API implementation agreement, #167; keep documented existing codes |
| D5 | Count a completed trip once per user: driver with zero picked-up riders? No-show riders? Correction/reconciliation and semantic duplicate events with different IDs? | Aggregation policy blocker, #168/#170; events already supply the necessary facts |
| D6 | What creating a block does to pending/accepted bookings; acceptance recheck, race linearization and payment consequences | Lifecycle/contract blocker, #173/#174; add acceptance errors only after agreement |
| D7 | Blocking's scope beyond search/new requests (co-passengers, details, history, chat, ratings and reporting) and unblock consistency if caching is added | Product/security agreement; no blanket restriction added |
| D8 | Verification of a report's optional trip context and any resulting errors; repeated-report handling and moderation access | #173/#175 implementation agreement; no new moderation API proposed |
| D9 | Revoke on cancellation/removal/no-show, generic 410 proposal, deleted-trip handling and cache invalidation | Share lifecycle blocker, #79/#81 |
| D10 | Missing ETA/expiry fallback, safe public pickup labels and consent to existing name/plate fields | Public-sharing privacy/expiry blocker, #79/#80 |

Implementation details, not reasons to invent new contracts: database constraints,
pair/roster locks, queue retries, a visibility release worker, local aggregation,
token cryptography/key rotation, and standard HTTP security headers. Optional follow-ups:
additional audit events, rate limiting beyond current infrastructure, demo mock fidelity,
and moderator UI. They must not grow this contract-first branch into feature implementation.

## Compatibility and amendment boundaries

- `TripCompleted` stays v1 and accepts historical payloads; existing handlers and
  event-ID deduplication are unchanged. Future business uniqueness constraints must also
  guard against different event IDs describing the same completion/no-show.
- Accounts' internal `tripCount` field already exists and is required. The Trips reader
  now validates/maps it rather than dropping it. `RiderSummary.tripCount` is additive and
  required on new responses; old clients ignore the new field. Deploy the supplying
  backend before a new UI relies on it during a rolling deployment.
- `RateRequest`, `Rating` and `PendingRating` keep their field shapes; #169 needs no new
  endpoint or form. Clarified descriptions do not turn its mocks into a backend.
- Search/request/shared-read 503 responses are additive documentation for the future
  features. Existing search/request behaviour is not changed into block enforcement here.
- `SharedTrip.status` is deliberately narrowed to its live states. This corrects an
  unimplemented API's contradiction with its already documented 410 response. There is
  no public-share UI consumer in this repository to migrate. External consumers of the
  draft schema must adopt the clarified lifecycle before #80 is shipped.
- No migrations, counters, block cache, feature consumers or new events are introduced.
  Generated Accounts/Trips OpenAPI and frontend types must be regenerated together.

## Required implementation verification (future tasks)

- #167/#168: per-pair uniqueness, multi-rider independence, exact 72-hour clock boundary
  without a later event, late submissions, seven-day boundary after agreement, hidden
  aggregate isolation, idempotent completion/release, concurrent reciprocal submissions
  and historical metadata reconciliation without reopening windows.
- #170/#171/#172: per-rider exactly-once counts across drivers, threshold truth table
  after agreement, Accounts failure distinct from known zero, manual-request fallback,
  public/own-profile and request-list field mappings.
- #173/#174/#175: both block directions, outgoing-only unblock, authorization, protected
  internal lookup, dependency timeout/malformed responses -> 503, no unfiltered/saved
  results on failure, existing bookings and concurrent accept/block policy, private reports.
- #79/#80/#81: accepted-rider ownership, altered tokens, logged-out allowlisted response,
  completion/cancellation/expiry 410, revocation of every token after the agreed rider
  lifecycle changes, privacy of labels, dependency failures and no stale-cache disclosure.

This branch tests schemas/mappings, stubs and compatibility, not those unimplemented
business behaviours. No migrations, business consumers, aggregation, counters, blocking,
report storage, share tokens or rating endpoints are implemented here.

## Amendment file inventory

All paths below are relative to the repository root. The inventory includes the preserved
direction amendment. Frontend source changes are mock/test compatibility only, not a new UI.

```text
contracts/README.md
contracts/events/trip-completed.v1.json
contracts/openapi/accounts.json
contracts/openapi/trips.json
docs/api/ratings-and-safety-readiness.md
libs/events/src/events/catalog/trips.py
libs/events/tests/test_catalog.py
services/accounts/src/accounts/adapters/api/safety_router.py
services/accounts/src/accounts/adapters/api/schemas.py
services/accounts/tests/test_contract_safety.py
services/notifications/tests/integration/test_notification_events.py
services/payments/tests/test_completed_trips.py
services/routing/tests/test_event_handlers.py
services/trips/src/trips/adapters/accounts.py
services/trips/src/trips/adapters/api/schemas.py
services/trips/src/trips/adapters/api/share_router.py
services/trips/src/trips/adapters/api/trips_router.py
services/trips/src/trips/adapters/events.py
services/trips/src/trips/application/ports.py
services/trips/tests/test_accounts_adapter.py
services/trips/tests/test_contract_share.py
services/trips/tests/test_trip_day_api.py
services/trips/tests/test_trip_requests_api.py
web/src/features/drive/model/requests.test.ts
web/src/features/drive/ui/TripRequests.test.tsx
web/src/shared/api/generated/accounts.ts
web/src/shared/api/generated/trips.ts
web/src/shared/mocks/requests.ts
```

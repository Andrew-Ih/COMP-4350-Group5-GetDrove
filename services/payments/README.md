# Payments service

**Owner:** Chimdi

Pricing quotes, card setup, holds, captures and releases in Stripe test mode, driver earnings.

## Run locally

From the repo root:

```bash
uv sync
uv run --package payments uvicorn payments.infrastructure.main:app --reload --port 8004
```

Then open http://localhost:8004/health and the API docs at http://localhost:8004/docs.

## Test and check

```bash
uv run pytest services/payments
uv run mypy services/payments/src
cd services/payments && uv run lint-imports
```

## Database migrations

Tables live in the `payments` Postgres schema. With the database running and `PAYMENTS_DATABASE_URL` set:

```bash
cd services/payments
uv run alembic revision --autogenerate -m "create users table"   # after changing adapters/persistence/tables.py
uv run alembic upgrade head
```

## Layout

| Folder | What goes there |
|---|---|
| `src/payments/domain/` | Entities, value objects, rules, domain errors. Pure Python. |
| `src/payments/application/` | Use cases, and the ports (`ports.py`) they need. |
| `src/payments/adapters/` | FastAPI routers (`api/`), SQLAlchemy tables and repositories (`persistence/`), HTTP clients, event consumers. |
| `src/payments/infrastructure/` | App factory (`main.py`), settings, dependency wiring. |
| `tests/` | Tests, mirroring the layers. |

import-linter enforces that inner layers never import outer ones, and that `domain` and `application` never import FastAPI, SQLAlchemy or settings.

## API

The spec is [`contracts/openapi/payments.json`](../../contracts/openapi/payments.json). Behind the gateway, public paths start with `/api/payments`; `/internal/...` is only reachable inside Docker.

| Endpoint | What it does |
|---|---|
| `POST /setup-intent`, `GET /methods`, `DELETE /methods/{id}` | Add, list and remove saved cards (#151, #464) |
| `GET /earnings`, `GET /earnings/trips` | A driver's earnings (#164) |
| `POST /internal/quotes`, `POST /internal/quotes/batch` | A rider's share for one distance, or up to 100 at once for search (#99, #192); both use the same function, so search shows exactly what a seat request charges |
| `GET /internal/customers/{userId}/card` | Whether a rider has a saved card (Trips, before a seat request) |

### Removing and replacing a card ([#464](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/464))

The newest card is the default, and the one holds use.

- **`DELETE /methods/{paymentMethodId}`** removes the card from the rider's Stripe customer (detached, not just hidden), so asking for a seat needs a card again. `404 card_not_found` if it isn't one of their cards; `503 payments_unavailable` if Stripe can't be reached.
- **Refused with `409 card_in_use`** while an active hold (scheduled or placed, not being released) needs it:
  - a hold is placed, or being placed, on that card;
  - a hold still has to be placed (e.g. a ride booked a week ahead) and it's the rider's last card;
  - a hold is due to be placed within 5 minutes (`PLACING_SOON`): the hold worker may be saving the rider's newest card on it right now, so no card goes until it's placed (within seconds).
- **One removal per rider at a time:** the rider's `customers` row stays locked from reading what the holds need until the card is detached, Stripe calls included. Otherwise two removals at once could each see "another card is left".
- **Replacing a card:** the web app adds the new card, then removes the old one with `DELETE`, with the same checks: if a payment is held on the old card, it gets `409` and the card stays until that hold is charged or released. `GET /methods` only reads, so refetching it never changes anything.

## Events

Payments publishes `PaymentHeld`, `PaymentReleased`, `PaymentFailed` and `PaymentCaptured` on `events.payments`, through its outbox. It consumes:

| Event | What Payments does |
|---|---|
| `RequestAccepted` | Schedules a hold on the rider's saved card ([ADR 0025](../../docs/architecture/adr/0025-payment-holds.md)) |
| `RequestDeclined`, `RequestCancelled`, `TripCancelled` | Releases the hold(s) |
| `TripCompleted` | Captures each picked-up rider's hold (#71, [ADR 0030](../../docs/architecture/adr/0030-charge-on-completion-and-simulated-payouts.md)) |
| `RiderNoShow` | Charges the no-show's share (#155) |
| `PaymentCaptured` (its own) | Records the driver's earnings entry (#163) |

### Driver earnings ([#163](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/163))

Payments consumes its **own** `events.payments` stream (as the `payments` group, alongside `events.trips`) for one event:

| Event | What Payments does |
|---|---|
| [`PaymentCaptured`](../../contracts/events/payment-captured.v1.json) | Records what the driver earned: one row in `earnings_entries` per charge, after the trip (#71) or for a no-show (#155) |

- **One entry per charge.** `payment_id` is the table's key, so the same charge published twice (even with a new event ID) is recorded once; `processed_events` already skips repeat deliveries. A charge of $0 records nothing.
- Recorded from the event rather than inside the charge, so every kind of charge is recorded the same way.
- An entry starts `PENDING` and is paid out (`SETTLED`, with `settled_at`) by the weekly settlement (#165) on `settles_on`: **the Monday after the week it was charged in**, weeks running Monday to Sunday in Winnipeg time. Payouts are simulated; no real money moves.
- The earnings page reads them through `GET /earnings` and `GET /earnings/trips` (#164, below).

### The earnings page's endpoints ([#164](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/164))

Both need a login and only ever read the logged-in driver's own entries. `period=term` (the default) counts charges made during the current term, whole days in Winnipeg time, set by `PAYMENTS_TERM_LABEL`, `PAYMENTS_TERM_STARTS_ON` and `PAYMENTS_TERM_ENDS_ON` (default Fall term 2026, Sep 2 to Dec 18). `period=all` counts everything.

- **`GET /earnings`**: pending, settled and total amounts; `tripCount` (trips with at least one charge), `seatCount` (charges, no-shows included) and `pendingTripCount`; `nextPayoutOn` (the earliest pending payout); and `weeks` for the chart, every week from the term's first (or, for all time, the first charge's) to this one, with 0 where nothing was earned. A student who has never driven gets zeros.
- **`GET /earnings/trips`**: one row per trip, most recent departure first: riders charged, amount, `pending` while any of its charges is (with `settlesOn`, the last of their payout days) or `settled`. Paged with `limit` (1 to 50, default 20) and `cursor`: pass `nextCursor` back to get the next page; null at the end. A cursor we didn't give out is `422 invalid_input`.
- **Departure and direction** come from the rider's hold. The hold saves the direction from `RequestAccepted` (#164); holds saved before that show as `to_campus`.

### Weekly settlement ([#165](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/165))

**Simulated: no real money moves.** A driver's earnings are "paid out" by marking them `SETTLED`, with `settled_at`; Stripe transfers to drivers are out of scope (a known limitation).

- While hold processing is on (`PAYMENTS_HOLD_PROCESSING_ENABLED`), `infrastructure/settlement_worker.py` checks every `PAYMENTS_SETTLEMENT_INTERVAL_SECONDS` (default 3600) for pending entries whose `settles_on` is today or earlier in Winnipeg time, and settles them in batches of 500, each in its own transaction.
- **Two copies of the service at once:** each batch claims its rows with `FOR UPDATE SKIP LOCKED`, so they never wait on each other or settle an entry twice.
- **After an outage** nothing is missed: the first pass settles everything that came due in the meantime.
- Uses the `(status, settles_on)` index on `earnings_entries`.

## Stripe test mode

The official async Stripe Python SDK lives in `adapters/stripe_gateway.py`, behind
`application/ports.py::PaymentGatewayPort`. The infrastructure factory accepts Settings;
use cases must depend on the port, never import Stripe. Every write requires an explicit
idempotency key. Reuse it when retrying the same logical operation. Customer IDs are
stored in the `customers` table (#151), and holds, captures and no-show charges are driven by
events (below).

1. Create a Stripe account and select its testing environment (test mode or a Sandbox).
2. Copy the **test secret key** (`sk_test_...`) from Stripe's API keys page to your local,
   gitignored `.env` as `PAYMENTS_STRIPE_SECRET_KEY`. Never paste keys into chat or commit them.
   Live keys are rejected. No key is needed for health or pricing.
3. Ask a repository administrator to add the same test secret key as the GitHub Actions
   secret `PAYMENTS_STRIPE_SECRET_KEY`. The deploy workflow checks it and writes it into
   the server's protected `.env`; production Compose passes it only to Payments.
   See [deployment](../../docs/deployment/deployment.md#3-secrets). Account creation and
   secret provisioning are manual prerequisites, not performed by this code change.
4. For frontend Stripe Elements, use `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` locally and
   the `STRIPE_PUBLISHABLE_KEY` repository variable for image builds. These are the
   frontend configuration names; do not add a separate publishable-key setting. Use the
   matching publishable **test** key from the same testing environment; never expose
   the secret key.

### Mock testing

With Docker Desktop's Linux engine running:

```bash
uv run pytest services/payments
```

`test_stripe_mock.py` starts and removes its own pinned `stripe/stripe-mock:v0.197.0`
container and verifies customer + SetupIntent creation through the real SDK.
The mock is pinned to match stripe-python 14: mock 0.206.0's newer schema renames
`payment_method_types` to `allowed_payment_method_types`. Upgrade the SDK and mock together. Unit tests
also inspect SDK requests for manual capture, off-session setup and idempotency headers.

For a persistent mock while developing:

```bash
docker compose -f infra/docker-compose.yml --profile payments-test up -d stripe-mock
```

Use `PAYMENTS_STRIPE_SECRET_KEY=sk_test_mock` and
`PAYMENTS_STRIPE_API_BASE=http://localhost:12111` for a service running on the host.
When Payments itself runs in Compose, use `http://stripe-mock:12111` instead.
Do not override the API base on the deployed server.

stripe-mock validates request schemas; it does not simulate card declines, authorization
expiry or the payment lifecycle. Verify those flows in Stripe's testing environment as
holds and failure handling are implemented. See [stripe-mock](https://github.com/stripe/stripe-mock).

### Holds spike (#68, Sprint 2: kept for reference; what was built is below)

- Save a card using a customer-bound SetupIntent with `usage=off_session`; Stripe Elements
  collects the card directly and confirms setup. Persist the customer mapping in #151.
- On acceptance (#70), create and confirm a PaymentIntent for the agreed amount in cents,
  with `capture_method=manual` and the customer's saved payment method. Off-session
  authorization can still require authentication or fail; #153 must handle those outcomes.
  Only `requires_capture` means funds were held; creating an intent alone is insufficient.
- After trip completion, capture that same intent. Before capture, cancellation releases
  the hold by cancelling the intent. After capture, cancellation needs a Refund (#72),
  not the gateway's `cancel` method.
- Authorizations expire. Use Stripe's actual `capture_before` deadline rather than assuming
  every card has a seven-day window. #154 will schedule authorization closer to departure
  for distant bookings and account for trip duration before attempting a hold.
- Persist payment IDs, state and operation keys before implementing event-driven retries;
  duplicate events must not create duplicate holds or captures. Real completion/failure
  handling and webhook verification belong to the follow-up payment tasks.

References: [manual capture](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method),
[save cards for later](https://docs.stripe.com/payments/save-and-reuse).


### Saved-card holds (#428)

The hold worker resolves saved cards from the customer mappings created by card setup
and refreshes the card selection from Stripe using #151's default rule. Handwritten
per-rider references are no longer supported. Lookups run without database locks or
transactions; committed authorization snapshots remain stable across retries.

Local processing remains opt-in with `PAYMENTS_HOLD_PROCESSING_ENABLED=true`. Production
Compose enables it and requires the existing Stripe test secret. See
[hold flow](../../docs/api/payment-holds.md) and
[rollout](../../docs/deployment/deployment.md#saved-card-payment-holds-428).


### No-show charges (#155)

When hold processing is enabled, `RiderNoShow` captures the saved authorization,
using `PAYMENTS_NO_SHOW_PERCENTAGE` (integer 0-100, default 100; ADR 0012).
Amounts round to the nearest cent, half up. Zero releases the hold instead.
Partial capture releases the unused authorization. No new payment intent is created.
The hold row lock and request-based Stripe key prevent duplicate captures; the
captured state and `PaymentCaptured(reason="no_show")` outbox event commit together.
Notifications consumes that event to explain the amount and cancellation policy to
the rider in the bell and by email. Local and production Compose both forward the
percentage setting. Keep it unchanged while a capture request is still unresolved:
Stripe rejects changed parameters for the same operation key.

Before charging, Payments retrieves the saved PaymentIntent. If it already succeeded,
it restores the captured state and event from Stripe's actual received amount, CAD
currency and capture balance-transaction time. This remains safe after idempotency
keys expire or the policy changes. Missing or inconsistent provider evidence requires
reconciliation; it is never replaced with a new charge or an invented capture time.
A zero policy also recovers an already-canceled authorization without canceling twice.
Missing or not-yet-authorized holds raise for consumer retry rather than silently
acknowledging an unpaid no-show. Exhausted retries require the normal DLQ replay.

Run the real no-show sandbox checks with `RUN_STRIPE_SANDBOX_HOLD=1 uv run pytest services/payments/tests/test_stripe_sandbox_hold.py -k no_show`.

### Capture after trip completion (#71)

With `PAYMENTS_HOLD_PROCESSING_ENABLED=true`, Payments consumes `TripCompleted`
from Trips (#156). Only `picked_up` passengers are captured; no-shows are handled
separately by #155. Each capture uses the saved authorization and quoted CAD amount,
without recalculating the fare or creating another payment intent.

Hold row locks and `capture:<request_id>` Stripe keys protect duplicate and concurrent
deliveries. The captured state and `PaymentCaptured(reason="trip_completed")` outbox
event commit together. The stable payment ID is the request ID. The event supplies
#163 with the rider, driver, trip, amount and capture time for recording earnings;
the earnings ledger itself belongs to #163.

Each picked-up rider is processed in an independent database transaction. A failed
rider cannot roll back committed captures or stop attempts for later riders. If any
riders fail, the completion event is retried and eventually parked by the existing
consumer DLQ mechanism; successful riders are skipped on replay. Recover the failed
rider's provider/hold state and replay the parked completion envelope.

Before every outstanding capture, Payments retrieves the saved PaymentIntent. A
`succeeded` intent restores the local captured state and outbox event without another
capture request, even after Stripe's idempotency-key retention window. Only
`requires_capture` is sent to capture; canceled, uncertain, missing or mismatched
intents fail for reconciliation instead of reporting an unpaid ride as captured.

Tests in `test_completed_trips.py` cover saved amounts, no-shows, invalid identities,
provider failures and repeat delivery. `test_completion_pipeline.py` checks database
rollback and concurrent delivery using disposable infrastructure. For Stripe dashboard
verification, run the opt-in sandbox test's `complete` case with
`RUN_STRIPE_SANDBOX_HOLD=1`; it captures CAD 6.25 on a disposable test customer and
checks duplicate completions produce one payment and one capture event. The same sandbox
tests also run weekly in the Stripe sandbox workflow (`.github/workflows/stripe-sandbox.yml`),
which needs the repository secret `STRIPE_TEST_SECRET_KEY`; see `docs/testing/regression.md`.


Sandbox verification completed on 2026-11-29 with the real Stripe test API:

- Completion test: `1 passed`; duplicate completion deliveries produced one outbox event.
- Captured amount: CAD 6.25; PaymentIntent status: `succeeded`.
- Charge: `ch_3UhDnnIQXqskkTT200XXqitH`; `paid=true`, `captured=true`, `livemode=false`.
- [Stripe test dashboard record](https://dashboard.stripe.com/test/payments/pi_3UhDnnIQXqskkTT20ZiGoFzk)
  (PaymentIntent `pi_3UhDnnIQXqskkTT20ZiGoFzk`).

The record and charge were verified through Stripe's API. Visual dashboard inspection
requires a signed-in browser and has not been performed by the automated test.

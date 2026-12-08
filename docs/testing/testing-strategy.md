# Testing strategy

How GetDrove is tested: the tools, what each kind of test checks, how we replace the parts we don't want in a test, and how to run everything. The tool choices are in [ADR 0013](../architecture/adr/0013-testing.md) (frontend and contracts) and [ADR 0017](../architecture/adr/0017-python-fastapi-backend.md) (backend).

When the tests run, how long they take and what happens when they fail is in [Regression testing](regression.md).

## Tools

| Area | Tool | Used for |
|---|---|---|
| Backend tests | **pytest** with **pytest-asyncio** | Every backend test. Async tests run without decorators (`asyncio_mode = "auto"`). |
| Backend API tests | **httpx** (`ASGITransport`) | Calling a service's real FastAPI app in memory, without starting a server |
| Real databases in tests | **testcontainers** | A throwaway PostgreSQL + PostGIS, Redis or Mailpit in Docker for each test run |
| Backend coverage | **coverage.py** (pytest-cov) | Line and branch coverage of `libs/` and `services/` |
| Backend static checks | **Ruff** (format and lint), **mypy** (strict), **import-linter** | Style, bugs caught without running code, and each service's architecture rules |
| Frontend tests | **Vitest** with **React Testing Library** and **user-event** | Logic, hooks and components, in a simulated browser (jsdom) |
| Frontend API mocking | **MSW** and fetch spies | A fake API for the screens (see below) |
| Frontend coverage | **Vitest coverage** (`@vitest/coverage-v8`) | Line, branch and function coverage of `web/src/` |
| Frontend static checks | **ESLint** (with folder rules), **TypeScript** | Style, imports between features, type errors |
| Contracts | **openapi-typescript** (`npm run api:check`) and contract tests | Frontend types match the contracts; each service's routes match its contract |
| Browser tests | **Playwright** (`e2e/`) | The main flows in Chromium on every pull request, against the web app in mock mode (#435), and a smoke test against the live site after every deploy (#177) |
| Payments against Stripe | **stripe-mock** (testcontainers), and our Stripe sandbox | The Stripe calls Payments makes, without real keys in CI; the sandbox tests run weekly and by hand (#436) |
| Calls between services | **httpx `MockTransport`** | Each HTTP adapter (Trips → Routing, Payments, Accounts) tested against canned answers, failures and timeouts |
| Edge and error cases | [`scripts/edge_case_sweep.py`](../../scripts/edge_case_sweep.py) | Every public endpoint through the gateway with bad tokens, IDs and bodies (#193, [results](edge-case-sweep-results.md)) |
| Load and profiling | **JMeter**, **py-spy**, `EXPLAIN ANALYZE` | The morning-rush load test (#191) and the search investigation (#192), in [docs/performance](../performance/) |
| Security | **CodeQL**, **Trivy**, Dependabot, `npm audit` | Our code and the eight images, on every pull request (#188, [docs/security](../security/README.md)) |

## Kinds of tests

### Backend

Each service follows the same layers (domain, application, adapters, infrastructure; see [Monorepo structure](../architecture/monorepo.md)), and the tests follow them too. Accounts and Notifications have the full set and are the examples to copy.

| Kind | Where | What it checks | Database? |
|---|---|---|---|
| **Domain unit tests** | `tests/domain/` | Rules on plain objects: a valid UofM email, when a token expires, what a refresh token rotation does | No |
| **Use-case tests** | `tests/application/` | One use case end to end (sign up, log in, send a verification email) with in-memory fakes for the database, clock and password hasher | No |
| **Adapter tests** | `tests/adapters/` | One adapter on its own: the password hasher, access tokens, the SMTP sender | No |
| **API and contract tests** | `tests/test_contract.py`, `tests/test_errors.py`, `tests/test_health.py` | Routes exist, reject invalid input with the right `code`, need a login where they should, and every error is documented with its own example | No |
| **Integration tests** | `tests/integration/` | The real thing through the API or repository: real PostgreSQL with the real Alembic migrations, real Redis Streams, real email to Mailpit. Includes the full signup → event → verification email flow. | Yes (testcontainers) |
| **Library tests** | `libs/*/tests/` | Shared code: error responses and logging (common-web), token checking and JWKS (common-security), the outbox and stream consumer (events, against real PostgreSQL and Redis) | Some |

**Architecture rules** run with import-linter (`uv run lint-imports` in each service), so, for example, the domain layer can't import FastAPI or SQLAlchemy. CI fails if a rule is broken.

### Frontend

Code is grouped by feature (`web/src/features/<feature>/`), and each feature's tests sit next to the code.

| Kind | Where | What it checks |
|---|---|---|
| **Model tests** | `features/*/model/*.test.ts` | Plain functions: form validation, building a request, sorting results, formatting money and times, the overlap warning |
| **Hook tests** | `features/*/hooks/*.test.ts` | Hooks with timers or state, for example the resend cooldown |
| **Component tests** | `features/*/ui/*.test.tsx`, `shared/ui/*.test.tsx` | A screen or component as a user sees it: render it, type and click with user-event, check what appears. Covers loading, empty and error states and the server's error codes. |
| **API layer tests** | `shared/api/*.test.ts` | Problem Details parsing, and the login session (refresh, single refresh across tabs, logout) |
| **Mock API tests** | `shared/mocks/*.test.ts` | The mock API's answers match the types generated from the contracts, so the demo data can't drift from the real API |

Tests find elements the way a user does (by label, role or text), not by CSS classes, so they keep passing when the styling changes.

## Mocking: what we replace and how

The rule: **replace what's slow, outside our control or not built yet; keep everything else real.**

| What | In unit and component tests | In integration tests |
|---|---|---|
| Database | In-memory fakes of the repositories and unit of work (`accounts/testing.py`) | Real PostgreSQL + PostGIS (testcontainers), with the real migrations |
| Redis Streams | `FakeEvents`, which records the published events | Real Redis (testcontainers) |
| Email | `FakeEmailSender`, which records the emails | Real SMTP into Mailpit (testcontainers), then the email is read back through Mailpit's API |
| Time | `FakeClock` with a fixed "now" | Real time |
| Logging in | `common_security.testing.TestAuth`: a throwaway signing key and tokens, so a service can test protected endpoints without running Accounts | The same |
| Other services | Trips calls Routing, Payments and Accounts through ports, with in-memory fakes in use-case tests; each HTTP adapter is tested with httpx's `MockTransport` (answers, errors, timeouts) | The workspace test in `tests/integration/` runs Trips, Payments and Notifications together for a failed payment |
| The backend, from the frontend | `mockFetch` (answers in order) and `mockApi` (answers by path) in `shared/testing/render.tsx` | — |
| The backend, in the browser | MSW (`shared/mocks/`): `npm run dev:mock` runs the whole frontend against demo data, so screens can be built before their endpoints exist | — |

Fakes live in each service's `testing` module (`accounts/testing.py`, `notifications/testing.py`), never in the running code paths, and they implement the same ports as the real adapters. If a fake and the real adapter could disagree, an integration test covers the real one.

Integration tests need Docker. Without it they're **skipped with a message**, not failed, so you can still run the fast tests anywhere. CI always has Docker, so every pull request runs them.

## Contracts

The API contracts (`contracts/`) are generated from the services' code, and the frontend's types are generated from the contracts. Three checks keep them together:

- **Contract tests** in each service (`test_contract.py`) check that the routes, inputs and documented errors are what the frontend expects.
- **`npm run api:check`** in CI fails if the frontend's generated types are out of date with the contracts.
- **Mock API tests** check that the frontend's demo data has the same shape as the contracts.

`uv run python scripts/export_openapi.py --check` checks that the contract files match the code; CI runs it on every pull request ("Contracts match the code"). See [API documentation](../api/README.md).

## Running the tests

```bash
# Everything CI runs (backend and frontend)
bash scripts/check.sh

# Backend
uv run pytest                                  # all backend tests (start Docker for integration tests)
uv run pytest services/accounts                # one service
uv run pytest --cov --cov-report=html          # with coverage; open htmlcov/index.html

# Frontend (in web/)
npm test                                       # all frontend tests
npm run test:watch                             # rerun on save
npm run test:coverage                          # with coverage; open web/coverage/index.html
```

In CI, every pull request into `develop` or `main` runs both with coverage. The totals appear on the run's summary page, and the full HTML reports are downloadable from the run as `backend-coverage-report` and `frontend-coverage-report`.

## What a pull request needs

- New domain rules and use cases come with unit tests.
- New endpoints come with contract tests, including each error `code`.
- Anything that touches the database, Redis or email gets an integration test.
- New screens come with component tests for the main path and the loading, empty and error states.
- A bug fix comes with a test that fails without the fix.

## Not used

Tools we planned and didn't adopt, so nobody assumes they exist:

| Tool | Planned for | What we did instead |
|---|---|---|
| Playwright against the full Docker stack | End-to-end flows through the real services in CI | The flows run against the web app in mock mode (#435); the services behind the pages are covered by their own API and integration tests, the post-deploy smoke test and the edge case sweep. See gap 1 below. |
| respx | Mocking calls between services | httpx's built-in `MockTransport` does the same without another dependency |
| Hypothesis | Property-based tests (pricing, corridors) | Table-driven tests of the edges (for example every detour, rating and no-show boundary in `test_auto_accept.py`) |

## Coverage

Coverage is measured on every pull request. To see the current numbers:

- **On GitHub:** open the CI run for any pull request. The summary page shows the backend and frontend totals, and the full reports can be downloaded as `backend-coverage-report` and `frontend-coverage-report` (kept for 14 days).
- **Locally:** `uv run pytest --cov --cov-report=html` and `cd web && npm run test:coverage`, then open `htmlcov/index.html` and `web/coverage/index.html`.

Coverage counts the code that runs during tests. It leaves out the tests themselves, migrations, test helpers, the frontend's mock API and the types generated from the contracts, since counting those would make the numbers look better than they are.

### Final report (v1.0.0)

Measured on `develop` at `55fa6dd` (7 December 2026, the code released as v1.0.0) by the [Delivery run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/47987688353), with every test running: **2,680 backend tests** (7 opt-in Stripe sandbox tests skipped in CI; they run weekly, see [regression testing](regression.md#1-which-tests-are-in-the-regression-suite)), **669 frontend tests** and **3 browser flows**. All passed. The run's summary page shows both totals, and its `backend-coverage-report` and `frontend-coverage-report` artifacts have the per-file reports.

**Backend: 98%** (statements and branches together; **98.6% of statements**). Sprint 2: 97%, on 30% less code.

| Package | Statements | Statements covered | Sprint 2 |
|---|---|---|---|
| Accounts | 2,133 | 99.0% | 99.7% of 1,409 |
| Trips | 2,763 | 98.3% | 99.1% of 2,117 |
| Notifications | 1,267 | 99.4% | 98.3% of 895 |
| Payments | 1,443 | 97.8% | 96.1% of 812 |
| Routing | 1,469 | 99.5% | 96.0% of 908 |
| `libs/common-security` | 147 | 98.6% | 98.6% |
| `libs/common-web` | 290 | 97.6% | 97.6% |
| `libs/events` | 435 | 97.0% | 96.5% of 367 |
| **Total** | **9,947** | **98.6%** (98 of 1,324 branches partly covered) | 98.1% of 6,945 |

**Frontend: 87.9% of lines** (87.7% of statements, 87.3% of branches, 86.7% of functions). Sprint 2: 86.5%.

| Area | Lines covered |
|---|---|
| Feature logic (`features/*/model`, `api`, `hooks`) | 87–100% |
| Screens (`features/*/ui`) | 85–98%; payments 77%, share 81% (below) |
| Shared components (`shared/ui`) | 83% |
| Map (`shared/map`) | 37% in Vitest; the map itself is drawn in the browser flows |
| Next.js pages (`app/`) | 9% in Vitest; the pages are visited by the browser flows |

### What the final numbers mean

**Where we're strong.** Every service is at 97.8% or higher. The Sprint 3 work is covered like the rest: trip execution, the pickup plan, capture and no-show charges, earnings and the weekly settlement, ratings, chat, blocks and reports, and share links each have unit tests with fakes, API and contract tests, and integration tests against real PostgreSQL and Redis. Routing went from 96% to 99.5% because its startup and event handler are now tested (#437), and Payments from 96.1% to 97.8% because the untested hold paths are now tested (#436). The concurrency tests for overselling (#50) still run on every pull request.

**Where we're weak, and why.** The low frontend numbers are code that only does something in a real browser: the Next.js pages, MapLibre (it needs WebGL) and Stripe's card field (an iframe). Vitest runs in jsdom, so it can't run them. Since Sprint 3 the browser flows do run them (`e2e/*.flow.ts`, #435), but Playwright's runs aren't counted in the coverage report, so these numbers understate what's tested. The lowest backend files are small adapters whose missing lines are error branches already covered one level up (for example `trips/adapters/pickup_plan.py`, 89%, where a Routing failure is tested through the use case).

### What happened to the Sprint 2 gaps

| Sprint 2 gap | What happened |
|---|---|
| 1. Pages, the map and the card field never tested in a browser | **Mostly fixed** (#435). Three Playwright flows click through the main path in Chromium on every pull request: ask for a seat until the driver accepts, see it on the trip page and in the bell, the map draws the route; a rider without a card is sent to add one; a driver accepts the last seat. **Changed:** they run against the web app built with the mock API, not the Docker stack, because a full-stack job needs every service, OSRM, the seed and Stripe secrets in CI and takes 20 minutes or more. **Still open:** Stripe's real card field in a browser. |
| 2. Stripe only tested by hand | **Fixed** (#436). Every hold path, including 3-D Secure when the hold is placed and Stripe declining during a release, is unit tested with the fake gateway. The 7 sandbox tests (hold, release three ways, capture, no-show charge, a declined card) run against our real Stripe sandbox every Monday and by hand, in the [Stripe sandbox workflow](../../.github/workflows/stripe-sandbox.yml). |
| 3. Background work and startup wiring | **Wiring fixed** (#437): Routing's startup, its event handler, the bell's database adapter and the trip validation rules promised in Sprint 1, which also found a shutdown bug. **Deferred on purpose:** running the background loops at real times. It would be slow and flaky; the deploy's `/health` checks confirm each service starts, and every failed pass is logged. |

### The gaps that remain

1. **No end-to-end test through the real services in CI.** The browser flows use the mock API (above). What happens between the real services is covered by each service's integration tests, the workspace test for a failed payment, the post-deploy smoke test on the live site and the [edge case sweep](edge-case-sweep.md), which runs by hand.
2. **Stripe's card field in a real browser.** Saving a card is covered by component tests with Stripe faked and by the sandbox tests on the server side; the iframe itself is only checked by hand.
3. **Background loops at real times** (above): accepted.
4. **Load and profiling are measurements, not tests.** They're repeatable ([load-tests/](../../load-tests/README.md)) but run by hand on a laptop sized like the server, so a performance regression wouldn't fail a pull request.

The detail of each Sprint 2 gap as it was written then is kept below.

### Sprint 2 report (history)

Measured on `develop` at the end of Sprint 2 (commit `d586b8b`, 18 November 2026) by the [Delivery run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/44354061351), with every test running: **1,838 backend tests** (4 opt-in Stripe sandbox tests skipped; see [regression testing](regression.md#1-which-tests-are-in-the-regression-suite)) and **482 frontend tests**. All passed. The full per-file reports from that run are kept as PDFs: [backend](backend-coverage-sprint2.pdf), [frontend](frontend-coverage-sprint2.pdf).

**Backend: 97%** (statements and branches together; 98.1% of statements). Sprint 1: 98%, with 2.6 times less code.

| Package | Statements | Statements covered | Branches partly covered | Sprint 1 |
|---|---|---|---|---|
| Accounts | 1,409 | 99.7% | 5 of 122 | 99.9% of 701 |
| Trips | 2,117 | 99.1% | 21 of 284 | 99.1% of 527 |
| Notifications | 895 | 98.3% | 3 of 66 | 100% of 165 |
| Payments | 812 | 96.1% | 23 of 160 | 97.9% of 95 |
| Routing | 908 | 96.0% | 1 of 112 | 97.8% of 504 |
| `libs/common-security` | 147 | 98.6% | 2 of 18 | 98.6% |
| `libs/common-web` | 290 | 97.6% | 5 of 66 | 97.8% |
| `libs/events` | 367 | 96.5% | 5 of 42 | 94.9% |
| **Total** | **6,945** | **98.1%** | **65 of 870** | 98.5% of 2,686 |

**Frontend: 86.5%** of lines (86.2% of statements, 86.9% of branches, 85.2% of functions). Sprint 1: 79%.

| Area | Lines covered |
|---|---|
| Feature logic (`features/*/model`, `api`, `hooks`) | 85–100% |
| Screens (`features/*/ui`) | 90–98%, except payments (63%, below) |
| Shared API and login session (`shared/api`) | 100% (75% of branches in `session.ts`) |
| Shared components (`shared/ui`) | 86% |
| Map (`shared/map`) | 29% |
| Next.js pages (`app/`) | 0% (one page, `app/page.tsx`, at 100%) |

### What the numbers meant (Sprint 2)

**Where we're strong.** The rules that matter most are the best covered: seat requests, accepting and declining, auto-accept, cancellations and recurring trips in Trips (99%), and driver approval and documents in Accounts (99.7%). Each use case has unit tests with fakes, and each database, Redis and SMTP adapter has integration tests against the real thing. The seat-overselling risk has its own concurrency tests on real PostgreSQL (#50). On the frontend, the new Sprint 2 screens (posting a trip and a series, trip requests, auto-accept, driver approval, notifications, my trips) are 90–98% covered, which is why the total went from 79% to 86.5%.

**Where we're weak, and why.** The low numbers are in three places, and they share a cause: code that only runs when the real app starts, or in a real browser.

- **Startup and wiring.** Routing's startup (`routing/infrastructure/main.py`, 53%), the Routing event handler that frees cached detour plans when a request changes (`routing/adapters/events/handlers.py`, 54%), and Notifications' database-backed bell (`notifications/adapters/api/dependencies.py`, 64%). The tests give each app its dependencies directly, so the code that builds them at startup never runs in a test. The parts they connect are tested on their own.
- **Payments' hold edge cases** (`payments/application/holds.py` 89%, `payments/adapters/persistence/holds.py` 87%, 23 partly covered branches). The main paths (place a hold, release it three ways, a declined card) are tested; some rare ones aren't (below).
- **The browser.** Next.js pages, the map and Stripe's card field (below).

Dropping from 98% to 97% on the backend is from Payments and Routing growing faster than their tests; the other packages held steady or went up.

### Sprint 2 gaps, as written then

The gaps we know about, why they exist, and what we'll do. Each one points at the code.

**1. Pages, the map and the Stripe card field are never tested in a browser.** The Next.js pages (`web/src/app/`, 0%), the map (`shared/map/MapView.client.tsx`, 0%: MapLibre needs WebGL, which jsdom doesn't have) and Stripe's card field (`features/payments/ui/StripeCardField.tsx`, 7%: Stripe's iframe only loads in a real browser) are what a student actually sees, but our component tests run in jsdom. The only browser test is the post-deploy smoke test (#177), which logs in and searches. So a broken redirect between pages, a map that doesn't draw, or a card form that doesn't load would only be caught by hand. **Plan: before the final release**, Playwright tests in CI against the Docker stack for the main flow: a rider requests a seat with a saved test card, the driver accepts, and the rider sees the hold and the notification (#435).

**Update, Sprint 3: browser flows in CI, in mock mode (#435).** `e2e/*.flow.ts` click through the main flows in Chromium on every pull request (the `Browser flows (mock mode)` job): a rider asks for a seat until the driver accepts, sees "You're in" with the car and the notification in the bell, and the map draws the trip's route (MapLibre in WebGL, the first time `MapView.client.tsx` runs in a test); a rider without a card is sent to add one; a driver accepts a request for the last seat. They run against the web app built with the mock API (`e2e/build-mock-app.sh`), not the Docker stack: a full-stack job needs every service, OSRM, the seed and Stripe secrets in CI and takes 20 minutes or more, which we chose not to build in the last days. So the pages, the map and the redirects between them are covered; **still open:** the real Stripe card field (mock mode has no Stripe key) and the services behind the pages, which the post-deploy smoke test and the Stripe sandbox tests (#436) partly cover.

**2. Stripe itself is only tested by hand.** In CI, Payments runs against fakes and `stripe-mock`, which checks our requests' shape but not Stripe's behaviour. The tests against our real Stripe sandbox (a hold, its three kinds of release, a declined card) are opt-in and skipped in CI, because they need a test key. Some hold paths aren't tested at all (`payments/application/holds.py` lines 69, 101, 120, 148–151, 188–195): a card that needs 3-D Secure when the hold is placed (Stripe's `requires_action`, which should fail the hold), releasing a hold that was already captured, Stripe declining while a hold is being released, and two "not yet" early returns. These are rare, but they're about money. **Plan: before the final release**, unit tests for those paths with the fake gateway, and a scheduled workflow that runs the sandbox tests weekly with the test key (#436).

**3. Background work is tested one pass at a time.** Ride reminders (Notifications), placing holds before departure (Payments' hold worker) and freeing detour plans (Routing) all run in the background. Each is tested by calling one pass directly with a fake clock against a real database (for example `ReminderScheduler.run_once`), not by starting the service and waiting. What's untested is the loop around it (`reminder_scheduler.py` lines 106–110, `hold_worker.py` 91%) and the startup wiring above. A reminder that's never scheduled because the loop didn't start would only show up in the logs. **Plan:** the wiring tests (startup, Routing's handler, the bell) are small and **will be done before the final release** (#437). Running the real loops at real times in a test would be slow and flaky, so we **accept** that gap: the deploy's `/health` checks confirm each service starts, and the loops log every failed pass.

**Carried over from Sprint 1.** We said we'd add tests for the trip validation rules in `trips/domain/entities.py` (more free seats than seats, a time without a timezone, an arrival before the departure). They're still missing (lines 36, 45, 51, 54). They're added with the wiring tests (#437). The other Sprint 1 plan, Playwright, is partly done: the post-deploy smoke test exists, the flow tests are gap 1.

**Update, Sprint 3: the wiring tests are done (#437).**

| File | Sprint 2 | Now | Tested by |
|---|---|---|---|
| `routing/infrastructure/main.py` | 53% | 100% | `routing/tests/test_startup.py`: the real lifespan against PostgreSQL and Redis. It checks `/health`, the database and the OSRM clients, that the consumer joins both streams, that an event published to the stream reaches the handlers, and that shutdown closes everything |
| `routing/adapters/events/handlers.py` | 54% | 100% | `routing/tests/test_event_handlers.py` (#161), which covers every event |
| `notifications/adapters/api/dependencies.py` (the bell) | 64% | Bell fully covered | `notifications/tests/integration/test_notifications_api_db.py`: the bell's endpoints with the real database |
| `trips/domain/entities.py` (validation rules) | lines 36, 45, 51, 54 missing | All rules covered | `trips/tests/test_entities.py`: each rule on a trip built other than through `Trip.create` |

The startup test found a bug: if Routing's event consumer had stopped with an error, shutting the service down raised that error again and skipped closing Redis and the database pool. Shutdown now closes them either way. Running the background loops at real times stays an accepted gap (above).

**Update, Sprint 3: edge and error cases across every endpoint (#193).** Each service's API tests (`tests/test_contract.py`, `tests/test_errors.py`) check its own routes one at a time. The [edge case sweep](edge-case-sweep.md) checks all 76 public endpoints together, through the gateway, the way a careless or hostile client would. For each endpoint the cases come from the contracts: no token, forged tokens, IDs that aren't UUIDs or don't exist, broken bodies. Hand-written cases add the wrong user, the wrong order and `/internal` paths. It found one bug (Payments crashed on a local stack without a Stripe key, now fixed) and no 500s. The [checklist](edge-case-sweep-results.md) has every endpoint's result. It runs by hand against the local stack, before a release and after changing an endpoint's errors or login rules ([regression](regression.md)). Seat request states aren't in it, because locally a request needs a real Stripe key; Trips' API tests cover them.

### Sprint 1 report

Measured on `develop` at the end of Sprint 1, with 596 backend tests and 178 frontend tests. Backend 98% (98.5% of statements, 2,686 statements); frontend 79% of lines. The per-file reports are kept as PDFs: [backend](backend-coverage-sprint1.pdf), [frontend](frontend-coverage-sprint1.pdf). The per-package numbers are in the Sprint 2 table above for comparison.

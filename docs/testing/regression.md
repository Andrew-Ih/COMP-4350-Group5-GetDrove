# Regression testing

How we make sure a change doesn't break something that already worked (#181). In short:
**every automated test runs on every pull request and again on every merge into `develop`,
and a browser smoke test runs against the live site after every deploy.** A red run blocks
the merge, or (after a deploy) posts to Discord.

The kinds of tests and how to run them locally are in the
[testing strategy](testing-strategy.md); this page is about the regression process around
them. Numbers below are from the Delivery run for `develop` at the final release
([run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/47987688353),
`55fa6dd`, 7 December 2026, the code released as v1.0.0) unless a different source is given.

## 1. Which tests are in the regression suite

All of them. There's no separate, smaller regression suite:

| Suite | Tests | What's in it |
|---|---|---|
| Backend (pytest) | **2,680 passed**, 7 skipped | Domain and use-case unit tests, adapter tests, API and contract tests for all five services and the shared libraries, and integration tests against real PostgreSQL + PostGIS, Redis and Mailpit (testcontainers). Includes the workspace test that runs Trips, Payments and Notifications together for a failed payment (`tests/integration/`) and the seat concurrency tests (`services/trips/tests/concurrency/`). |
| Frontend (Vitest) | **669 passed** in 80 files | Model, hook, component, API-layer and mock-API tests |
| Smoke test helpers (Playwright project `unit`) | 5 passed | The Winnipeg-time helper the browser smoke test uses |
| Browser flows (Playwright, `e2e/*.flow.ts`) | 3 | In CI on every pull request, against the web app built in **mock mode** (#435): a rider asks for a seat until the driver accepts, sees it on the trip page and in the bell, and the map draws the trip's route; a rider without a card is sent to add one; a driver accepts a request for the last seat |
| Browser smoke test (Playwright, `e2e/`) | 1 | Against the **live site after each deploy**: a demo rider logs in and searches for a ride |

Alongside the tests, the same runs fail on: formatting and lint (Ruff, ESLint), types (mypy
strict, TypeScript), architecture rules (import-linter in every service), contracts out of
date with the code (`scripts/export_openapi.py --check`, `npm run api:check`), and a frontend
production build that doesn't compile.

The skipped backend tests are opt-in tests that use our real Stripe sandbox. There are 7:
6 cases of `test_stripe_sandbox_hold.py`, where a hold is placed and then released (request
cancelled, request declined, trip cancelled), captured (trip completed) or charged as a
no-show (in full or half), and 1 declined card in `tests/integration/`. They need a Stripe
test key, which CI doesn't have, so they're run by hand when the payment code changes:
`RUN_STRIPE_SANDBOX_HOLD=1` / `RUN_STRIPE_SANDBOX_FAILURE=1`. In CI, Payments is tested with
fakes and against `stripe-mock`. The hold logic itself (`payments/application/holds.py`) is
fully covered by those fakes, every retry, refusal and reconciliation path included (#436).

They also run once a week, on Mondays, in the **Stripe sandbox** workflow
(`.github/workflows/stripe-sandbox.yml`, #436), and it can be started by hand from the
Actions tab ("Run workflow"). It reads the repository secret `STRIPE_TEST_SECRET_KEY` (an
`sk_test_` key) and is skipped with a warning if that isn't set. A failed run posts to
Discord, like the deploy alert. GitHub only schedules a workflow, and only shows its "Run
workflow" button, once it's on the default branch (`main`), so the schedule starts with
v1.0.0. Before that, the sandbox tests were run locally with the commands above (all 7
passed on 6 December).

## 2. How we chose them

We run the **whole suite every time**, and don't pick tests by what changed:

- **It's fast enough.** The backend tests take under four minutes and the frontend under
  one, in parallel (section 5). Choosing a subset would save a minute or two and risk
  missing a break across services.
- **Our breaks cross service boundaries.** A change in one service's contract, event or
  shared library can break another. Example: a sync of `develop` into the auto-accept
  feature ([#418](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/418)) failed
  ([run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/44203058951))
  because a Trips change merged meanwhile (the trip detail returning the vehicle) broke
  two of the seat-request tests on that branch. A suite chosen by changed files wouldn't
  have run them.
- **No path filters.** Every pull request into `develop` or `main`
  runs both the backend and frontend jobs, even for a docs-only change. That also keeps the
  required status checks simple: they always report.

What we do choose is **which tests get written**: every bug fix comes with a test that
fails without the fix, and each risk we've identified gets a test aimed at it (see
section 7 for the seat concurrency test). Those rules are in the testing strategy's
[What a pull request needs](testing-strategy.md#what-a-pull-request-needs).

## 3. When it runs

| When | Workflow | What runs |
|---|---|---|
| Every push to a pull request into `develop` or `main` | [CI](../../.github/workflows/ci.yml) | Everything in section 1 except the browser smoke test. A new push cancels the run still going for that pull request. |
| Every merge into `develop` | [Delivery](../../.github/workflows/delivery.yml) | The same checks again, on the merged code. Only if they pass are the eight Docker images built and published to GitHub Container Registry. |
| Every deploy to the live site (a release merged into `main`) | [Deploy](../../.github/workflows/deploy.yml) | `/health` of the home page and every service over HTTPS, a real route from OSRM, then the Playwright smoke test against https://getdrove.duckdns.org |
| By hand | Actions tab, or `bash scripts/check.sh` locally | CI can be run on any branch with "Run workflow"; `scripts/check.sh` runs the same checks on a laptop before pushing |
| Pull requests into `develop` and `main`, and every Monday | [CodeQL](../../.github/workflows/codeql.yml) | Security analysis of the Python and TypeScript code (#179) |
| Pull requests into and pushes to `develop` and `main` | [Trivy](../../.github/workflows/trivy.yml) | Known vulnerabilities in the eight images' packages, HIGH and CRITICAL with a fix (#188) |
| Every Monday, and by hand after changing the payment code | [Stripe sandbox](../../.github/workflows/stripe-sandbox.yml) | The 7 sandbox tests against our real Stripe test account (#436) |
| By hand, against the local stack: before a release, and after changing an endpoint's errors, validation or login rules | [Edge case sweep](edge-case-sweep.md) (`uv run python scripts/edge_case_sweep.py --markdown docs/testing/edge-case-sweep-results.md`) | Every public endpoint with no token, forged tokens, bad IDs and broken bodies, plus wrong-user, wrong-state and `/internal` cases. Every error must be Problem Details, never a 500. It rewrites the [checklist](edge-case-sweep-results.md), so commit that too. Local only: it logs in past the live site's rate limit and posts trips (#193) |

Running the suite again after the merge matters because a pull request is tested against
`develop` as it was when the branch was last updated. Our ruleset makes pull requests into
`develop` and `main` be up to date with the target branch before merging, and Delivery checks
the result anyway.

## 4. Tools

| Tool | Used for |
|---|---|
| **pytest** (+ pytest-asyncio, pytest-cov) | All backend tests and backend coverage |
| **testcontainers** | Throwaway PostgreSQL + PostGIS, Redis, Mailpit and stripe-mock containers for integration tests |
| **httpx** (`ASGITransport`) | Calling each service's real FastAPI app in tests |
| **Vitest** + React Testing Library + MSW | Frontend tests and coverage |
| **Playwright** | The browser flows on every pull request (mock mode), and the smoke test after a deploy |
| **Ruff, mypy, import-linter, ESLint, TypeScript** | Static checks that run in the same jobs |
| **GitHub Actions** | Runs it all. Rulesets make the `Backend checks` and `Frontend checks` jobs required before merging. |
| **Discord webhook** | Tells the team when a deploy or the smoke test fails |

## 5. How long it takes

From GitHub Actions in Sprint 3 (19 November to 7 December):

| What | Time |
|---|---|
| CI on a pull request (three jobs in parallel) | **3.9 minutes** median over 232 successful runs; 90% finished within 4.8 minutes (shortest 2.6, longest 6.7) |
| Backend job | about 4 minutes, of which the tests take **4 min** (2,680 tests, including starting the containers) |
| Frontend job | about 2 minutes, of which the tests take under a minute (669 tests); installing dependencies takes about a minute |
| Browser flows job | about 2 minutes, most of it building the mock-mode app and installing Chromium; the 3 flows take 37 s |
| Delivery on `develop` (checks, then building and publishing the images) | **5.2 minutes** median over 74 successful runs (3.4 to 6.3 for 90% of them) |
| Deploy, including the smoke test | **3.2 minutes** for v0.3.0 ([run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/47229303297)); 7 minutes for v0.2.2 in Sprint 2, before the browser was cached |

CI grew from 2.5 to 3.9 minutes since Sprint 2 because the backend suite grew by 45% and the browser flows were added. It's still short enough to run everything on every pull request.

## 6. What happens when it fails

**On a pull request:** the `Backend checks` or `Frontend checks` job goes red, and GitHub
won't let the pull request be merged. Both are required status checks in our rulesets for
`develop` and `main`, together with one approving review. The
**author fixes it** on their branch. If the failure is caused by someone else's merge (as in
the sync above), the author of the branch being synced fixes it, and asks the owner of the
other change if the fix touches their code. Failed runs keep their test report and coverage as downloadable artifacts for 14 days.

In Sprint 3, 18 of 276 CI runs failed and 26 were cancelled by a newer push. Each failure
was fixed with another push to the same branch, and the required checks mean only a green
run can be merged. One failure was a regression the suite caught across pull requests: the
shared-trip page's tests failed once the contracts narrowed a shared trip's status (#517),
and were fixed before merging.

**On `develop` (Delivery):** no images are published for that commit, so it can't be
released. Whoever merged it fixes it straight away or reverts it. This hasn't happened: every
Delivery run that finished passed (33 in Sprint 2, 74 in Sprint 3; one was cancelled).

**After a deploy:** if the deploy, the health checks or the browser smoke test fails, the
run goes red and the **Alert on Discord** job posts the failed run's link to the team
channel. The Playwright screenshot and trace are kept as the `smoke-test-report` artifact. The
person who ran the release looks first. If the live site is broken, they **roll back** by
running Deploy by hand with `image_tag` set to the previous release's commit (see
[deployment](../deployment/deployment.md)), then fix forward through a pull request as
usual. Running Deploy by hand with `test_alert` ticked checks the alert itself: nothing is
deployed and the smoke test fails on purpose.

**Flaky tests** are treated as failures, not rerun until they pass. When a frontend test for
a driver's posted-trip requests failed only sometimes, it was fixed rather than retried
([#399](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/399)). The one exception
is the browser smoke test after a deploy, which Playwright retries once (`retries: 1` in
[`e2e/playwright.config.ts`](../../e2e/playwright.config.ts)): the first page load right after
the containers restart can be slow, and that isn't a bug in our code. A second failure fails
the deploy and alerts Discord, and the retry shows up in the test report.

## 7. Example: a regression test for a past risk

Selling the same seat twice was one of our biggest risks: two drivers' clicks, or a driver's
accept racing an auto-accept rule, could both take the last seat. Story #46 fixed that with
one guarded database update ([ADR 0024](../architecture/adr/0024-seat-counting.md)), and #50
added
[`services/trips/tests/concurrency/test_seat_oversell.py`](../../services/trips/tests/concurrency/test_seat_oversell.py)
so it stays fixed. It runs on real PostgreSQL with every pull request:

- 20 riders accepted at the same moment for **1 seat**: exactly one gets it, 19 get
  `409 seat_taken`, and exactly one `RequestAccepted` event is published. It runs three
  times in each run, to show it isn't flaky.
- 20 riders for **3 seats**: exactly three are accepted.
- An **auto-accept racing a manual accept** for the last seat: only one wins.
- A **cancelled seat** is taken by the next rider straight away.

If anyone removes the lock or changes how seats are counted, these fail on that pull request.

## Evidence

- CI on a pull request: [run for #432 (payment card)](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/44353361571), both jobs green in 3.1 minutes
- Delivery on `develop`: [run #33](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/44354061351), checks then the eight images, 6.1 minutes
- Delivery for the final release: [run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/47987688353), all three check jobs then the eight images, 5.5 minutes
- A regression caught before merging: [failed run on the sync for #41](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/44203058951), fixed in [#418](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/418)
- All runs: [Actions](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions)

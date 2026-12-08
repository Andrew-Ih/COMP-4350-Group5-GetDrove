# Sprint 3: The finished product

> Back to [README](README.md) · Previous: [Sprint 2](sprint2.md) · Milestone: [Sprint 3](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/milestone/3) · Board: [GetDrove project](https://github.com/users/Andrew-Ih/projects/3)

**Live site:** https://getdrove.duckdns.org · **Release:** `v1.0.1`, tag `sprint-3` · **Images:** [DockerHub](#docker-and-dockerhub)

| | |
|---|---|
| [For the evaluator](#for-the-evaluator) | Accounts, the Stripe test card and a 15-minute tour |
| [Final project summary](#final-project-summary) | What Sprint 3 added and where the product ended up |
| [Testing status](#testing-status) | Unit, integration and regression testing, coverage, and the gaps that remain |
| [Load testing](#load-testing) | JMeter at 20 and 50 users, results and the bottleneck |
| [Performance investigation](#performance-investigation) | Profiling trip search, and what we changed |
| [Security analysis](#security-analysis) | CodeQL and Trivy in the pipeline, and what we did with the findings |
| [Docker and DockerHub](#docker-and-dockerhub) | Dockerfiles, published images, runtime configuration |
| [Deployment and CI/CD](#deployment-and-cicd) | Workflows, how a release reaches the live site, secrets |
| [Final documentation](#final-documentation) | Where everything is |
| [Feedback and reflection](#feedback-and-reflection) | Feedback we acted on, and our final reflection |
| [Known limitations](#known-limitations) | Technical debt, deferred work and risks |

## For the evaluator

**Live site:** **https://getdrove.duckdns.org**, on a phone or a laptop. Nothing needs to be installed or run locally.

**Accounts.** Every demo rider and driver uses the password **`GetDroveDemo2026`** (the admin's is in our UM Learn submission). They're verified UofM accounts with made-up people and data; their notifications appear in the bell (no emails are sent to them). You can also sign up with your own `@myumanitoba.ca` address.

| Role | Email | Good for |
|---|---|---|
| Driver | `getdrove.demo.maya@myumanitoba.ca` | Her next trip to campus has Priya accepted and Noah waiting, with the minutes each adds. Trip day, earnings, auto-accept |
| Rider | `getdrove.demo.priya@myumanitoba.ca` | An accepted seat on Maya's next trip: trip day, chat, sharing, rating |
| Rider | `getdrove.demo.noah@myumanitoba.ca` | A pending request on the same trip |
| Rider | `getdrove.demo.owen@myumanitoba.ca` | No card yet, to try adding the test card |
| Driver | `getdrove.demo.sam@myumanitoba.ca` | Waiting for approval, so he can't post yet |
| Admin | `getdrove.demo.admin@myumanitoba.ca`, with its own password, **in our UM Learn submission** | **Driver applications** in the account menu: Sam's is waiting to be approved or rejected with a reason. The admin password isn't the demo one because an admin can open applicants' uploaded documents, and this file is public |

All the demo people, their commutes and cars: [infra/seed/README.md](infra/seed/README.md).

**Stripe test card:** **`4000 0012 4000 0000`** (Canadian Visa), any future expiry, any CVC, a Canadian postal code such as `R3T 2N2`. `4000 0000 0000 0002` is declined, to see the failure. Stripe is in test mode: no real money moves, and driver payouts are simulated.

### A suggested tour (about 15 minutes)

A trip can be started from **30 minutes before departure**, so the trip-day part of the tour uses a trip you post yourself, leaving soon.

1. **Rider: find a ride.** Log in as **Noah** and search for a ride to campus on a weekday morning. Open Maya's trip: the part of the route you'd ride, your pickup point, the walk to it, your share of the cost, and your pending request in **My trips**. Then log in as **Owen**, who has no card yet: add the test card below from the account menu → **Payment card**. (A rider without a card who asks for a seat is sent there first.)
2. **Driver: decide.** Log in as **Maya** and open her next trip to campus: each request shows the minutes it adds and where the pickup falls in the order. Accept Noah. Turn on auto-accept in the account menu.
3. **A trip, end to end.** As Maya, post a trip to campus from Osborne Village leaving in about **20 minutes**. As **Priya** (in another browser or a private window), search for it and ask for a seat; as Maya, accept. Then, on the trip's day page:
   - Maya starts the trip, marks Priya picked up and completes it. Priya's trip day shows her pickup time and ETA, and the trip chat works for both of them.
   - Before completing, Priya can **share her trip**: the link opens a public page with first names, the car and her pickup, and stops working when the trip ends.
   - After completing, both can **rate** each other (a rating stays hidden until both have rated, or for 72 hours). Priya's card is charged only now, and the trip appears on Maya's **earnings** page with its payout day.
4. **Safety.** As Priya, report or block someone from a trip; blocked people disappear from each other's search and requests, and are listed in the account menu under **Blocked people**.
5. **Edge cases worth trying:** a request on a full trip, cancelling an accepted seat, a time in the past, an address outside Winnipeg, or a broken share link (`/shared/not-a-real-link`).
6. **Last, the rate limit:** log in wrongly more than 10 times in a minute and you'll be asked to wait. Try it at the end: the limit is per network address, so on shared Wi-Fi (campus) it applies to everyone on that network for a minute.

## Final project summary

Sprint 2 ended with the core loop: post, search, request, accept, hold the payment. Sprint 3 made a trip **happen**: the day itself, the charge after it, the driver's earnings, and the safety features around it, then hardened, measured and documented the whole system.

| User story | What a student can do now |
|---|---|
| [#59 Mark riders as picked up or no-show](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/59) | As a driver, start the trip (from 30 minutes before departure), mark each rider picked up or a no-show, and complete it |
| [#159 See my pickup time and ETA](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/159) | As a rider, see the pickup order, your pickup time and the arrival time, kept up to date as the driver marks pickups |
| [#60 Trip group chat](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/60) | Chat with the driver and the other accepted riders; a rider who leaves loses access |
| [#67 Charge only after the trip happens](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/67) | The held share is **charged when the driver completes the trip**, and a no-show is charged under the cancellation policy (Sprint 2 placed and released the holds) |
| [#73 View driver earnings](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/73) | As a driver, see pending and paid-out earnings, a weekly chart and each trip's charges; a weekly settlement marks them paid out (simulated) |
| [#75 Rate the other party after a trip](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/75) | Rate the driver or each rider with stars and a comment, double-blind, within 7 days; averages and trip counts appear on profiles |
| [#77 Report or block a user](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/77) | Report someone with a reason, block them so neither sees the other in search or requests, and unblock from a list |
| [#78 Share trip with someone outside the app](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/78) | Share a link to a public page showing the trip's status, first names, the car and the pickup; it ends with the trip |
| [#464 Remove a payment card](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/464) | Remove a saved card, or replace it |
| [#465 Which part of the route I'll ride](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/465) and [#471 The real walking route](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/471) | The trip map highlights the part of the route the rider is in the car for, and draws the walk to the pickup along real paths |
| [#474 Verifying my email logs me in](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/474) | Verifying your email logs you in, and the tab you signed up in moves on by itself (instructor feedback) |
| [#20 Cancel a posted trip](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/20) and [#76 Repeat no-shows](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/76) | A driver's late cancellations are recorded on their profile ([#134](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/134)); no-shows are counted on the rider's profile ([#170](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/170)), and a rider over the no-show limit always waits for the driver instead of being auto-accepted ([#171](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/171)) |

**Hardening and quality work in Sprint 3:** browser tests of the main flow in CI ([#435](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/435)), the untested payment paths and a weekly Stripe sandbox run ([#436](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/436)), startup wiring tests ([#437](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/437)), an edge and error case sweep of every public endpoint ([#193](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/193)), rate limiting on login, signup and resend ([#190](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/190)), UI polish on phones ([#195](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/195)), security scanning ([#188](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/188)), versioned images on DockerHub ([#189](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/189)), load testing ([#191](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/191)) and profiling ([#192](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/192)).

## Testing status

**[Testing strategy](docs/testing/testing-strategy.md)** (tools, kinds of tests, mocking) and **[Regression testing](docs/testing/regression.md)** (what runs, when, how long, what happens on failure). In short:

- **Unit tests:** domain rules and use cases in every service with in-memory fakes, and every frontend model, hook and screen with React Testing Library.
- **Integration tests:** each adapter against the real thing in containers (PostgreSQL + PostGIS, Redis Streams, Mailpit, stripe-mock), each HTTP call between services against canned answers and failures, a workspace test that runs Trips, Payments and Notifications together, and concurrency tests that fire 20 accepts at one seat.
- **Browser tests:** three Playwright flows in mock mode on every pull request, and a smoke test against the live site after every deploy.
- **Regression:** the whole suite on every pull request and again on every merge into `develop`: **2,680 backend tests, 669 frontend tests and 3 browser flows**, 3.9 minutes median. A red run can't be merged.

**Coverage** (final release, all passing; [report](docs/testing/testing-strategy.md#final-report-v100), [run](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/runs/47987688353)): **backend 98%** (98.6% of statements; every service 97.8% or more), **frontend 87.9% of lines**. The low frontend numbers are the Next.js pages, the map and Stripe's card field, which only run in a browser; the browser flows exercise them, but Playwright isn't counted in coverage.

**Sprint 2's gaps** ([detail](docs/testing/testing-strategy.md#what-happened-to-the-sprint-2-gaps)): browser tests **added**, in mock mode rather than against the full stack (#435); Stripe's untested paths **fixed** and the sandbox run weekly (#436); startup wiring **fixed** (#437), with running background loops at real times **deferred** on purpose.

**Gaps that remain:** no end-to-end run through the real services in CI, Stripe's card field in a real browser, background loops at real times, and performance checked by hand rather than on every pull request ([detail](docs/testing/testing-strategy.md#the-gaps-that-remain)).

## Load testing

Full report: [Load test, Sprint 3](docs/performance/load-test-sprint3.md) ([#191](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/191)). Test plan and how to run it: [`load-tests/`](load-tests/README.md).

We ran JMeter on the full stack, capped to the live server's size (2 cores, production memory limits), and seeded at our planned size: 500 users and 100 trips at the morning peak.

| | Baseline, 20 users | Peak, 50 users for 5 min |
|---|---|---|
| Throughput | 200 / min | 499 / min |
| 95th percentile | 114 ms | 94 ms |
| Errors | 0% | 0% |

Every target in the [non-functional expectations](docs/product/non-functional.md) is met. At the 95th percentile, in the slower of the two runs: detour quotes take 50 ms against a 1 s target, every screen is under 1 s (the slowest, search, is 367 ms), and route computation takes 142 ms against a 3 s target. The bottleneck is **trip search**, which calls Accounts, then Routing, then Payments once per matching trip. We investigated it next (below).

## Performance investigation

**Report:** [Profiling trip search](docs/performance/profiling-search.md) ([#192](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/192), [#556](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/556)), with the raw py-spy profiles in [`profiling-results/`](docs/performance/profiling-results/).

We picked **trip search** because the load test showed it was the slowest frequent request. With py-spy on Routing and Trips, service timings from the logs and `EXPLAIN ANALYZE` on both queries, we found:
- **the databases were fine:** 0.36 ms in Trips, and 13 ms in Routing using the spatial index;
- **Routing** spent 22% of its CPU asking OSRM for the road name of the same fixed points on every search, and 10% reopening connections;
- **Trips** spent 37% of its CPU on one call to Payments per matching trip, up to 39 for one search.

We fixed all three: Routing remembers road names and keeps connections open, and Payments prices every trip in one call (a new contract endpoint, tested to give exactly the price a seat request charges). With 10 searches at once, **throughput doubled** (6.4–7.3 → 12.3–14.4 searches a second) and the **median halved** (1.2–1.4 s → 0.62–0.70 s). What we learned: the slow part was the number of calls between services, not the database, and fixing it moved the bottleneck to Routing's single worker, which is the next step.

## Security analysis

**Write-up:** [docs/security](docs/security/README.md) ([#188](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/188), [#545](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/545)).

| Tool | Where it runs | Blocks a merge? |
|---|---|---|
| [CodeQL](.github/workflows/codeql.yml) | Our Python and TypeScript, on every pull request and weekly | Yes: a new High or Critical alert fails the required check |
| [Trivy](.github/workflows/trivy.yml) | The eight Docker images, on every pull request and push to `develop` and `main` | Yes, same rule |
| [Dependabot](.github/dependabot.yml), `npm audit` | Dependencies, weekly and before a release | No; its pull requests go through the same checks |

Results: the repository's **Security → Code scanning** tab, one category per Trivy image.

- **Most significant finding:** Trivy found **221 High/Critical** vulnerabilities in our images, all in packages we never chose: outdated OpenSSL in the Python base image, a copy of `tar` inside npm in the web image, and `urllib3`, `msgpack` and `setuptools` bundled inside the base image's own pip. Our own dependencies were clean.
- **Fixed:** 61 of them, by installing Debian's security updates and removing pip and npm from the runtime images (the services never use them), plus `certifi` in `uv.lock`. `npm audit`'s 9 findings (all in development tools) were fixed too.
- **Accepted with a reason:** the 160 in the two OSRM images come from the upstream image's Debian 11, which is past its support. OSRM has no published port or route, so only Routing can reach it; moving to OSRM 6 is planned.
- **Not applicable:** CodeQL's 2 alerts: SHA-256 in a password hasher used only in tests (production uses Argon2id), and a missing origin check in MSW's generated service worker, which only runs in mock mode.

## Docker and DockerHub

**Dockerfiles:** one for all five Python services ([`infra/docker/python-service.Dockerfile`](infra/docker/python-service.Dockerfile), built per service), the web app ([`web/Dockerfile`](web/Dockerfile)) and the two routing engines ([`infra/osrm/Dockerfile`](infra/osrm/Dockerfile), with Winnipeg's map for car and foot). Multi-stage, non-root, no secrets in any image; how they're built: [Local Docker setup](docs/deployment/docker-setup.md#7-the-service-image).

**DockerHub:** each release's eight images are published by the [Release images workflow](.github/workflows/release.yml) as `1.0.0` and `latest` ([#189](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/189)). It copies exactly the images the live site runs, rather than building new ones.

| Image | DockerHub |
|---|---|
| Accounts | [andrewiheanacho/getdrove-accounts](https://hub.docker.com/r/andrewiheanacho/getdrove-accounts) |
| Trips | [andrewiheanacho/getdrove-trips](https://hub.docker.com/r/andrewiheanacho/getdrove-trips) |
| Routing | [andrewiheanacho/getdrove-routing](https://hub.docker.com/r/andrewiheanacho/getdrove-routing) |
| Payments | [andrewiheanacho/getdrove-payments](https://hub.docker.com/r/andrewiheanacho/getdrove-payments) |
| Notifications | [andrewiheanacho/getdrove-notifications](https://hub.docker.com/r/andrewiheanacho/getdrove-notifications) |
| Web app | [andrewiheanacho/getdrove-web](https://hub.docker.com/r/andrewiheanacho/getdrove-web) |
| Routing engine, car | [andrewiheanacho/getdrove-osrm-car](https://hub.docker.com/r/andrewiheanacho/getdrove-osrm-car) |
| Routing engine, foot | [andrewiheanacho/getdrove-osrm-foot](https://hub.docker.com/r/andrewiheanacho/getdrove-osrm-foot) |

**Runtime configuration:** every setting is an environment variable. [`infra/docker-compose.prod.yml`](infra/docker-compose.prod.yml) lists what each image needs, and [deployment.md](docs/deployment/deployment.md#release-images-on-dockerhub) explains running a release from DockerHub. Secrets are never in the images: they come from the server's `.env`, which the deploy writes from GitHub Secrets.

## Deployment and CI/CD

**Live site:** **https://getdrove.duckdns.org**: a Google Cloud VM (e2-standard-2) running Docker Compose behind Traefik, with HTTPS from Let's Encrypt and email through Brevo.

| Workflow | Trigger | What it does |
|---|---|---|
| [CI](.github/workflows/ci.yml) | Every pull request | All checks and tests, and the browser flows (required to merge) |
| [Delivery](.github/workflows/delivery.yml) | Every merge into `develop` | CI again, then builds the eight images and publishes them to GitHub Container Registry |
| [Deploy](.github/workflows/deploy.yml) | Every merge into `main` (a release), or by hand to roll back | Deploys the images built for `develop`, checks health and a real route, runs a Playwright smoke test on the live site, alerts Discord on failure |
| [Release images](.github/workflows/release.yml) | A release tag | Copies the release's images to DockerHub |
| [CodeQL](.github/workflows/codeql.yml), [Trivy](.github/workflows/trivy.yml) | Pull requests and pushes | Security scanning (above) |
| [Stripe sandbox](.github/workflows/stripe-sandbox.yml) | Weekly and by hand | The payment tests against our real Stripe test account |
| [Seed demo data](.github/workflows/seed-demo.yml) | By hand | The demo accounts and trips on the live site |

**Secrets:** database passwords, the token signing key, the share-link key, Brevo, the Stripe test key, the deploy key, DockerHub, the demo password and the Discord webhook are GitHub Secrets; the server's `.env` is written from them on each deploy, and nothing secret is in the repository. Names and purposes: [deployment.md § Secrets](docs/deployment/deployment.md#3-secrets).

**Documentation:** [Deployment](docs/deployment/deployment.md) · [Server setup](docs/deployment/server-setup.md) · [Rolling back](docs/deployment/deployment.md#5-rolling-back) · [Git workflow and releases](docs/process/git-workflow.md)

## Final documentation

| What | Where |
|---|---|
| Overview and navigation | [README](README.md) |
| Architecture | [Architecture](docs/architecture/architecture.md) (components, calls and events, sequences, CI/CD), [decisions (ADRs)](docs/architecture/adr/README.md), [tech stack](docs/architecture/tech-stack.md), [monorepo](docs/architecture/monorepo.md), [location privacy](docs/architecture/location-privacy.md) |
| API and interfaces | [API documentation](docs/api/README.md) (Swagger UI, every endpoint and event), [contracts](contracts/README.md), generated from the code and checked in CI |
| Local developer setup | [Local setup](docs/deployment/local-setup.md) (versions and dependencies), [Local Docker setup](docs/deployment/docker-setup.md) |
| Testing | [Testing strategy](docs/testing/testing-strategy.md), [Regression testing](docs/testing/regression.md), [Edge case sweep](docs/testing/edge-case-sweep.md) |
| Performance and security | [Load test](docs/performance/load-test-sprint3.md), [Profiling](docs/performance/profiling-search.md), [Security](docs/security/README.md) |
| Deployment and configuration | [Deployment](docs/deployment/deployment.md), [Server setup](docs/deployment/server-setup.md), [Demo data](infra/seed/README.md) |
| Product | [Vision](docs/product/vision.md), [Core features](docs/product/core-features.md), [Non-functional expectations](docs/product/non-functional.md) |
| Work tracking | [Project board](https://github.com/users/Andrew-Ih/projects/3), [Sprint 3 milestone](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/milestone/3) |

## Feedback and reflection

### Feedback addressed since Sprint 2

All of it, and what we changed: [Feedback close-out](docs/retros/feedback.md). The two most significant:

- **"Login verification takes way too long to send an email; we thought it didn't send"** (cross-team testing, [#472](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/472)). The email wasn't slow: UofM's Microsoft 365 opens every link in incoming email to check it, and our verify page used the link as soon as it loaded, so the student's own click found it already used. Verifying now takes a button press, which link checkers don't do ([#511](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/511)). We confirmed it with real UofM addresses on the live site.
- **"The address search is in a confusing place relative to the pickup area"** (cross-team testing, #472). You now type the address in the pickup or drop-off row itself, like Google Maps or Apple Maps ([#513](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/513)).

### Final team reflection

**What did performance or security analysis reveal that normal functional testing did not?**
Our 3,300 automated tests all passed while search made one call to Payments for every matching trip and asked OSRM the same road names on every search. Nothing was wrong, so no test could fail; it only showed as time, under load, in a profiler. Security scanning was the same: our own dependencies were clean, but Trivy found 221 High and Critical vulnerabilities in software we never chose, such as the copy of `tar` inside npm and the packages bundled inside the base image's pip, none of which our code runs. Functional tests check what the code does; these tools showed what it costs and what ships alongside it. The fixes were small (a cache, a batch endpoint, removing pip and npm from the images), but we'd never have looked without them.

**Which technical practice had the largest positive impact on project quality?**
Writing the contract first. Each feature started with a reviewed pull request that only changed the OpenAPI contracts and event schemas (for example [#522](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/pull/522) for all of Sprint 3's ratings, safety and sharing endpoints). The contracts are generated from the code, the frontend's types are generated from the contracts, and CI fails if any of them drift. That let the frontend build every screen against a mock API while the backend was still being written, and when the two met there was little to fix. It also made reviews sharper: a missing error code or a field that leaked private data was caught in the contract, before any code depended on it.

Our Sprint 3 retro: [docs/retros/sprint3.md](docs/retros/sprint3.md).

## Known limitations

**Deferred or partly done**

- **Payouts are simulated.** Riders' cards are really charged in Stripe's test mode, but drivers' weekly payouts only mark earnings as paid; no money is sent. Real payouts need Stripe Connect and driver onboarding.
- **No live tracking.** Pickup times and ETAs come from the planned pickup order, updated as the driver marks pickups, not from GPS ([ADR 0018](docs/architecture/adr/0018-live-tracking-as-stretch-goal.md)).
- **Reports are stored but there's no admin screen to review them** yet, and reporting someone doesn't notify anyone.
- **No historical backfill:** no-show and late-cancellation counts start from the release that added them.

**Technical debt and residual risks**

- **Routing is now search's bottleneck.** It runs one worker; a second is the next step ([profiling](docs/performance/profiling-search.md#6-whats-left)). Login takes up to 1.9 s when 50 people log in at once, because password hashing is slow on purpose.
- **One search in about 1,800 returned 503 under load** after the search fix, with no error logged by the service behind it. We think it's a reused connection closing; Trips doesn't yet log which dependency failed.
- **Load tests ran on a laptop sized like the server**, not on the server itself, and aren't repeated automatically.
- **The OSRM images carry 160 known vulnerabilities** from their upstream Debian 11 base (accepted, above). **GitHub Actions are pinned by tag**, not commit SHA, except Trivy's.
- **Major dependency updates were held back for the release** (#479): openapi-fetch, the Stripe SDK, ESLint, TypeScript and the GitHub Actions, among others. They're the first thing to take after the release.
- **Testing gaps** ([above](#testing-status)): no end-to-end run through the real services in CI, and Stripe's card field is only checked by hand in a browser.
- **A rider is told they're in before their card is held.** If the hold then fails, they lose the seat and are told why ([ADR 0025](docs/architecture/adr/0025-payment-holds.md)).
- **Service-to-service calls carry no token.** `/internal/...` endpoints rely on the gateway never exposing them, which the edge case sweep checks; someone already inside the server's Docker network could call them ([common-security](libs/common-security/README.md#service-to-service-calls)).
- **Share links can appear in the server's request logs.** Anyone with server access could open an active one until it expires.
- **Hosting:** a free DuckDNS domain and the Google Cloud trial credit, which runs out in January 2027; emails from our sender sometimes land in spam.

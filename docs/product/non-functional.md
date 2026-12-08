# Non-Functional Expectations

> Back to [README](../../README.md) · [Sprint 0](../../sprint0.md)

These are the expectations we set in Sprint 0 for how GetDrove should behave. They're kept as written; [how the final release measured up](#how-the-final-release-measured-up) is at the end.

## Performance

- **Detour quotes return in under 1 second.** A driver reviewing requests is waiting on this, so it's the one path that can't feel slow.
- Most screens are simple database reads and should load in under 1 second.
- Route computation for a newly posted trip finishes within 3 seconds.

## Scalability

- Baseline target: 500 registered users and 100 posted trips per day.
- Load test target: 50 concurrent users sustained for 5 minutes without errors or timeouts.
- The Routing service is the bottleneck, since route computation is the most expensive operation. Load tests target it specifically.
- Real traffic is bimodal, mostly 7:00–8:30am and 3:30–5:30pm, so the system has to handle spikes rather than steady load.

## Reliability

- If Notifications is down, trips still run, and messages are delivered when it recovers.
- If Routing is down, accepted trips are unaffected, and new quote requests fail with a clear error instead of hanging.
- Failed requests return meaningful error messages, never a blank 500.

## Security and privacy

- Signup is restricted to verified @myumanitoba.ca addresses.
- All API endpoints except signup and login require a valid token.
- Home addresses are never returned to other users. Riders get a pickup point on the route; drivers see the pickup point, not the residence.
- No real card data touches our systems (Stripe test mode).
- Automated dependency vulnerability scanning runs in CI.

## Maintainability and testability

- Each service owns its own database and doesn't read another service's data directly.
- Services talk to each other through documented APIs.
- Tests run automatically in CI on every pull request, aiming for around 70% coverage on core logic.
- The whole system runs locally with a single Docker command.

## Usability and accessibility

- A driver can post a trip in under 60 seconds.
- A rider goes from opening the app to requesting a seat in three interactions or fewer.
- Mobile-first. GetDrove gets used standing outside in winter, on a phone, with gloves on: large touch targets, high contrast, and no small text.

## How the final release measured up

| Expectation | Result | Evidence |
|---|---|---|
| Detour quotes under 1 s | **Met:** 50 ms at the 95th percentile with 50 users | [Load test](../performance/load-test-sprint3.md) |
| Screens under 1 s | **Met:** the slowest, search, was 367 ms at the 95th percentile, and profiling then halved it | [Load test](../performance/load-test-sprint3.md), [profiling](../performance/profiling-search.md) |
| Route computation under 3 s | **Met:** 142 ms at the 95th percentile | [Load test](../performance/load-test-sprint3.md) |
| 50 users for 5 minutes, no errors | **Met:** 0 errors, seeded at 500 users and 100 trips | [Load test](../performance/load-test-sprint3.md) |
| Routing is the bottleneck | **Not quite:** routes are computed once, when a trip is posted. The slowest frequent request was search, because of how many calls it made between services; after fixing that, Routing's single worker is the next limit | [Profiling](../performance/profiling-search.md) |
| Notifications down: trips still run | **Met:** its events wait in Redis and are handled when it's back | [Architecture](../architecture/architecture.md) |
| Meaningful errors, never a blank 500 | **Met:** every error is Problem Details with a stable code; the sweep of all 77 public endpoints found no 500s | [Edge case sweep](../testing/edge-case-sweep.md) |
| Every endpoint needs a token except signup and login | **Met**, with intended exceptions: verifying and resending the email, refreshing and ending the session (they use the refresh cookie), the public keys, `/health`, and the shared-trip page, which is public by design and shows only allowlisted fields | [API documentation](../api/README.md) |
| Home addresses never shown to other users | **Met:** the driver's end of a route is cut off for riders, and riders' locations are never stored or logged | [Location privacy](../architecture/location-privacy.md) |
| Dependency scanning in CI | **Met:** CodeQL, Trivy and Dependabot, with CodeQL and Trivy required on every pull request | [Security](../security/README.md) |
| About 70% coverage on core logic | **Exceeded:** backend 98%, frontend 88% | [Testing strategy](../testing/testing-strategy.md#final-report-v100) |
| Runs locally with one Docker command | **Met:** `docker compose up --build` from the root | [Local setup](../deployment/local-setup.md) |
| Mobile-first | Every screen was checked at phone and laptop widths before the release (#195) | [Sprint 3](../../sprint3.md) |

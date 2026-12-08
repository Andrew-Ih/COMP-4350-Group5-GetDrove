# ADR 0033: Rate limits on login, signup and resend, at the gateway

- **Status:** Accepted
- **Date:** 2026-12-06

## Context

Logging in, signing up and resending the verification email are the only endpoints anyone can call without an account. Without a limit, someone can guess passwords as fast as Accounts answers, or flood a student's inbox with verification emails (#190). Argon2id makes each login slow on purpose ([ADR 0020](0020-password-hashing.md)), which also makes many logins at once expensive.

## Options considered

- **In Accounts, with Redis counters:** precise (per email as well as per address), but more code in the service and a Redis dependency on the login path.
- **At the gateway, with Traefik's rate-limit middleware (chosen):** configuration only, and refused requests never reach Accounts.
- **No limit:** not acceptable for a public site.

## Decision

Traefik limits `POST /api/accounts/auth/login`, `/signup` and `/resend-verification` together, per client IP address: **10 a minute on average, with bursts of 10**. Past that it answers `429`, and the app tells the student to wait a minute. It's configured only in the production Compose file, so local development, tests and load tests aren't limited.

## Consequences

**Positive**

- Password guessing drops from hundreds a minute to ten, and verification emails can't be used to spam a student.
- No application code, and the limit is visible next to the rest of the gateway config.

**Negative / trade-offs**

- It's per IP address, so a guesser using many addresses isn't stopped, and students sharing one address (campus Wi-Fi) share the limit.
- The local stack doesn't behave like production here; the limit is checked by hand after a deploy ([deployment](../../deployment/deployment.md)).

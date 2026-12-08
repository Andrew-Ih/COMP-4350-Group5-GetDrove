# ADR 0031: Double-blind ratings, kept in Accounts

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

After a trip, the driver and each rider can rate each other (#75). If one side can see the other's rating before writing theirs, ratings turn into retaliation or courtesy. Ratings feed the averages on profiles and auto-accept's minimum rating, which Accounts already serves through `GET /internal/users` (#143).

## Options considered

- **Ratings visible as soon as they're written:** simple, but invites tit-for-tat.
- **Double-blind (chosen):** a rating stays hidden until both people in the pair have rated, or until a time limit passes.
- **A separate Ratings service:** cleaner on paper, but another service, database and deploy for a small feature whose data (reputation) Accounts already owns.

## Decision

Ratings live in **Accounts**. `TripCompleted` opens a rating window for each driver and picked-up rider pair. Each side can rate once, within **7 days**. A rating stays hidden until the other side has also rated, or **72 hours** after the trip completed, whichever comes first. Only visible ratings count towards the public average and count. Late ratings get `409 rating_closed`.

## Consequences

**Positive**

- No one can see or react to a rating before giving theirs.
- Profiles and auto-accept read ratings from the place that already serves reputation, with no new calls.

**Negative / trade-offs**

- Averages lag behind for up to 72 hours.
- Trips completed before ratings existed have no rating window (no historical backfill).

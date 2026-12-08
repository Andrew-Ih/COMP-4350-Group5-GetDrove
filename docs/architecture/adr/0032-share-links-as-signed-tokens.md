# ADR 0032: Share links are signed tokens, checked against the trip each time

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

An accepted rider can share their trip with someone outside the app (#78): a public page with the trip's status, first names, the car and the pickup. The link must stop working when the trip ends (#81), or when the rider cancels, is removed or is marked a no-show, and it must show nothing private ([contracts D9, D10](../../../contracts/README.md)).

## Options considered

- **A `share_links` table:** a random token per link, with a status column. Easy to revoke one link, but every way a ride can end must also update the links, and a missed update leaves a link working.
- **A signed token, checked against the trip each time (chosen):** the token holds the trip, the booking and an expiry, signed with an HMAC key. When it's opened, Trips checks the signature and then the trip and booking as they are now.
- **A JWT library:** the same idea with more moving parts than three fields need.

## Decision

`POST /api/trips/{id}/share` gives an accepted rider a link whose token is the trip ID, the request ID and an expiry (two hours after the planned arrival, or after departure if there's no plan), signed with HMAC-SHA256 using the `TRIPS_SHARE_SECRET` key. `GET /api/trips/shared/{token}` needs no login: it checks the signature in constant time and the expiry before touching the database, then answers only while the trip is scheduled or in progress **and** the rider is still on it. Anything else is `410` (ended) or `404` (not a real link). The page shows only the fields in the contract's allowlist.

## Consequences

**Positive**

- No table and no extra writes: cancelling, removing, a no-show or completing the trip ends the link automatically.
- A forged or edited link is refused without a database read.

**Negative / trade-offs**

- A single link can't be revoked on its own before its expiry, except by the ride ending; changing the secret ends every link.
- The token is in the URL, so it can appear in server request logs (a known limitation).

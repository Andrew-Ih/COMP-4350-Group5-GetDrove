# ADR 0029: Routing keeps each trip's pickup plan, and fixes it when the trip starts

- **Status:** Accepted
- **Date:** 2026-11-30

## Context

On the trip day (#156, #159) the driver needs the order to pick riders up in, and each rider needs their own pickup time and the arrival time. The order comes from the same detour calculation Routing already does when a request is accepted (#35), and the times come from OSRM's driving durations. Riders join, cancel and get removed until the trip starts, so the plan changes; once the driver has set off, it shouldn't jump around.

## Options considered

- **Trips stores the order and times:** Trips already saves each accepted pickup's position. But working out times needs OSRM, which only Routing talks to, and Trips would have to recompute on every change.
- **Routing keeps the plan and Trips asks for it (chosen):** Routing owns the routes, the detours and OSRM, so it builds the plan, keeps it current from Trips' events, and answers `GET /internal/trips/{id}/pickup-plan`.
- **Recompute on every read:** simplest, but each trip-day page would call OSRM, and the times would keep changing during the trip.

## Decision

Routing keeps a pickup plan per trip (the accepted riders in order, a planned time for each and the planned arrival), stored in Routing's database and worked out again from every accepted stop whenever Trips' events change who's riding (`RequestAccepted`, `RequestCancelled`, `RequestDeclined`, `PaymentFailed`, `TripCancelled`). Recomputing from scratch, rather than patching, means the same events in any order give the same plan, and a late or repeated event can't bring back a rider who left. On `TripStarted` the plan is **fixed** and no longer recomputed. Trips calls the internal endpoint when it builds the trip day; if Routing can't answer, the trip day still shows the passengers in their stored order, with the times left empty.

## Consequences

**Positive**

- One service owns everything about routes and timing; Trips stays free of OSRM.
- Riders see stable times once the trip is under way.
- The trip day never fails because of Routing: the times are optional.

**Negative / trade-offs**

- The plan's times are planned, not live: a driver stuck in traffic isn't reflected (live tracking is a stretch goal, [ADR 0018](0018-live-tracking-as-stretch-goal.md)).
- One more synchronous call on the trip-day page, and the plan must be kept in step with Trips' events.

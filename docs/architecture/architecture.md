# Architecture

> Back to [README](../../README.md) · [Sprint 0](../../sprint0.md) · [Technology stack](tech-stack.md) · [Decision records](adr/README.md)

This page describes the major parts of GetDrove and how they interact, as built for the final release (v1.0.0). The design was decided in Sprint 0 and updated every sprint; [final status](#final-status) says what each part does now. A detailed, editable version of the diagrams is in [`getdrove-architecture.drawio`](getdrove-architecture.drawio) (open it with diagrams.net or the VS Code Draw.io Integration extension).

## Components

```mermaid
flowchart TB
    users(["Riders, drivers & admins"]) --> web

    subgraph client["Browser"]
        web["Web app<br/>Next.js + TypeScript<br/>MapLibre · TanStack Query · Stripe Elements"]
    end

    subgraph vm["Google Cloud VM · Docker Compose"]
        traefik["Traefik<br/>HTTPS · routing"]
        next["Next.js server"]

        subgraph services["Backend services · Python 3.13 + FastAPI"]
            accounts["Accounts<br/>signup · login · JWT · driver approval · profiles · ratings · blocks · reports"]
            trips["Trips<br/>trips · series · requests · seats · auto-accept · trip day · share links"]
            routing["Routing<br/>routes · matching · pickups · detours · pickup plan · walking routes"]
            payments["Payments<br/>quotes · saved cards · holds (hold worker) · capture · earnings"]
            notify["Notifications<br/>bell · email · reminders (scheduler) · chat"]
        end

        subgraph data["PostgreSQL + PostGIS · one schema per service"]
            accountsDb[("accounts")]
            tripsDb[("trips")]
            routingDb[("routing")]
            payDb[("payments")]
            notifyDb[("notifications")]
        end

        redis[["Redis<br/>event streams · detour plan cache"]]
        osrm["OSRM<br/>car + foot"]
        docs[("driver documents<br/>volume")]
    end

    subgraph external["External services"]
        stripe["Stripe (test mode)"]
        brevo["Brevo (email)"]
        tiles["OpenFreeMap (map tiles)"]
        nominatim["Nominatim (address search)"]
    end

    web -->|"HTTPS /api/*"| traefik
    web -.->|map tiles| tiles
    web -.->|card entry| stripe
    traefik --> next
    traefik --> accounts & trips & routing & payments & notify

    trips -->|names · ratings · vehicles · blocks| accounts
    trips -->|routes · matches · pickups · detours · pickup plan| routing
    trips -->|quotes · has a card?| payments
    notify -->|email addresses| accounts
    routing --> osrm
    routing -->|place search| nominatim
    accounts --> docs

    accounts <-->|events| redis
    trips <-->|events| redis
    payments <-->|events| redis
    routing <-->|events · cache| redis
    notify <-->|events| redis

    accounts --> accountsDb
    trips --> tripsDb
    routing --> routingDb
    payments --> payDb
    notify --> notifyDb

    payments --> stripe
    notify --> brevo

    %% Each style sets its own text colour: without it, GitHub's dark theme draws light
    %% text on these light fills, and the labels are barely visible.
    classDef built fill:#e6f4ea,stroke:#2e8b57,stroke-width:2px,color:#1a1a1a
    classDef partial fill:#fff4e0,stroke:#d9822b,stroke-width:2px,color:#1a1a1a
    classDef later fill:#f5f5f5,stroke:#9e9e9e,stroke-dasharray:4 3,color:#444
    class web,traefik,next,accounts,trips,routing,payments,notify,accountsDb,tripsDb,routingDb,payDb,notifyDb,redis,osrm,docs,brevo,tiles,stripe,nominatim built
```

**Key:** green = built. Every component of the core design is built; the stretch goals (for example live driver tracking, [ADR 0018](adr/0018-live-tracking-as-stretch-goal.md)) are not drawn.

| Component | Responsibility |
|---|---|
| **Web app** | Next.js + TypeScript client for riders, drivers and admins. Mobile-first, responsive. Pages stay thin; logic lives in feature modules. Card details are typed into Stripe Elements and go straight to Stripe. |
| **Traefik** | The only public entry point. HTTPS via Let's Encrypt for https://getdrove.duckdns.org; routes `/api/<service>/*` to services and everything else to the Next.js server. No business or auth logic, and no access log (request URLs hold riders' locations). |
| **Accounts** | Signup restricted to `@myumanitoba.ca`, email verification, login, JWT issuing (RS256) and the JWKS endpoint, driver documents (stored on a Docker volume) and vehicle, admin approval, public profiles and reputation (ratings, trips, no-shows, late cancellations), double-blind ratings after a trip, blocks and reports. |
| **Trips** | One-off and recurring trips, seat requests, eligibility rules (including a saved card), manual and automatic acceptance, seat counting that can't oversell, cancellations, a copy of who's an approved driver, hiding blocked users from search and requests, the trip day (start, picked up, no-show, complete) and share links that end with the trip. |
| **Routing** | Computes and stores driving routes (PostGIS), finds trips that pass within walking distance of a rider, suggests pickup points, calculates detours and the pickup order, keeps each trip's pickup plan (order and planned times, frozen when the trip starts), draws walking routes to pickups, looks up typed addresses through Nominatim (one request a second, cached; [ADR 0027](adr/0027-geocoding.md)), and returns rider-safe route geometry (driver's start hidden). Caches detour plans in Redis and forgets a trip's plans when its riders change. Uses OSRM. |
| **Payments** | Distance-based price quotes, saved cards (Stripe customers and SetupIntents), holds on the rider's card after acceptance (placed and released by a background **hold worker**), releasing holds on cancellation, charging the held share when the trip completes or the rider is a no-show, and the drivers' earnings ledger with a weekly settlement (payouts are simulated). Uses Stripe in test mode. |
| **Notifications** | The in-app bell and an email for each request and trip update, the verification email, and ride reminders 30 minutes before departure (a background **reminder scheduler**). The trip group chat for the driver and accepted riders. The browser polls the bell and the chat. Uses Brevo for email in production and Mailpit locally. |
| **PostgreSQL + PostGIS** | One instance; each service has its own schema and database user, so services can't read each other's data. |
| **Redis** | Event streams between services and Routing's detour plan cache. Runs with AOF persistence. |
| **OSRM** | Self-hosted routing engine with car and foot profiles, built from a Winnipeg map extract ([infra/osrm](../../infra/osrm/README.md)). |
| **Nominatim** | OpenStreetMap's public address search, used when a student types an address. Called only by Routing, at most once a second, with our contact in the User-Agent, as its usage policy asks. |

## Communication boundaries

- **Browser to backend:** REST over HTTPS, always through Traefik. One origin, so no CORS in production. The bell and the trip chat are polled while the app is open; there are no WebSockets in the core design. Live driver tracking is a stretch goal ([ADR 0018](adr/0018-live-tracking-as-stretch-goal.md)).
- **Authentication:** Accounts issues short-lived JWTs (15 minutes). **Each service validates tokens itself** using Accounts' public key (JWKS). Traefik does no auth. The web app keeps the access token in memory and gets a new one with a refresh token in an `HttpOnly` cookie, which is swapped on every use ([ADR 0022](adr/0022-login-sessions.md)). Admin pages need the `admin` role in the token.
- **Synchronous calls between services:** REST over the private Docker network to `/internal/…` endpoints, which Traefik never exposes. Used only when the caller needs an answer to carry on (table below). Each call has a timeout. If the other service is down, the caller either answers `503` with a clear code and saves nothing (posting, requesting a seat), or carries on without the optional part (search without a cost).
- **Asynchronous events:** published to **Redis Streams** through a **transactional outbox** (the event is saved in the same database transaction as the change, then relayed). Each consuming service reads with its own consumer group and records every event it handles in `processed_events` in the same transaction as its change, so a repeat delivery changes nothing twice. An event that keeps failing is parked after 5 tries.
- **Data ownership:** a service only reads and writes its own schema. Other services' data is reached only through APIs or events. When a service needs another's data on every request, it keeps its own copy from events instead of calling: Trips' list of approved drivers ([ADR 0023](adr/0023-approved-drivers-read-model.md)).
- **External services:** Stripe (payments), Brevo (email), and OpenFreeMap (map tiles, loaded directly by the browser). Card details go from the browser straight to Stripe and never touch our servers; Payments only keeps Stripe's customer and payment method IDs.

### Calls between services

| Caller → service | Endpoint | Why it can't be an event |
|---|---|---|
| Trips → Routing | `POST /internal/routes`, `/matches`, `/pickup-points`, `/detours` | Posting, search and requesting a seat need the route, the matches, the pickup and the detour to answer the user |
| Trips → Payments | `POST /internal/quotes`, `/internal/quotes/batch` | The cost is shown in search (one batch call per search, #192) and on the request |
| Trips → Payments | `GET /internal/customers/{id}/card` | A rider must have a saved card before asking for a seat (`409 card_required`) |
| Trips → Accounts | `GET /internal/users` | Riders' names, ratings and no-shows for the driver's request list and auto-accept; the driver's name and vehicle for the trip detail and trip day |
| Trips → Accounts | `GET /internal/blocks` | Search and seat requests must leave out anyone the rider blocked or was blocked by (#174); if Accounts can't answer, they fail with 503 rather than guess |
| Trips → Routing | `GET /internal/trips/{id}/pickup-plan` | The trip day shows the pickup order and planned times |
| Notifications → Accounts | `GET /internal/contacts` | Where to send each email. Notifications never stores email addresses. |

### Events

21 events, each published by the service that owns the change. The full table, with each event's consumers and schema, is in the [API documentation](../api/README.md#events). In short:

| Published by | Events | Main consumers |
|---|---|---|
| Accounts | `UserRegistered`, `VerificationEmailRequested`, `DriverApproved`, `DriverRejected`, `UserBlocked` | Notifications (emails, approval decisions), Trips (its approved-driver list) |
| Trips | `TripPosted`, `SeatRequested`, `RequestAccepted`, `RequestDeclined`, `RequestCancelled`, `RequestExpired`, `TripCancelled`, `DriverLateCancellation`, `TripStarted`, `RiderPickedUp`, `RiderNoShow`, `TripCompleted` | Payments (holds, releases, charges), Routing (plan caches, freezing the pickup plan), Accounts (no-show and late-cancellation counts, rating windows), Notifications (the bell, email, reminders, chat membership) |
| Payments | `PaymentHeld`, `PaymentReleased`, `PaymentFailed`, `PaymentCaptured` | Trips (a failed hold frees the seat), Payments' own earnings ledger, Notifications |

Every event's schema is generated into [`contracts/events/`](../../contracts/events) and checked in CI.

## Final status

| Part | Status at v1.0.0 |
|---|---|
| **Web app** | **Built:** signup, verification that logs you in, login; posting one-off and recurring trips; search with the route, pickup and walk on the map; trip detail and requesting a seat; the driver's requests with detours, accept, decline and auto-accept; cancellations; My trips; the bell; driver approval and the admin review; saved cards (add, replace, remove); the trip day for drivers and riders; trip chat; rating after a trip; profiles; report and block; sharing a trip; earnings. Works on phones and laptops. |
| **Traefik** | **Built.** HTTPS, routing, HSTS, and a rate limit on login, signup and resending the verification email (10 a minute per address, #190). |
| **Accounts** | **Built:** signup, verification, login and sessions; driver documents and vehicle, the admin review, the `make_admin` and `remove_admin` commands; public profiles with reputation; double-blind ratings (#167, #168); blocks and reports (#173); the no-show and late-cancellation counts (#170, #134); internal user, contact and block lookups. |
| **Trips** | **Built:** one-off and recurring trips for approved drivers; search; trip detail; seat requests with every eligibility rule, including blocks (#174); accept, decline and auto-accept, which never accepts a rider over the no-show limit (#171); seats that can't be oversold ([ADR 0024](adr/0024-seat-counting.md)); cancellations; the trip day: start, picked up, no-show, complete (#156); share links that end with the trip (#79, #81). |
| **Routing** | **Built:** routes, matching and pickups; detours and the pickup order with a Redis cache; the pickup plan with planned times, kept up to date and frozen when the trip starts (#160, #161); walking routes to pickups (#471); address search through Nominatim; a road-name cache that halved search times under load (#192). |
| **Payments** | **Built:** quotes, one at a time or in a batch for search; saved cards; holds placed by the hold worker and released on decline or cancellation ([ADR 0025](adr/0025-payment-holds.md)); the held share charged when the trip completes (#71) or the rider is a no-show (#155); the earnings ledger, its endpoints and the weekly settlement (#163–#165, payouts simulated). |
| **Notifications** | **Built:** the verification email; the bell and an email for every request, decision, trip and payment update; ride reminders 30 minutes before departure; the trip chat (#60). |
| **OSRM, PostgreSQL, Redis** | **Built.** |
| **Delivery and deployment** | **Built:** every merge to `develop` runs every check, then builds and publishes the eight images to GitHub Container Registry. A release to `main` reuses those images, deploys them and checks the live site ([ADR 0026](adr/0026-releases-reuse-develop-images.md)). A release tag copies them to DockerHub (#189). CodeQL and Trivy scan every pull request ([security](../security/README.md)). |

## Flow built in Sprint 3: a trip day, from start to payout

What happens after a seat is accepted. Every step after the driver's taps is driven by events, so no service waits for another.

```mermaid
%%{init: {'sequence': {'mirrorActors': false}}}%%
sequenceDiagram
    autonumber
    actor Driver
    participant Trips
    participant Routing
    participant Streams as Redis Streams
    participant Payments
    participant Accounts
    participant Notify as Notifications
    actor Rider

    Driver->>Trips: POST /api/trips/{id}/start (from 30 min before departure)
    Note over Trips: Accepted riders become waiting passengers,<br/>pending requests expire, TripStarted in the outbox
    Trips->>Streams: TripStarted (+ RequestExpired for each pending request)
    Streams->>Routing: Freezes the pickup plan
    Streams->>Notify: Riders told the trip has started
    Rider->>Trips: GET /api/trips/{id}/day
    Trips->>Routing: GET /internal/trips/{id}/pickup-plan
    Trips-->>Rider: Pickup order, my pickup time, the arrival time

    Driver->>Trips: POST .../passengers/{request}/picked-up (or /no-show)
    Trips->>Streams: RiderPickedUp (or RiderNoShow)
    par a no-show
        Streams->>Payments: RiderNoShow: charge the held share (100%, ADR 0012)
        Streams->>Accounts: RiderNoShow: the rider's no-show count
    end

    Driver->>Trips: POST /api/trips/{id}/complete (every passenger marked)
    Trips->>Streams: TripCompleted
    par Payments
        Streams->>Payments: Captures each held share in Stripe
        Payments->>Streams: PaymentCaptured
        Streams->>Payments: An earnings entry, paid out by the weekly settlement
    and Accounts
        Streams->>Accounts: Opens the rating window (double-blind for 72 h, closes after 7 days)
    and Notifications
        Streams->>Notify: Closes the chat, tells the riders, the receipt
    end
```

**What if something fails:** Payments or Accounts being down only delays the charge or the rating window; the events wait in Redis. If Routing can't give the pickup plan, the trip day still shows the passengers in their stored order, without planned times. Every action can only happen once: repeating it answers `409` without another event.

## Flow built in Sprint 2: a rider requests a seat, the driver accepts, the card is held

The main flow of Sprint 2. It crosses every service, and it runs end to end on the live site.

```mermaid
%%{init: {'sequence': {'mirrorActors': false}}}%%
sequenceDiagram
    autonumber
    actor Rider
    participant Trips
    participant Payments
    participant Routing
    participant Accounts
    participant Streams as Redis Streams
    participant Notify as Notifications
    participant Stripe
    actor Driver

    Rider->>Trips: POST /api/trips/{id}/requests (home, chosen pickup)
    Trips->>Payments: GET /internal/customers/{rider}/card
    Payments-->>Trips: Has a saved card (else 409 card_required)
    Trips->>Routing: POST /internal/pickup-points, then /internal/detours
    Routing-->>Trips: Pickup, 4 min walk · +3 min detour, 2nd in the pickup order
    Trips->>Payments: POST /internal/quotes (how far the rider rides)
    Payments-->>Trips: $4.20
    Note over Trips: Locks the trip, checks it's still open, saves the request (pending)<br/>and SeatRequested in the outbox, in one transaction
    Trips-->>Rider: 201, request pending
    Trips->>Streams: Outbox relay publishes SeatRequested
    Streams->>Notify: SeatRequested
    Notify->>Accounts: GET /internal/contacts (driver)
    Notify->>Driver: Bell + email: "Priya asked for a seat, adds 3 min"

    Driver->>Trips: POST /api/trips/requests/{id}/accept
    Note over Trips: Locks the trip
    Trips->>Routing: POST /internal/detours (the pickups accepted so far)
    Routing-->>Trips: Where this pickup goes in the order
    Note over Trips: One transaction: take a seat only if one is left<br/>(else 409 seat_taken), place the pickup in order,<br/>request accepted, RequestAccepted in the outbox
    Trips-->>Driver: 200, accepted
    Trips->>Streams: Outbox relay publishes RequestAccepted
    par Payments
        Streams->>Payments: RequestAccepted
        Note over Payments: Saves a scheduled hold: now,<br/>or 24 h before departure if more than 6 days away
        Payments->>Stripe: Hold worker: PaymentIntent on the saved card, manual capture
        Stripe-->>Payments: requires_capture (held)
        Payments->>Streams: PaymentHeld
    and Notifications
        Streams->>Notify: RequestAccepted
        Notify->>Rider: Bell + email: "You're in, pickup at 7:48"
        Note over Notify: Schedules the reminder for 30 min before departure
    and Routing
        Streams->>Routing: RequestAccepted
        Note over Routing: Forgets the trip's cached detour plans
    end
```

**What if something fails:**

- **The card can't be held** (declined, or it needs 3-D Secure the rider isn't there for): Payments publishes `PaymentFailed`. Trips marks the request `payment_failed` and gives the seat back, and Notifications tells the rider and cancels their reminder.
- **Two drivers' clicks, or auto-accept and the driver, race for the last seat:** exactly one wins; the other gets `409 seat_taken` ([ADR 0024](adr/0024-seat-counting.md)).
- **Payments or Routing is down while requesting:** the card check, the pickup, the detour and the price are all needed, so the request is refused with `503` and nothing is saved.
- **Accounts is down while requesting:** Accounts is only asked for the rider's rating, and only when the driver's auto-accept rules have a minimum rating. If it can't answer, the rating counts as unknown: the request is saved as pending for the driver to decide, instead of being auto-accepted or refused.
- **Notifications or Payments is down after accepting:** the events wait in Redis and are handled when it's back; the acceptance itself has already succeeded.
- **The rider or driver cancels, or the driver declines after accepting:** `RequestCancelled`, `RequestDeclined` or `TripCancelled` makes the hold worker cancel the PaymentIntent, and Notifications tells the other person.
- **Auto-accept is on:** Trips accepts the request in the same transaction it's created in, publishes `RequestAccepted` instead of `SeatRequested`, and the driver is told "accepted automatically".

## Flow built in Sprint 1: signing up and verifying an email

```mermaid
%%{init: {'sequence': {'mirrorActors': false}}}%%
sequenceDiagram
    autonumber
    actor Student
    participant Web as Web app
    participant Accounts
    participant Streams as Redis Streams
    participant Notify as Notifications
    participant Email as Brevo (Mailpit locally)

    Student->>Web: Sign up with a @myumanitoba.ca email
    Web->>Accounts: POST /api/accounts/auth/signup
    Note over Accounts: Saves the user and UserRegistered (outbox) in one transaction
    Accounts-->>Web: 201, check your email
    Accounts->>Streams: Outbox relay publishes UserRegistered
    Streams->>Notify: UserRegistered (consumer group "notifications")
    Notify->>Email: Verification email with a 24-hour link
    Email->>Student: "Verify your GetDrove account"
    Student->>Web: Opens the link and presses "Verify my email"
    Web->>Accounts: POST /api/accounts/auth/verify
    Accounts-->>Web: Verified and logged in: access token (body) + refresh cookie
```

The page only verifies when the student presses the button, never on load: UofM email is scanned by Microsoft 365, which opens every link first and would otherwise use it up (#511). Verifying logs the student in (ADR 0028), so there's no separate log-in step.

If Notifications is down, `UserRegistered` waits in the stream and the email goes out when it's back. Asking for a new link publishes `VerificationEmailRequested`, which takes the same path.

## Flow built in Sprint 1: a driver posts a trip and a rider finds it

Riders only see trips whose real driving route passes within walking distance, and they never see where the driver starts. Since Sprint 2, posting first checks Trips' own list of approved drivers (`403 driver_not_approved` otherwise), and a recurring series posts one trip per chosen weekday the same way.

```mermaid
%%{init: {'sequence': {'mirrorActors': false}}}%%
sequenceDiagram
    autonumber
    actor Driver
    actor Rider
    participant Trips
    participant Routing
    participant OSRM
    participant Payments

    Driver->>Trips: POST /api/trips (area, to campus, departure, seats)
    Trips->>Routing: POST /internal/routes
    Routing->>OSRM: Driving route (car)
    Routing->>Routing: Store the route + points every 100 m (PostGIS)
    Routing-->>Trips: Distance and duration
    Note over Trips: Saves the trip and TripPosted (outbox) in one transaction
    Trips-->>Driver: 201, trip with estimated arrival

    Rider->>Trips: GET /api/trips/search (location, direction, time)
    Note over Trips: Candidates: same direction, in the time window, free seats, not the rider's own
    Trips->>Routing: POST /internal/matches (rider, candidate trip IDs)
    Routing->>Routing: Route points within 800 m in a straight line
    Routing->>OSRM: Walking times to those points (foot)
    Routing-->>Trips: Trips within a 10-minute walk, each with a pickup point
    Trips->>Payments: POST /internal/quotes (how far the rider rides)
    Payments-->>Trips: e.g. $4.20, "9.3 km at $0.45/km"
    Trips-->>Rider: Matching trips, soonest first, driver's end hidden
```

If Routing or OSRM is down, posting returns 503 and nothing is saved, and search returns 503. If Payments is down, search still shows the trips, without a cost. The rider's location is used for matching only, never stored or logged.

## Deployment

Everything runs as Docker containers on one **Google Cloud Compute Engine VM** (e2-standard-2, Ubuntu 24.04, Toronto region), started with Docker Compose. The same Compose setup runs the whole system locally with one command.

```mermaid
flowchart LR
    pr["Pull request"] -->|"CI: every check, both jobs required"| develop
    develop -->|"Delivery: checks again, then builds 8 images"| ghcr[("GitHub Container Registry<br/>tagged with the commit")]
    develop -->|"release PR (merge commit)"| main
    main -->|"Deploy: tags develop's images for this commit"| ghcr
    main -->|"tag vX.Y.Z: Release images"| hub[("DockerHub<br/>getdrove-*:X.Y.Z, latest")]
    ghcr -->|"SSH: pull, restart what changed"| vm["Live VM<br/>getdrove.duckdns.org"]
    vm -->|"/health, OSRM route, Playwright smoke test"| ok{"Passed?"}
    ok -->|no| discord["Discord alert"]
```

- **Continuous delivery on `develop`:** every merged pull request runs every check again and publishes the eight images to GitHub Container Registry, tagged with the commit SHA. The live site doesn't change.
- **Continuous deployment from `main`:** a release reuses the images built and tested for that `develop` commit instead of building again ([ADR 0026](adr/0026-releases-reuse-develop-images.md)), deploys them over SSH, and checks the live site. A failure posts to Discord. Rolling back is running Deploy with an earlier commit's SHA.
- **Published images:** pushing a release tag copies the same eight images to DockerHub, as the version and `latest` ([deployment](../deployment/deployment.md#release-images-on-dockerhub)).

See [ADR 0016](adr/0016-google-cloud-hosting-and-deploy-from-main.md), [deployment](../deployment/deployment.md) and the [server setup guide](../deployment/server-setup.md).

## How the design supports our non-functional expectations

- **Routing is isolated** because it's the most expensive service. It was load-tested and profiled on its own: routes are computed once when a trip is posted, detour plans are cached in Redis and road names in memory, and with 50 users the load test met every target ([load test](../performance/load-test-sprint3.md), [profiling](../performance/profiling-search.md)). After the search fix, Routing's single worker is the next limit.
- **Notifications is decoupled through events**, so trips keep running if it's down; events wait in Redis and are delivered once it recovers.
- **Payments is decoupled from accepting.** The driver's accept never waits for Stripe: the hold is placed by the hold worker from the event, and retried if Stripe is briefly down. A hold that can't be placed frees the seat through `PaymentFailed`.
- **Seats can't be oversold**, even with many accepts at once, because taking a seat is one guarded database update ([ADR 0024](adr/0024-seat-counting.md)), tested with 20 concurrent accepts on real PostgreSQL.
- **One schema per service** keeps data ownership clear and stops services depending on each other's internals.
- **The outbox and idempotent consumers** mean no event is lost or applied twice.

See [non-functional expectations](../product/non-functional.md).

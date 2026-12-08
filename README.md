# GetDrove

[![Delivery](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/workflows/delivery.yml/badge.svg?branch=develop)](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/workflows/delivery.yml) [![Deploy](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/actions/workflows/deploy.yml)

**GetDrove gives UofM students a seat that's actually theirs.**

GetDrove is a carpooling platform for University of Manitoba students commuting to the Fort Garry campus. Drivers post their commute, the system works out their real driving route and shows the trip to students along it, and drivers see how many extra minutes each rider would add before accepting. Riders get a confirmed seat, a private pickup point, a pickup time and ETA, and a fair share of the cost based on how far they rode. Every user is a verified UofM student.

> **Final release (Sprint 3):** see [sprint3.md](sprint3.md) for the finished product, evaluator accounts and a tour. Live site: https://getdrove.duckdns.org

## Core features

Each feature links to its GitHub issue, which contains its user stories and acceptance criteria. Full descriptions and stretch goals: [Core features](docs/product/core-features.md).

| Feature | Summary |
|---|---|
| [Accounts and verification](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/1) | UofM-email signup; drivers upload licence and insurance and are approved before posting |
| [Trip posting](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/13) | One-off or recurring weekday trips with departure time, route, and seats |
| [Route matching](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/21) | Riders only see trips whose real driving route passes near them; private pickup points |
| [Requests and acceptance](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/33) | Seat requests with the detour cost shown to the driver, auto-accept rules, no overselling |
| [Trip execution](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/51) | Reminders, trip status updates, pickup and no-show tracking, trip group chat |
| [Cost splitting and payment](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/65) | Distance-based cost shares, payment held on acceptance and charged after the trip |
| [Ratings and safety](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/74) | Mutual ratings, no-show tracking, report and block, trip sharing links |

[Project board](https://github.com/users/Andrew-Ih/projects/3) · [User stories](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues?q=label%3Auser-story) · [Development tasks](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues?q=label%3Atask) · [Stretch goals](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues?q=label%3Astretch)

## Team: Code Bros

| Name | GitHub | Team role |
|---|---|---|
| Chimdindu Iwuchukwu (Chimdi) | [@chimd111](https://github.com/chimd111) | Project Coordinator |
| Andrew Iheanacho | [@Andrew-Ih](https://github.com/Andrew-Ih) | GitHub Manager |
| Daniel Nwogo | [@nigerianpickle](https://github.com/nigerianpickle) | Documentation Lead |
| Farouk Amusat (Fola) | [@Folariin](https://github.com/Folariin) | Task Leader |
| Kelvin Enobie | [@KelzIv](https://github.com/KelzIv) | Quality Checker |
| Rayan Kashif | [@RayanKashif69](https://github.com/RayanKashif69) | Technical Lead |

Everyone is a developer; these roles are additional responsibilities. See the [working agreement](docs/process/working-agreement.md).

## Documentation

**Product**

- [Product vision and customer context](docs/product/vision.md)
- [Core features and stretch goals](docs/product/core-features.md)
- [Non-functional expectations](docs/product/non-functional.md)

**Architecture**

- [Technology stack](docs/architecture/tech-stack.md)
- [Architecture](docs/architecture/architecture.md)
- [Location privacy](docs/architecture/location-privacy.md) (where riders' and drivers' locations go, and the tests that prove it)
- [Architecture Decision Records](docs/architecture/adr/README.md)
- [API documentation](docs/api/README.md) (Swagger UI for each service, endpoints and events)
- [API contracts](contracts/README.md)
- [Monorepo structure](docs/architecture/monorepo.md)

**Testing, performance and security**

- [Testing strategy](docs/testing/testing-strategy.md) (coverage and gaps)
- [Regression testing](docs/testing/regression.md)
- [Edge case sweep](docs/testing/edge-case-sweep.md)
- [Load test](docs/performance/load-test-sprint3.md) and [profiling trip search](docs/performance/profiling-search.md)
- [Security scanning](docs/security/README.md)

**Deployment**

- [Local setup guide](docs/deployment/local-setup.md)
- [Server setup](docs/deployment/server-setup.md)
- [Deployment](docs/deployment/deployment.md)
- [Local Docker setup](docs/deployment/docker-setup.md)

**Team process**

- [Working agreement](docs/process/working-agreement.md)
- [Communication protocol](docs/process/communication.md)
- [Planning practices](docs/process/planning.md)
- [Git workflow](docs/process/git-workflow.md)
- [Coding standards](docs/process/coding-standards.md)
- [Code review practices](docs/process/code-review.md)

## Sprints

- [Sprint 0: Planning and setup](sprint0.md)
- [Sprint 1: The first working slice](sprint1.md)
- [Sprint 2: The core loop](sprint2.md)
- [Sprint 3: The finished product](sprint3.md)

The original [implementation plan](docs/archive/implementation-plan.md) from Sprint 0 is archived.

Retros: [Sprint 1](docs/retros/sprint1.md) · [Sprint 2](docs/retros/sprint2.md) · [Sprint 3](docs/retros/sprint3.md) · [Feedback close-out](docs/retros/feedback.md)

## Getting started

New to the project? Follow the [Local setup guide](docs/deployment/local-setup.md): it goes from installing the tools to running the whole app, on macOS or Windows. The commands below are the short version.

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) installed. It installs Python 3.13 for you.

```bash
uv sync                 # install every library and service, plus dev tools, into .venv
uv run pytest           # run all tests
uv run mypy             # type-check every package (strict)
uv run ruff check .     # lint
uv run ruff format .    # format
bash scripts/check.sh   # everything CI checks, in one go
```

Run one service (each has its own port, from 8001 for Accounts to 8005 for Notifications):

```bash
uv run --package trips uvicorn trips.infrastructure.main:app --reload --port 8002
```

Then open http://localhost:8002/health or the API docs at http://localhost:8002/docs. Each service's README lists its port and how to check its architecture rules. For how the repo is laid out and how to work in it, see [Monorepo structure](docs/architecture/monorepo.md).

### Frontend

You need Node 24. From `web/`:

```bash
npm install     # first time, and after package.json changes
npm run dev     # http://localhost:3000, talks to the APIs from Docker Compose
npm run check   # API types, lint, types and tests
```

See [web/README.md](web/README.md) for the folder layout and how to call the backend.

### Run the whole system with Docker

With [Docker Desktop](https://www.docker.com/products/docker-desktop/) running, from the repo root:

```bash
docker compose up --build
```

This starts PostgreSQL + PostGIS, Redis, Mailpit, the Traefik gateway, OSRM (the routing engine), all five services and the web app. The first build downloads the Winnipeg map for OSRM and takes a few minutes; later builds are cached. The web app is at http://localhost, APIs are at http://localhost/api/<service>/ (for example http://localhost/api/trips/docs), caught emails at http://localhost:8025, and the gateway dashboard at http://localhost:8080. See [infra/README.md](infra/README.md) for commands and common problems, and [Local Docker setup](docs/deployment/docker-setup.md) for how it all works.

To fill it with demo riders, drivers and trips, see [Demo seed data](infra/seed/README.md).

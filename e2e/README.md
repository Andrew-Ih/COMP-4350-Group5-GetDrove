# Browser tests

Two kinds: **flow tests** (`*.flow.ts`) on every pull request against the app in mock mode, and **smoke tests** (`*.smoke.ts`) against the live site after a deploy.

## Flow tests (#435)

The main flows clicked through in Chromium, against the web app built with the mock API (`web/src/shared/mocks`), so no services, Stripe or seed are needed. CI runs them in the `Browser flows (mock mode)` job; a failure keeps the trace and screenshots as the `browser-flows-report` artifact.

- `request-a-seat.flow.ts`: a rider asks for a seat on Priya's trip until she accepts (about 20 s in mock mode), sees "You're in" with the car and the notification in the bell, and the map draws the route; a rider asking on Jordan's trip without a card is sent to add one.
- `accept-a-request.flow.ts`: a driver accepts a request for the last seat on the demo trip.
- `flows.ts`: logging in and the search they share.

```bash
cd web && npm ci && cd ..
bash e2e/build-mock-app.sh          # builds web/ with NEXT_PUBLIC_API_MOCKING=enabled
cd e2e && npm ci && npx playwright install chromium
npm run flows                       # starts the built app on port 3100, then runs them
```

`FLOWS_BASE_URL=http://localhost:3000 npm run flows` runs them against an app you started yourself, e.g. `npm run dev:mock`. The mocks keep their state in the page, so each test logs in fresh and stays on one page load once it changes something.

## Smoke tests

Playwright tests that click through the running app like a student would (#177). The Deploy
workflow runs them against the live site after every deploy; if they fail, the run goes red
and Discord is told (see [deployment.md](../docs/deployment/deployment.md#4-did-the-deploy-work)).

- `search.smoke.ts`: a demo rider logs in and searches for a ride to campus, at 8 AM Winnipeg time (UTC-5 all year) on the next weekday (`winnipeg-time.ts`).
- `winnipeg-time.test.ts`: checks that time without a browser (`npm test`, also run in CI).

They need the demo accounts (`infra/seed/`) on the site they run against.

## Run them

```bash
cd e2e
npm ci
npx playwright install chromium
SMOKE_PASSWORD='<demo password>' npm run smoke                                   # the live site
SMOKE_BASE_URL=http://localhost SMOKE_PASSWORD='<seed password>' npm run smoke   # the local stack
npm test                                                                         # the helpers, no browser
```

PowerShell: `$env:SMOKE_PASSWORD = "<demo password>"; npm run smoke`.

| Variable | Default |
|---|---|
| `SMOKE_BASE_URL` | `https://getdrove.duckdns.org` |
| `SMOKE_EMAIL` | `getdrove.demo.priya@myumanitoba.ca` |
| `SMOKE_PASSWORD` | none: required |

A failed run keeps a screenshot and trace in `test-results/`; `npx playwright show-report` opens them.

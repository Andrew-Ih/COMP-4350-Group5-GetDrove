# Edge case sweep: per-endpoint checklist (#193)

Written by `scripts/edge_case_sweep.py --markdown`; how to run it and what each case means is in [edge-case-sweep.md](edge-case-sweep.md). ✅ every case passed, ❌ a case failed (the reason follows), ⏳ the endpoint answers 501 until its issue is done.

| Endpoint | Cases | Result |
|---|---|---|
| `DELETE /api/accounts/blocks/{user_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id | ✅ pass |
| `DELETE /api/payments/methods/{payment_method_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, unknown id | ✅ pass |
| `GET /api/accounts/admin/drivers` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, a rider, not an admin | ✅ pass |
| `GET /api/accounts/admin/drivers/{user_id}/documents/{kind}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, kind isn't a document kind, unknown id, someone else's licence, not an admin | ✅ pass |
| `GET /api/accounts/blocks` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/docs` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/accounts/internal/…` | not reachable from outside, not reachable from outside (double slash), not reachable from outside (dot segment), not reachable from outside (percent-encoded), not reachable from outside (upper case) | ✅ pass |
| `GET /api/accounts/me` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/me/driver` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/me/driver/documents/{kind}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, kind isn't a document kind, unknown id | ✅ pass |
| `GET /api/accounts/openapi.json` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/accounts/ratings/pending` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/redoc` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/accounts/users/{user_id}/profile` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/notifications/` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/notifications/docs` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/notifications/internal/…` | not reachable from outside, not reachable from outside (double slash), not reachable from outside (dot segment), not reachable from outside (percent-encoded), not reachable from outside (upper case) | ✅ pass |
| `GET /api/notifications/openapi.json` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/notifications/redoc` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/notifications/trips/{trip_id}/messages` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, someone not on the trip | ✅ pass |
| `GET /api/payments/docs` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/payments/earnings` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/payments/earnings/trips` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/payments/internal/…` | not reachable from outside, not reachable from outside (double slash), not reachable from outside (dot segment), not reachable from outside (percent-encoded), not reachable from outside (upper case) | ✅ pass |
| `GET /api/payments/methods` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/payments/openapi.json` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/payments/redoc` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/routing/docs` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/routing/internal/…` | not reachable from outside, not reachable from outside (double slash), not reachable from outside (dot segment), not reachable from outside (percent-encoded), not reachable from outside (upper case) | ✅ pass |
| `GET /api/routing/openapi.json` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/routing/redoc` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/routing/trips/{trip_id}/geometry` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/auto-accept` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/docs` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/trips/internal/…` | not reachable from outside, not reachable from outside (double slash), not reachable from outside (dot segment), not reachable from outside (percent-encoded), not reachable from outside (upper case) | ✅ pass |
| `GET /api/trips/mine` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/openapi.json` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/trips/redoc` | served on purpose (docs/api/README.md) | ✅ pass |
| `GET /api/trips/requests/mine` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/requests/{request_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/search` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, latitude isn't a number, time isn't a time, missing direction | ✅ pass |
| `GET /api/trips/shared/{token}` | unknown id | ⏳ not built yet (#79); its other checks pass |
| `GET /api/trips/{trip_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/{trip_id}/day` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, another driver's trip | ✅ pass |
| `GET /api/trips/{trip_id}/requests` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, another driver's trip | ✅ pass |
| `POST /api/accounts/admin/drivers/{user_id}/approve` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id, a rider, not an admin | ✅ pass |
| `POST /api/accounts/admin/drivers/{user_id}/reject` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/auth/login` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, wrong password, unknown email (same answer as a wrong password) | ✅ pass |
| `POST /api/accounts/auth/refresh` | made-up refresh cookie | ✅ pass |
| `POST /api/accounts/auth/resend-verification` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/auth/signup` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, not a UofM email, password too short, already registered | ✅ pass |
| `POST /api/accounts/auth/verify` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, made-up token | ✅ pass |
| `POST /api/accounts/ratings` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, 9 stars, a trip you weren't on | ✅ pass |
| `POST /api/accounts/reports` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, reporting yourself | ✅ pass |
| `POST /api/notifications/read-all` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `POST /api/notifications/trips/{trip_id}/messages` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, someone not on the trip | ✅ pass |
| `POST /api/notifications/{notification_id}/read` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, notification_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/payments/setup-intent` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `POST /api/routing/places` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, an empty search, a 5,000-character search | ✅ pass |
| `POST /api/routing/walk` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, a walk from Toronto, latitude out of range | ✅ pass |
| `POST /api/trips/` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, a driver who isn't approved, 0 seats, 7 seats, departure in the past, no timezone on the departure, a place outside Winnipeg, latitude out of range, unknown direction | ✅ pass |
| `POST /api/trips/requests/{request_id}/accept` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/requests/{request_id}/cancel` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/requests/{request_id}/decline` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/series` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/trips/series/{series_id}/cancel` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, series_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/cancel` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, another driver's trip, cancel (set-up), cancelling twice | ✅ pass |
| `POST /api/trips/{trip_id}/complete` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, another driver's trip, completing a trip that hasn't started | ✅ pass |
| `POST /api/trips/{trip_id}/passengers/{request_id}/no-show` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/passengers/{request_id}/picked-up` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, request_id isn't a UUID, unknown id, before the trip starts | ✅ pass |
| `POST /api/trips/{trip_id}/requests` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, asking for a seat on your own trip, asking for a seat on a cancelled trip | ✅ pass |
| `POST /api/trips/{trip_id}/share` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ⏳ not built yet (#79); its other checks pass |
| `POST /api/trips/{trip_id}/start` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, another driver's trip, starting a trip a week early | ✅ pass |
| `PUT /api/accounts/blocks/{user_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id, blocking yourself | ✅ pass |
| `PUT /api/accounts/me/driver/documents` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, JSON instead of a form, an .exe instead of a PDF or image | ✅ pass |
| `PUT /api/accounts/me/driver/vehicle` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB, blank car and a nonsense plate | ✅ pass |
| `PUT /api/trips/auto-accept` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |

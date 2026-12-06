# Edge case sweep: per-endpoint checklist (#193)

Written by `scripts/edge_case_sweep.py --markdown`; how to run it and what each case means is in [edge-case-sweep.md](edge-case-sweep.md). ✅ every case passed, ❌ a case failed (the reason follows), ⏳ the endpoint answers 501 until its issue is done.

| Endpoint | Cases | Result |
|---|---|---|
| `DELETE /api/accounts/blocks/{user_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id | ⏳ not built yet (#173); its other checks pass |
| `DELETE /api/payments/methods/{payment_method_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, unknown id | ✅ pass |
| `GET /api/accounts/admin/drivers` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/admin/drivers/{user_id}/documents/{kind}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, kind isn't a document kind, unknown id | ✅ pass |
| `GET /api/accounts/blocks` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/docs` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/accounts/internal/…` | blocked at the gateway, blocked at the gateway (double slash), blocked at the gateway (dot segment), blocked at the gateway (percent-encoded), blocked at the gateway (upper case) | ✅ pass |
| `GET /api/accounts/me` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/me/driver` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/me/driver/documents/{kind}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, kind isn't a document kind, unknown id | ✅ pass |
| `GET /api/accounts/openapi.json` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/accounts/ratings/pending` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/accounts/redoc` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/accounts/users/{user_id}/profile` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/notifications/` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/notifications/docs` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/notifications/internal/…` | blocked at the gateway, blocked at the gateway (double slash), blocked at the gateway (dot segment), blocked at the gateway (percent-encoded), blocked at the gateway (upper case) | ✅ pass |
| `GET /api/notifications/openapi.json` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/notifications/redoc` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/notifications/trips/{trip_id}/messages` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/payments/docs` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/payments/earnings` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/payments/earnings/trips` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/payments/internal/…` | blocked at the gateway, blocked at the gateway (double slash), blocked at the gateway (dot segment), blocked at the gateway (percent-encoded), blocked at the gateway (upper case) | ✅ pass |
| `GET /api/payments/methods` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/payments/openapi.json` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/payments/redoc` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/routing/docs` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/routing/internal/…` | blocked at the gateway, blocked at the gateway (double slash), blocked at the gateway (dot segment), blocked at the gateway (percent-encoded), blocked at the gateway (upper case) | ✅ pass |
| `GET /api/routing/openapi.json` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/routing/redoc` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/routing/trips/{trip_id}/geometry` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/auto-accept` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/docs` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/trips/internal/…` | blocked at the gateway, blocked at the gateway (double slash), blocked at the gateway (dot segment), blocked at the gateway (percent-encoded), blocked at the gateway (upper case) | ✅ pass |
| `GET /api/trips/mine` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/openapi.json` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/trips/redoc` | API docs (internal routes listed) not served publicly | ❌ API docs (internal routes listed) not served publicly: served: 200 |
| `GET /api/trips/requests/mine` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/requests/{request_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/search` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `GET /api/trips/shared/{token}` | unknown id | ⏳ not built yet (#79); its other checks pass |
| `GET /api/trips/{trip_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/{trip_id}/day` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `GET /api/trips/{trip_id}/requests` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/accounts/admin/drivers/{user_id}/approve` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/accounts/admin/drivers/{user_id}/reject` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/auth/login` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/auth/resend-verification` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/auth/signup` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/auth/verify` | body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/ratings` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/accounts/reports` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/notifications/read-all` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `POST /api/notifications/trips/{trip_id}/messages` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/notifications/{notification_id}/read` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, notification_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/payments/setup-intent` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature | ✅ pass |
| `POST /api/routing/places` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/routing/walk` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/trips/` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/trips/requests/{request_id}/accept` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/requests/{request_id}/cancel` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/requests/{request_id}/decline` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/series` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/trips/series/{series_id}/cancel` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, series_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/cancel` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/complete` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/passengers/{request_id}/no-show` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/passengers/{request_id}/picked-up` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, request_id isn't a UUID, unknown id | ✅ pass |
| `POST /api/trips/{trip_id}/requests` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `POST /api/trips/{trip_id}/share` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ⏳ not built yet (#79); its other checks pass |
| `POST /api/trips/{trip_id}/start` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, trip_id isn't a UUID, unknown id | ✅ pass |
| `PUT /api/accounts/blocks/{user_id}` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, user_id isn't a UUID, unknown id | ⏳ not built yet (#173); its other checks pass |
| `PUT /api/accounts/me/driver/documents` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, JSON instead of a form | ✅ pass |
| `PUT /api/accounts/me/driver/vehicle` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |
| `PUT /api/trips/auto-accept` | no token, garbage token, tampered signature, alg none, another user's ID under the same signature, a later expiry under the same signature, body isn't JSON, body is a list, body is a string, empty object, body is 2 MB | ✅ pass |

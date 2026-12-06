"""The hand-written cases of the edge case sweep (#193): wrong user, wrong state, bad input
that's valid JSON. The generic cases (tokens, IDs, broken bodies) are in edge_case_sweep.py."""

from __future__ import annotations

from typing import Any

from edge_case_sweep import Sweep, check, state_case


@state_case
def auth_inputs(s: Sweep) -> None:
    signup = "POST /api/accounts/auth/signup"
    for case, body, expected in [
        (
            "not a UofM email",
            {
                "email": "x@gmail.com",
                "password": "long enough pw",
                "firstName": "A",
                "lastName": "B",
            },
            {422},
        ),
        (
            "password too short",
            {
                "email": "x.sweep@myumanitoba.ca",
                "password": "short",
                "firstName": "A",
                "lastName": "B",
            },
            {422},
        ),
        (
            "already registered",
            {
                "email": "getdrove.sweep.noah@myumanitoba.ca",
                "password": "long enough pw",
                "firstName": "A",
                "lastName": "B",
            },
            {409, 201},
        ),
    ]:
        response = s.send("post", "/api/accounts/auth/signup", json=body)
        s.report.add(signup, case, check(response, expected))
    login = "POST /api/accounts/auth/login"
    response = s.send(
        "post",
        "/api/accounts/auth/login",
        json={"email": "getdrove.sweep.noah@myumanitoba.ca", "password": "wrong password!"},
    )
    s.report.add(login, "wrong password", check(response, {401}))
    response = s.send(
        "post",
        "/api/accounts/auth/login",
        json={"email": "nobody.here@myumanitoba.ca", "password": "wrong password!"},
    )
    s.report.add(login, "unknown email (same answer as a wrong password)", check(response, {401}))
    response = s.send("post", "/api/accounts/auth/verify", json={"token": "not-a-real-token"})
    s.report.add("POST /api/accounts/auth/verify", "made-up token", check(response, {400, 410}))
    response = s.send("post", "/api/accounts/auth/refresh", cookies={"refresh_token": "nope"})
    s.report.add(
        "POST /api/accounts/auth/refresh", "made-up refresh cookie", check(response, {401})
    )


@state_case
def admin_only(s: Sweep) -> None:
    for method, path in [
        ("get", "/api/accounts/admin/drivers"),
        ("post", f"/api/accounts/admin/drivers/{s.user_id('sam')}/approve"),
    ]:
        response = s.send(method, path, headers=s.auth("noah"))
        s.report.add(
            f"{method.upper()} {path.replace(s.user_id('sam'), '{user_id}')}",
            "a rider, not an admin",
            check(response, {403}),
        )


@state_case
def pending_driver_cant_post(s: Sweep) -> None:
    response = s.send("post", "/api/trips/", headers=s.auth("sam"), json=_trip_body())
    s.report.add("POST /api/trips/", "a driver who isn't approved", check(response, {403}))


@state_case
def trip_inputs(s: Sweep) -> None:
    changes: list[tuple[str, dict[str, Any]]] = [
        ("0 seats", {"seatsTotal": 0}),
        ("7 seats", {"seatsTotal": 7}),
        ("departure in the past", {"departureAt": "2020-01-06T13:00:00Z"}),
        ("no timezone on the departure", {"departureAt": "2030-01-07T08:00:00"}),
        ("a place outside Winnipeg", {"place": {"label": "Toronto", "lat": 43.65, "lng": -79.38}}),
        ("latitude out of range", {"place": {"label": "x", "lat": 123.0, "lng": -97.1}}),
        ("unknown direction", {"direction": "sideways"}),
    ]
    for case, change in changes:
        response = s.send(
            "post", "/api/trips/", headers=s.auth("maya"), json={**_trip_body(), **change}
        )
        s.report.add("POST /api/trips/", case, check(response, {422}))
    for case, query in [
        (
            "latitude isn't a number",
            {
                "lat": "abc",
                "lng": "-97.1",
                "direction": "to_campus",
                "time": "2030-01-07T08:00:00Z",
            },
        ),
        (
            "time isn't a time",
            {"lat": "49.8", "lng": "-97.1", "direction": "to_campus", "time": "tomorrow"},
        ),
        ("missing direction", {"lat": "49.8", "lng": "-97.1", "time": "2030-01-07T08:00:00Z"}),
    ]:
        response = s.send("get", "/api/trips/search", headers=s.auth("noah"), params=query)
        s.report.add("GET /api/trips/search", case, check(response, {422}))


@state_case
def someone_elses_trip(s: Sweep) -> None:
    response = s.send("post", "/api/trips/", headers=s.auth("maya"), json=_trip_body())
    if response.status_code != 201:
        s.report.add("POST /api/trips/", "set-up: Maya posts a trip", check(response, {201}))
        return
    trip = response.json()["id"]
    for method, path, expected in [
        ("post", f"/api/trips/{trip}/cancel", {403}),
        ("post", f"/api/trips/{trip}/start", {403}),
        ("post", f"/api/trips/{trip}/complete", {403}),
        ("get", f"/api/trips/{trip}/requests", {403}),
        ("get", f"/api/trips/{trip}/day", {403}),
    ]:
        response = s.send(method, path, headers=s.auth("tomas"))
        s.report.add(
            f"{method.upper()} {path.replace(trip, '{trip_id}')}",
            "another driver's trip",
            check(response, expected),
        )
    response = s.send("post", f"/api/trips/{trip}/requests", headers=s.auth("maya"), json=SEAT)
    s.report.add(
        "POST /api/trips/{trip_id}/requests",
        "asking for a seat on your own trip",
        check(response, {403, 409, 422}),
    )
    response = s.send("get", f"/api/notifications/trips/{trip}/messages", headers=s.auth("owen"))
    s.report.add(
        "GET /api/notifications/trips/{trip_id}/messages",
        "someone not on the trip",
        check(response, {403, 404}),
    )
    response = s.send(
        "post",
        f"/api/notifications/trips/{trip}/messages",
        headers=s.auth("owen"),
        json={"body": "hi"},
    )
    s.report.add(
        "POST /api/notifications/trips/{trip_id}/messages",
        "someone not on the trip",
        check(response, {403, 404}),
    )
    s.send("post", f"/api/trips/{trip}/cancel", headers=s.auth("maya"))


@state_case
def trip_lifecycle(s: Sweep) -> None:
    """Posts a trip a week ahead, then tries it in the wrong order, then cancels it."""
    response = s.send("post", "/api/trips/", headers=s.auth("liam"), json=_trip_body())
    if response.status_code != 201:
        s.report.add("POST /api/trips/", "set-up: Liam posts a trip", check(response, {201}))
        return
    trip = response.json()["id"]
    for method, path, case in [
        ("post", f"/api/trips/{trip}/complete", "completing a trip that hasn't started"),
        ("post", f"/api/trips/{trip}/start", "starting a trip a week early"),
    ]:
        response = s.send(method, path, headers=s.auth("liam"))
        s.report.add(
            f"{method.upper()} {path.replace(trip, '{trip_id}')}", case, check(response, {409})
        )
    request = "00000000-0000-4000-8000-000000000000"
    response = s.send(
        "post", f"/api/trips/{trip}/passengers/{request}/picked-up", headers=s.auth("liam")
    )
    s.report.add(
        "POST /api/trips/{trip_id}/passengers/{request_id}/picked-up",
        "before the trip starts",
        check(response, {404, 409}),
    )
    response = s.send("post", f"/api/trips/{trip}/cancel", headers=s.auth("liam"))
    s.report.add("POST /api/trips/{trip_id}/cancel", "cancel (set-up)", check(response, {200}))
    response = s.send("post", f"/api/trips/{trip}/cancel", headers=s.auth("liam"))
    s.report.add("POST /api/trips/{trip_id}/cancel", "cancelling twice", check(response, {409}))
    response = s.send("post", f"/api/trips/{trip}/requests", headers=s.auth("noah"), json=SEAT)
    s.report.add(
        "POST /api/trips/{trip_id}/requests",
        "asking for a seat on a cancelled trip",
        check(response, {409, 422}),
    )


@state_case
def blocks_and_reports(s: Sweep) -> None:
    me = s.user_id("noah")
    response = s.send("put", f"/api/accounts/blocks/{me}", headers=s.auth("noah"))
    s.report.add(
        "PUT /api/accounts/blocks/{user_id}", "blocking yourself", check(response, {404, 409, 422})
    )
    response = s.send(
        "post",
        "/api/accounts/reports",
        headers=s.auth("noah"),
        json={"userId": me, "reason": "other", "details": "x"},
    )
    s.report.add(
        "POST /api/accounts/reports", "reporting yourself", check(response, {404, 409, 422})
    )
    response = s.send(
        "post",
        "/api/accounts/ratings",
        headers=s.auth("noah"),
        json={
            "tripId": "00000000-0000-4000-8000-000000000000",
            "rateeId": s.user_id("maya"),
            "stars": 9,
        },
    )
    s.report.add("POST /api/accounts/ratings", "9 stars", check(response, {422}))
    response = s.send(
        "post",
        "/api/accounts/ratings",
        headers=s.auth("noah"),
        json={
            "tripId": "00000000-0000-4000-8000-000000000000",
            "rateeId": s.user_id("maya"),
            "stars": 5,
        },
    )
    s.report.add(
        "POST /api/accounts/ratings", "a trip you weren't on", check(response, {403, 404, 409})
    )


@state_case
def driver_inputs(s: Sweep) -> None:
    response = s.send(
        "put",
        "/api/accounts/me/driver/vehicle",
        headers=s.auth("noah"),
        json={
            "make": "",
            "model": "",
            "colour": "",
            "plate": "!!!!!!!!!!!!!!!!!!!!!!!!",
            "seats": 0,
        },
    )
    s.report.add(
        "PUT /api/accounts/me/driver/vehicle",
        "blank car and a nonsense plate",
        check(response, {422}),
    )
    files = {"licence": ("x.exe", b"MZ\x90\x00 not a pdf", "application/octet-stream")}
    response = s.send(
        "put", "/api/accounts/me/driver/documents", headers=s.auth("noah"), files=files
    )
    s.report.add(
        "PUT /api/accounts/me/driver/documents",
        "an .exe instead of a PDF or image",
        check(response, {409, 422}),
    )
    response = s.send(
        "get",
        f"/api/accounts/admin/drivers/{s.user_id('sam')}/documents/licence",
        headers=s.auth("noah"),
    )
    s.report.add(
        "GET /api/accounts/admin/drivers/{user_id}/documents/{kind}",
        "someone else's licence, not an admin",
        check(response, {403}),
    )


@state_case
def routing_inputs(s: Sweep) -> None:
    for case, body in [
        (
            "a walk from Toronto",
            {"origin": {"lat": 43.65, "lng": -79.38}, "destination": {"lat": 49.81, "lng": -97.13}},
        ),
        (
            "latitude out of range",
            {"origin": {"lat": 200, "lng": -97.1}, "destination": {"lat": 49.81, "lng": -97.13}},
        ),
    ]:
        response = s.send("post", "/api/routing/walk", headers=s.auth("noah"), json=body)
        s.report.add("POST /api/routing/walk", case, check(response, {422}))
    response = s.send("post", "/api/routing/places", headers=s.auth("noah"), json={"query": ""})
    s.report.add("POST /api/routing/places", "an empty search", check(response, {422}))
    response = s.send(
        "post", "/api/routing/places", headers=s.auth("noah"), json={"query": "a" * 5000}
    )
    s.report.add("POST /api/routing/places", "a 5,000-character search", check(response, {422}))


# ------------------------------------------------------------------------------- helpers

# A seat request from Osborne Village at a made-up pickup: valid in shape, so the state
# check is what answers.
SEAT = {"lat": 49.8768, "lng": -97.1438, "pickupId": "sweep-pickup"}


def _trip_body() -> dict[str, Any]:
    return {
        "direction": "to_campus",
        "place": {"label": "Osborne Village", "lat": 49.8768, "lng": -97.1438},
        "departureAt": _next_week_8am(),
        "seatsTotal": 3,
    }


def _next_week_8am() -> str:
    from datetime import UTC, datetime, timedelta

    day = datetime.now(UTC) + timedelta(days=8)
    while day.weekday() > 4:
        day += timedelta(days=1)
    return (
        day.replace(hour=14, minute=0, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
    )

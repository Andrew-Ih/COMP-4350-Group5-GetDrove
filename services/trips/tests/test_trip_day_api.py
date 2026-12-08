"""Trip-day endpoints against migrated PostgreSQL, including races and outbox atomicity."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from common_security.testing import TestAuth
from trips.adapters.accounts import HTTPDriverVehicleService, HTTPRiderProfileService
from trips.adapters.api.dependencies import TripDayRunner, get_trip_day
from trips.adapters.api.schemas import TripDay as TripDayResponse
from trips.adapters.persistence.repository import (
    SQLAlchemyTripRepository,
    SQLAlchemyTripSeriesRepository,
)
from trips.adapters.persistence.seat_request_repository import SQLAlchemySeatRequestRepository
from trips.adapters.persistence.tables import (
    outbox,
    seat_requests,
    trip_passengers,
    trip_series,
    trips,
)
from trips.adapters.pickup_plan import HTTPPickupPlanService
from trips.domain.auto_accept import DEFAULT_MAX_NO_SHOWS
from trips.domain.entities import Trip, TripSeries
from trips.domain.seat_request import RequestStatus, SeatRequest
from trips.domain.values import Direction, Location, Quote, TripStatus
from trips.infrastructure.main import create_app


@dataclass
class DayAPI:
    app: FastAPI
    client: httpx.AsyncClient
    auth: TestAuth
    sessions: async_sessionmaker[AsyncSession]
    trip: Trip
    requests: list[SeatRequest]
    now: datetime
    profiles_fail: bool = False
    missing_profiles: bool = False
    vehicle_fail: bool = False
    plan: dict[str, Any] | None = None
    calls: list[str] = field(default_factory=list)
    accounts_entered: asyncio.Event | None = None
    accounts_gate: asyncio.Event | None = None
    accounts_timeout: bool = False
    routing_timeout: bool = False

    async def action(self, suffix: str, user_id: UUID | None = None) -> httpx.Response:
        return await self.client.post(
            f"/{self.trip.id}/{suffix}", headers=self.auth.headers(user_id=user_id)
        )

    async def day(self, user_id: UUID | None = None) -> httpx.Response:
        return await self.client.get(
            f"/{self.trip.id}/day", headers=self.auth.headers(user_id=user_id)
        )

    async def events(self) -> list[dict[str, Any]]:
        async with self.sessions() as session:
            rows = await session.scalars(
                select(outbox.c.envelope)
                .where(outbox.c.envelope["payload"]["tripId"].astext == str(self.trip.id))
                .order_by(outbox.c.created_at, outbox.c.id)
            )
            return list(rows)


@pytest.fixture
async def api(trips_database: str) -> AsyncIterator[DayAPI]:
    auth = TestAuth()
    app = create_app()
    auth.install(app)
    engine = create_async_engine(trips_database)
    sessions = async_sessionmaker(engine)
    app.state.session_factory = sessions
    app.state.auto_accept_max_no_shows = DEFAULT_MAX_NO_SHOWS  # the lifespan sets it (#171)
    now = datetime.now(UTC)
    trip = Trip.create(
        auth.user_id,
        Direction.TO_CAMPUS,
        Location("PRIVATE DRIVER HOME", 49.8, -97.1),
        now + timedelta(minutes=20),
        900,
        6000,
        3,
    )
    requests = []
    for i, status in enumerate(
        (
            RequestStatus.ACCEPTED,
            RequestStatus.ACCEPTED,
            RequestStatus.PENDING,
            RequestStatus.DECLINED,
        )
    ):
        request = SeatRequest.create(
            trip_id=trip.id,
            rider_id=uuid4(),
            pickup=Location(f"Stop {i}", 49.81, -97.12),
            walk_seconds=90,
            rider_distance_meters=5000,
            detour_seconds=20,
            cost=Quote(400, "CAD", "Saved price"),
            now=now - timedelta(minutes=1),
        )
        if status is not RequestStatus.PENDING:
            request = replace(
                request,
                status=status,
                decided_at=now,
                pickup_order=i + 1 if status is RequestStatus.ACCEPTED else None,
            )
        requests.append(request)
    async with sessions.begin() as session:
        await SQLAlchemyTripRepository(session).add(replace(trip, seats_available=1))
        for request in requests:
            await SQLAlchemySeatRequestRepository(session).add(request)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        api = DayAPI(app, client, auth, sessions, trip, requests, now)

        async def accounts(message: httpx.Request) -> httpx.Response:
            api.calls.append("accounts")
            if api.accounts_gate is not None:
                gate, api.accounts_gate = api.accounts_gate, None
                if api.accounts_entered is not None:
                    api.accounts_entered.set()
                await gate.wait()
            if api.accounts_timeout:
                raise httpx.ReadTimeout("Accounts timed out", request=message)
            if api.profiles_fail:
                return httpx.Response(503)
            ids = message.url.params.get_list("ids")
            if api.vehicle_fail and len(ids) == 1:
                return httpx.Response(503)
            return httpx.Response(
                200,
                json={
                    "users": []
                    if api.missing_profiles
                    else [
                        {
                            "id": user_id,
                            "firstName": "Driver" if user_id == str(trip.driver_id) else "Rider",
                            "rating": 4.5,
                            "ratingCount": 2,
                            "noShowCount": 0,
                            "vehicle": {
                                "make": "Honda",
                                "model": "Civic",
                                "colour": "Blue",
                                "plate": "ABC123",
                            },
                        }
                        for user_id in ids
                    ]
                },
            )

        def routing(message: httpx.Request) -> httpx.Response:
            api.calls.append("routing")
            if api.routing_timeout:
                raise httpx.ReadTimeout("Routing timed out", request=message)
            return httpx.Response(501) if api.plan is None else httpx.Response(200, json=api.plan)

        async with (
            httpx.AsyncClient(
                base_url="http://accounts", transport=httpx.MockTransport(accounts)
            ) as accounts_client,
            httpx.AsyncClient(
                base_url="http://routing", transport=httpx.MockTransport(routing)
            ) as routing_client,
        ):
            app.state.accounts_client = accounts_client
            app.state.routing_client = routing_client
            runner = TripDayRunner(
                sessions,
                HTTPRiderProfileService(accounts_client),
                HTTPDriverVehicleService(accounts_client),
                HTTPPickupPlanService(routing_client),
                clock=lambda: api.now,
            )
            app.dependency_overrides[get_trip_day] = lambda: runner
            try:
                yield api
            finally:
                async with sessions.begin() as session:
                    ids = select(trips.c.id).where(trips.c.driver_id == trip.driver_id)
                    await session.execute(
                        delete(outbox).where(
                            outbox.c.envelope["payload"]["driverId"].astext == str(trip.driver_id)
                        )
                    )
                    await session.execute(
                        delete(trip_passengers).where(trip_passengers.c.trip_id.in_(ids))
                    )
                    await session.execute(
                        delete(seat_requests).where(seat_requests.c.trip_id.in_(ids))
                    )
                    await session.execute(delete(trips).where(trips.c.driver_id == trip.driver_id))
                    await session.execute(
                        delete(trip_series).where(trip_series.c.driver_id == trip.driver_id)
                    )
    await engine.dispose()


def assert_day(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    data = response.json()
    TripDayResponse.model_validate(data)
    return data


@pytest.mark.parametrize("direction", list(Direction))
async def test_full_lifecycle_and_exact_outbox_payloads(api: DayAPI, direction: Direction) -> None:
    api.trip = replace(api.trip, direction=direction)
    async with api.sessions.begin() as session:
        await session.execute(
            update(trips).where(trips.c.id == api.trip.id).values(direction=direction.value)
        )
    before = assert_day(await api.day())
    assert before["status"] == "scheduled"
    assert before["startedAt"] is None and before["completedAt"] is None
    assert before["passengerCount"] == 2
    assert before["plannedArrivalAt"] is None
    assert all(p["pickupOrder"] is None for p in before["passengers"])
    assert api.calls.count("accounts") == 2  # batched profiles plus existing vehicle lookup
    start = assert_day(await api.action("start"))
    assert start["status"] == "in_progress"
    assert datetime.fromisoformat(start["startedAt"]) == api.now
    first, second = api.requests[:2]
    pickup = assert_day(await api.action(f"passengers/{first.id}/picked-up"))
    assert {p["status"] for p in pickup["passengers"]} == {"waiting", "picked_up"}
    no_show = assert_day(await api.action(f"passengers/{second.id}/no-show"))
    assert {p["status"] for p in no_show["passengers"]} == {"no_show", "picked_up"}
    completed = assert_day(await api.action("complete"))
    assert completed["status"] == "completed"
    assert datetime.fromisoformat(completed["completedAt"]) == api.now
    async with api.sessions() as session:
        saved = await SQLAlchemyTripRepository(session).get(api.trip.id)
        assert saved is not None and saved.started_at == saved.completed_at == api.now
        states = dict(
            (
                await session.execute(
                    select(seat_requests.c.id, seat_requests.c.status).where(
                        seat_requests.c.trip_id == api.trip.id
                    )
                )
            ).all()
        )
        assert states == {
            first.id: "accepted",
            second.id: "accepted",
            api.requests[2].id: "expired",
            api.requests[3].id: "declined",
        }
    events = await api.events()
    by_type = {e["type"]: e["payload"] for e in events}
    assert len(events) == 5
    assert set(by_type) == {
        "TripStarted",
        "RequestExpired",
        "RiderPickedUp",
        "RiderNoShow",
        "TripCompleted",
    }
    expired = by_type["RequestExpired"]
    assert datetime.fromisoformat(expired["expiredAt"]) == api.now
    assert {key: value for key, value in expired.items() if key != "expiredAt"} == {
        "requestId": str(api.requests[2].id),
        "tripId": str(api.trip.id),
        "riderId": str(api.requests[2].rider_id),
        "driverId": str(api.trip.driver_id),
        "reason": "trip_started",
    }
    assert set(by_type["TripStarted"]["riderIds"]) == {str(first.rider_id), str(second.rider_id)}
    assert by_type["RiderPickedUp"]["requestId"] == str(first.id)
    assert by_type["RiderNoShow"]["requestId"] == str(second.id)
    assert datetime.fromisoformat(by_type["RiderNoShow"]["departureAt"]) == api.trip.departure_at
    assert by_type["TripCompleted"]["direction"] == direction.value
    assert {(p["requestId"], p["status"]) for p in by_type["TripCompleted"]["passengers"]} == {
        (str(first.id), "picked_up"),
        (str(second.id), "no_show"),
    }
    assert all(e["version"] == 1 and e["producer"] == "trips" for e in events)
    assert "PRIVATE DRIVER HOME" not in str(events)


@pytest.mark.parametrize("started", [False, True])
async def test_rider_privacy_and_ownership(api: DayAPI, started: bool) -> None:
    if started:
        assert_day(await api.action("start"))
    first, sibling = api.requests[:2]
    data = assert_day(await api.day(first.rider_id))
    assert data["viewerRole"] == "rider" and data["passengerCount"] == 2
    assert [p["requestId"] for p in data["passengers"]] == [str(first.id)]
    assert data["driver"]["vehicle"]["plate"] == "ABC123"
    assert str(sibling.id) not in str(data) and str(sibling.rider_id) not in str(data)
    assert "PRIVATE DRIVER HOME" not in str(data)
    for private in ("walkSeconds", "cost", "lat", "lng", "origin", "destination"):
        assert private not in data["passengers"][0] and private not in data
    for outsider in (uuid4(), api.requests[2].rider_id, api.requests[3].rider_id):
        response = await api.day(outsider)
        assert response.status_code == 403 and response.json()["code"] == "not_on_trip"


@pytest.mark.parametrize(
    "suffix", ["start", "complete", "passengers/{id}/picked-up", "passengers/{id}/no-show"]
)
async def test_mutations_require_driver(api: DayAPI, suffix: str) -> None:
    response = await api.action(suffix.format(id=api.requests[0].id), api.requests[0].rider_id)
    assert response.status_code == 403 and response.json()["code"] == "not_trip_driver"
    assert await api.events() == []
    assert api.calls == []


async def test_exact_boundary_and_invalid_transition_codes(api: DayAPI) -> None:
    # Move departure, rather than moving the application clock before saved requests.
    api.trip = replace(
        api.trip,
        departure_at=api.now + timedelta(minutes=30),
        estimated_arrival_at=api.now + timedelta(minutes=45),
    )
    async with api.sessions.begin() as session:
        await session.execute(
            update(trips)
            .where(trips.c.id == api.trip.id)
            .values(
                departure_at=api.trip.departure_at,
                estimated_arrival_at=api.trip.estimated_arrival_at,
            )
        )
    api.now = api.trip.departure_at - timedelta(minutes=30, microseconds=1)
    response = await api.action("start")
    assert response.status_code == 409 and response.json()["code"] == "too_early_to_start"
    assert await api.events() == []
    for suffix in ("complete", f"passengers/{api.requests[0].id}/picked-up"):
        response = await api.action(suffix)
        assert response.status_code == 409 and response.json()["code"] == "trip_not_in_progress"
    api.now += timedelta(microseconds=1)
    assert_day(await api.action("start"))
    for suffix, code in (
        ("start", "trip_not_startable"),
        ("complete", "passengers_not_marked"),
        (f"passengers/{uuid4()}/no-show", "passenger_not_found"),
    ):
        response = await api.action(suffix)
        assert response.json()["code"] == code
        assert response.status_code == (404 if code == "passenger_not_found" else 409)
    first = api.requests[0]
    assert_day(await api.action(f"passengers/{first.id}/picked-up"))
    for outcome in ("picked-up", "no-show"):
        response = await api.action(f"passengers/{first.id}/{outcome}")
        assert response.status_code == 409 and response.json()["code"] == "passenger_already_marked"
    assert len(await api.events()) == 3


@pytest.mark.parametrize("failure", ["profiles_fail", "missing_profiles", "vehicle_fail"])
@pytest.mark.parametrize("action", ["start", "picked-up", "no-show", "complete"])
async def test_enrichment_failure_preserves_action_without_duplicate_events(
    api: DayAPI,
    failure: str,
    action: str,
) -> None:
    if action != "start":
        assert_day(await api.action("start"))
    if action == "complete":
        for request in api.requests[:2]:
            assert_day(await api.action(f"passengers/{request.id}/picked-up"))
    previous_events = len(await api.events())
    suffix = (
        action if action in ("start", "complete") else f"passengers/{api.requests[0].id}/{action}"
    )
    setattr(api, failure, True)
    response = await api.action(suffix)
    assert response.status_code == 503 and response.json()["code"] == "accounts_unavailable"
    async with api.sessions() as session:
        trip = await SQLAlchemyTripRepository(session).get(api.trip.id)
        assert trip is not None and trip.started_at == api.now
        assert trip.status is (
            TripStatus.COMPLETED if action == "complete" else TripStatus.IN_PROGRESS
        )
        passengers = list(
            await session.execute(
                select(trip_passengers).where(trip_passengers.c.trip_id == api.trip.id)
            )
        )
        assert len(passengers) == 2
        if action in ("picked-up", "no-show"):
            assert next(
                p for p in passengers if p.request_id == api.requests[0].id
            ).status == action.replace("-", "_")
        pending = await SQLAlchemySeatRequestRepository(session).get(api.requests[2].id)
        assert pending is not None and pending.status is RequestStatus.EXPIRED
        assert pending.decided_at == api.now
    assert len(await api.events()) == previous_events + (2 if action == "start" else 1)
    # Retrying even while Accounts is unavailable must reject the already-recorded action.
    response = await api.action(suffix)
    assert response.status_code == 409
    setattr(api, failure, False)
    assert_day(await api.day())
    assert len(await api.events()) == previous_events + (2 if action == "start" else 1)


async def test_empty_trip_can_start_and_complete_and_repeats_conflict(api: DayAPI) -> None:
    async with api.sessions.begin() as session:
        await session.execute(
            update(seat_requests)
            .where(seat_requests.c.trip_id == api.trip.id)
            .values(status="declined", pickup_order=None)
        )
    assert assert_day(await api.action("start"))["passengers"] == []
    assert_day(await api.action("complete"))
    response = await api.action("complete")
    assert response.status_code == 409 and response.json()["code"] == "trip_not_in_progress"
    assert {e["type"] for e in await api.events()} == {"TripStarted", "TripCompleted"}


async def test_concurrent_starts_publish_once(api: DayAPI) -> None:
    responses = await asyncio.gather(*(api.action("start") for _ in range(4)))
    assert sorted(r.status_code for r in responses) == [200, 409, 409, 409]
    assert len(await api.events()) == 2
    assert sorted(e["type"] for e in await api.events()) == ["RequestExpired", "TripStarted"]


async def test_conflicting_passenger_outcomes_and_completions(api: DayAPI) -> None:
    assert_day(await api.action("start"))
    first, second = api.requests[:2]
    outcomes = await asyncio.gather(
        api.action(f"passengers/{first.id}/picked-up"), api.action(f"passengers/{first.id}/no-show")
    )
    assert sorted(r.status_code for r in outcomes) == [200, 409]
    assert_day(await api.action(f"passengers/{second.id}/no-show"))
    responses = await asyncio.gather(api.action("complete"), api.action("complete"))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(await api.events()) == 5


async def test_start_racing_cancellation_is_atomic(api: DayAPI) -> None:
    started, cancelled = await asyncio.gather(api.action("start"), api.action("cancel"))
    assert sorted([started.status_code, cancelled.status_code]) == [200, 409]
    events = await api.events()
    assert len(events) == 2  # start + expiry, or cancellation + late-cancellation
    types = {e["type"] for e in events}
    assert ("TripStarted" in types) != ("TripCancelled" in types)


@pytest.mark.parametrize("decision", ["accept", "decline", "cancel"])
async def test_booking_decision_waiting_on_start_rechecks_trip(
    api: DayAPI,
    monkeypatch: pytest.MonkeyPatch,
    decision: str,
) -> None:
    request = api.requests[2] if decision == "accept" else api.requests[0]
    loaded, proceed = asyncio.Event(), asyncio.Event()
    original = SQLAlchemySeatRequestRepository.lock_trip

    async def paused_lock(repository: SQLAlchemySeatRequestRepository, trip_id: UUID) -> None:
        loaded.set()
        await proceed.wait()
        await original(repository, trip_id)

    monkeypatch.setattr(SQLAlchemySeatRequestRepository, "lock_trip", paused_lock)
    headers = api.auth.headers(user_id=request.rider_id if decision == "cancel" else None)
    task = asyncio.create_task(
        api.client.post(f"/requests/{request.id}/{decision}", headers=headers)
    )
    try:
        await asyncio.wait_for(loaded.wait(), timeout=5)
        assert_day(await api.action("start"))
    finally:
        proceed.set()
    response = await asyncio.wait_for(task, timeout=5)
    assert response.status_code == 409
    assert (
        response.json()["code"]
        == {
            "accept": "request_not_pending",
            "decline": "request_not_decidable",
            "cancel": "request_not_cancellable",
        }[decision]
    )
    assert len(await api.events()) == 2


async def test_cancelled_trip_and_unknown_trip_errors(api: DayAPI) -> None:
    assert (await api.action("cancel")).status_code == 200
    response = await api.day()
    assert response.status_code == 409 and response.json()["code"] == "trip_cancelled"
    for rider_id in (api.requests[0].rider_id, uuid4()):
        response = await api.day(rider_id)
        assert response.status_code == 409 and response.json()["code"] == "trip_cancelled"
        assert not {"trip", "driver", "passengers", "vehicle"} & response.json().keys()
    assert api.calls == []
    response = await api.action("start")
    assert response.status_code == 409 and response.json()["code"] == "trip_not_startable"
    response = await api.client.get(f"/{uuid4()}/day", headers=api.auth.headers())
    assert response.status_code == 404 and response.json()["code"] == "trip_not_found"


async def test_frozen_roster_survives_later_booking_change(api: DayAPI) -> None:
    assert_day(await api.action("start"))
    async with api.sessions.begin() as session:
        await session.execute(
            update(seat_requests)
            .where(seat_requests.c.id == api.requests[0].id)
            .values(status="payment_failed", pickup_order=None)
        )
    data = assert_day(await api.day(api.requests[0].rider_id))
    assert data["passengers"][0]["status"] == "waiting"
    assert data["passengerCount"] == 2


async def test_shared_pickup_plan_join_and_stale_plan_fallback(api: DayAPI) -> None:
    api.plan = {
        "tripId": str(api.trip.id),
        "fixed": False,
        "computedAt": api.now.isoformat(),
        "plannedArrivalAt": (api.now + timedelta(hours=1)).isoformat(),
        "stops": [
            {
                "requestId": str(r.id),
                "order": 2 - i,
                "plannedAt": (api.now + timedelta(minutes=25 + i)).isoformat(),
            }
            for i, r in enumerate(api.requests[:2])
        ],
    }
    data = assert_day(await api.day())
    assert [p["requestId"] for p in data["passengers"]] == [str(r.id) for r in api.requests[1::-1]]
    assert all(p["plannedPickupAt"] is not None for p in data["passengers"])
    data = assert_day(await api.day(api.requests[0].rider_id))
    assert len(data["passengers"]) == 1 and data["passengers"][0]["pickupOrder"] == 2
    api.plan["stops"] = []
    for viewer in (api.trip.driver_id, api.requests[0].rider_id):
        data = assert_day(await api.day(viewer))
        assert data["plannedArrivalAt"] is None
        assert all(p["plannedPickupAt"] is None for p in data["passengers"])


async def test_only_selected_series_occurrence_changes(api: DayAPI) -> None:
    series = TripSeries.create(
        driver_id=api.trip.driver_id,
        direction=api.trip.direction,
        place=api.trip.origin,
        departure_at=datetime(2026, 11, 30, 14, tzinfo=UTC),
        seats_total=3,
        weekdays=["mon"],
        end_date=datetime(2026, 12, 14).date(),
    )
    sibling = replace(api.trip, id=uuid4(), series_id=series.id)
    async with api.sessions.begin() as session:
        await SQLAlchemyTripSeriesRepository(session).add(series)
        await session.execute(
            update(trips).where(trips.c.id == api.trip.id).values(series_id=series.id)
        )
        await SQLAlchemyTripRepository(session).add(sibling)
    assert_day(await api.action("start"))
    async with api.sessions() as session:
        assert await SQLAlchemyTripRepository(session).get(sibling.id) == sibling
    assert len(await api.events()) == 2


@pytest.mark.parametrize("action", ["start", "picked-up", "no-show", "complete"])
async def test_outbox_failure_rolls_back_every_transition(
    api: DayAPI,
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    from events.outbox import OutboxPublisher

    if action != "start":
        assert_day(await api.action("start"))
    if action == "complete":
        for request in api.requests[:2]:
            assert_day(await api.action(f"passengers/{request.id}/picked-up"))
    before = assert_day(await api.day())
    previous_events = await api.events()

    async def fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("outbox unavailable")

    monkeypatch.setattr(OutboxPublisher, "publish", fail)
    suffix = (
        action if action in ("start", "complete") else f"passengers/{api.requests[0].id}/{action}"
    )
    with pytest.raises(RuntimeError, match="outbox unavailable"):
        await api.action(suffix)
    assert assert_day(await api.day()) == before
    assert await api.events() == previous_events


async def test_completion_racing_last_passenger_mark_does_not_lose_outcome(api: DayAPI) -> None:
    assert_day(await api.action("start"))
    first, second = api.requests[:2]
    assert_day(await api.action(f"passengers/{first.id}/picked-up"))
    marked, completed = await asyncio.gather(
        api.action(f"passengers/{second.id}/no-show"),
        api.action("complete"),
    )
    assert_day(marked)
    if completed.status_code == 409:
        assert completed.json()["code"] == "passengers_not_marked"
        completed = await api.action("complete")
    assert assert_day(completed)["status"] == "completed"
    assert len(await api.events()) == 5


async def test_from_campus_only_exposes_campus_and_designated_stop(api: DayAPI) -> None:
    async with api.sessions.begin() as session:
        await session.execute(
            update(trips)
            .where(trips.c.id == api.trip.id)
            .values(
                direction="from_campus",
                origin_label=api.trip.destination.label,
                destination_label=api.trip.origin.label,
            )
        )
    data = assert_day(await api.day(api.requests[0].rider_id))
    assert data["direction"] == "from_campus"
    assert data["campusLabel"] == api.trip.destination.label
    assert "PRIVATE DRIVER HOME" not in str(data)


async def test_poll_does_not_hold_a_trip_lock_during_accounts_http(api: DayAPI) -> None:
    entered, gate = asyncio.Event(), asyncio.Event()
    api.accounts_entered, api.accounts_gate = entered, gate
    task = asyncio.create_task(api.day())
    try:
        await asyncio.wait_for(entered.wait(), 3)
        async with api.sessions.begin() as session:
            # NOWAIT fails immediately if a polling request holds the row lock.
            await session.execute(
                select(trips).where(trips.c.id == api.trip.id).with_for_update(nowait=True)
            )
    finally:
        gate.set()
        response = await asyncio.wait_for(task, 3)
    assert_day(response)


@pytest.mark.parametrize("operation", ["mark", "complete"])
async def test_concurrent_payment_failure_after_start_keeps_execution_roster(
    api: DayAPI,
    operation: str,
) -> None:
    from trips.application.payment_failed import HandlePaymentFailed

    assert_day(await api.action("start"))
    request = api.requests[0]
    if operation == "complete":
        for passenger in api.requests[:2]:
            assert_day(await api.action(f"passengers/{passenger.id}/picked-up"))

    async def payment_failure() -> bool:
        async with api.sessions.begin() as session:
            return await HandlePaymentFailed(SQLAlchemySeatRequestRepository(session)).execute(
                request_id=request.id,
                trip_id=api.trip.id,
                rider_id=request.rider_id,
                now=api.now,
            )

    marked, failed, repeated = await asyncio.gather(
        api.action(f"passengers/{request.id}/picked-up" if operation == "mark" else "complete"),
        payment_failure(),
        payment_failure(),
    )
    assert_day(marked)
    assert sorted([failed, repeated]) == [False, True]
    data = assert_day(await api.day(request.rider_id))
    assert data["passengers"][0]["status"] == "picked_up"
    assert data["passengerCount"] == 2
    assert len(await api.events()) == (3 if operation == "mark" else 5)
    async with api.sessions() as session:
        trip = await SQLAlchemyTripRepository(session).get(api.trip.id)
        assert trip is not None and trip.seats_available == 2


async def test_accounts_timeout_preserves_action_and_routing_timeout_degrades(api: DayAPI) -> None:
    api.accounts_timeout = True
    response = await api.action("start")
    assert response.status_code == 503 and response.json()["code"] == "accounts_unavailable"
    assert len(await api.events()) == 2
    api.accounts_timeout, api.routing_timeout = False, True
    data = assert_day(await api.action(f"passengers/{api.requests[0].id}/picked-up"))
    assert data["status"] == "in_progress" and data["plannedArrivalAt"] is None
    assert all(p["plannedPickupAt"] is None for p in data["passengers"])
    assert len(await api.events()) == 3


async def test_concurrent_start_during_enrichment_returns_conflict_without_duplicate_event(
    api: DayAPI,
) -> None:
    entered, gate = asyncio.Event(), asyncio.Event()
    api.accounts_entered, api.accounts_gate = entered, gate
    task = asyncio.create_task(api.action("start"))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        repeated = await api.action("start")
        assert repeated.status_code == 409 and repeated.json()["code"] == "trip_not_startable"
    finally:
        gate.set()
        response = await asyncio.wait_for(task, 3)
    assert_day(response)
    assert len(await api.events()) == 2


async def test_get_does_not_wait_for_trip_write_lock(api: DayAPI) -> None:
    async with api.sessions.begin() as session:
        await session.execute(select(trips).where(trips.c.id == api.trip.id).with_for_update())
        response = await asyncio.wait_for(api.day(api.requests[0].rider_id), 3)
    data = assert_day(response)
    assert [p["requestId"] for p in data["passengers"]] == [str(api.requests[0].id)]


async def make_two_pending(api: DayAPI) -> None:
    async with api.sessions.begin() as session:
        await session.execute(
            update(seat_requests)
            .where(seat_requests.c.id == api.requests[3].id)
            .values(status="pending", decided_at=None)
        )


async def test_start_publishes_one_expiry_event_per_pending_request(api: DayAPI) -> None:
    await make_two_pending(api)
    already_expired = replace(
        api.requests[3], id=uuid4(), rider_id=uuid4(), status=RequestStatus.EXPIRED
    )
    async with api.sessions.begin() as session:
        await SQLAlchemySeatRequestRepository(session).add(already_expired)
    assert_day(await api.action("start"))
    events = await api.events()
    expired = [e["payload"] for e in events if e["type"] == "RequestExpired"]
    assert len(events) == 3
    assert len(expired) == 2
    assert {e["requestId"] for e in expired} == {str(r.id) for r in api.requests[2:]}
    assert {e["riderId"] for e in expired} == {str(r.rider_id) for r in api.requests[2:]}
    assert {(e["requestId"], e["riderId"]) for e in expired} == {
        (str(r.id), str(r.rider_id)) for r in api.requests[2:]
    }
    assert all(
        e["tripId"] == str(api.trip.id)
        and e["driverId"] == str(api.trip.driver_id)
        and e["reason"] == "trip_started"
        and datetime.fromisoformat(e["expiredAt"]) == api.now
        for e in expired
    )
    assert (await api.action("start")).status_code == 409
    assert await api.events() == events


async def test_partial_expiry_event_failure_rolls_back_start_and_all_events(
    api: DayAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from events.catalog import RequestExpired
    from events.envelope import EventPayload
    from events.outbox import OutboxPublisher

    await make_two_pending(api)
    original = OutboxPublisher.publish
    attempted: list[str] = []

    async def fail_second_expiry(publisher: OutboxPublisher, event: EventPayload) -> None:
        attempted.append(event.event_type)
        if isinstance(event, RequestExpired) and attempted.count("RequestExpired") == 2:
            raise RuntimeError("expiry event write failed")
        await original(publisher, event)

    monkeypatch.setattr(OutboxPublisher, "publish", fail_second_expiry)
    with pytest.raises(RuntimeError, match="expiry event write failed"):
        await api.action("start")
    assert attempted == ["TripStarted", "RequestExpired", "RequestExpired"]
    assert await api.events() == []
    async with api.sessions() as session:
        trip = await SQLAlchemyTripRepository(session).get(api.trip.id)
        assert trip is not None and trip.status is TripStatus.SCHEDULED and trip.started_at is None
        assert (
            list(
                await session.scalars(
                    select(trip_passengers.c.request_id).where(
                        trip_passengers.c.trip_id == api.trip.id
                    )
                )
            )
            == []
        )
        for request in api.requests[2:]:
            pending = await SQLAlchemySeatRequestRepository(session).get(request.id)
            assert pending is not None and pending.status is RequestStatus.PENDING
            assert pending.decided_at is None
    monkeypatch.setattr(OutboxPublisher, "publish", original)
    assert_day(await api.action("start"))
    assert sorted(e["type"] for e in await api.events()) == [
        "RequestExpired",
        "RequestExpired",
        "TripStarted",
    ]

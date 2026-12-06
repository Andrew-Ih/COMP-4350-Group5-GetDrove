"""Real PostgreSQL rating windows, API isolation and Redis delivery (#167)."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from accounts.adapters.api.dependencies import get_clock
from accounts.adapters.persistence.rating_repository import SqlRatingRepository
from accounts.adapters.persistence.reputation_repository import SqlReputationRepository
from accounts.adapters.persistence.tables import consumer as consumer_tables
from accounts.adapters.persistence.tables import (
    rating_completions,
    rating_windows,
    ratings,
    reputation,
)
from accounts.adapters.persistence.user_repository import SqlUserRepository
from accounts.adapters.rating_events import register_rating_handlers
from accounts.application.ratings import RecordTripCompletion
from accounts.domain.email import Email
from accounts.domain.ratings import CompletedTrip
from accounts.domain.user import User
from accounts.infrastructure.main import create_app
from accounts.testing import FIXED_NOW, FakeClock
from common_security.testing import TestAuth
from events import EventEnvelope, stream_name
from events.catalog import TripCompleted
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD


@pytest.fixture
async def context(session):
    people = [
        User.register(Email.parse(f"rating{i}@myumanitoba.ca"), "unused", f"Person{i}", "Private")
        for i in range(5)
    ]
    for person in people:
        await SqlUserRepository(session).add(person)
    trip = CompletedTrip(
        uuid4(),
        people[0].id,
        (people[1].id, people[2].id),
        FIXED_NOW - timedelta(hours=1),
        FIXED_NOW,
        "from_campus",
    )
    await RecordTripCompletion(SqlRatingRepository(session), SqlReputationRepository(session))(trip)
    await session.commit()
    clock, auth, app = FakeClock(), TestAuth(), create_app()
    auth.install(app)
    app.dependency_overrides[get_clock] = lambda: clock
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, auth, clock, people, trip
    await app.state.engine.dispose()


def body(trip, ratee, **extra):
    return {"tripId": str(trip.trip_id), "rateeId": str(ratee), "stars": 4, **extra}


async def test_pending_both_roles_privacy_order_and_multiple_riders(context, session):
    client, auth, clock, people, trip = context
    driver, first, second, no_show, outsider = people
    older = replace(trip, trip_id=uuid4(), departure_at=trip.departure_at - timedelta(days=1))
    historical = replace(trip, trip_id=uuid4(), direction=None)
    repo = SqlRatingRepository(session)
    await RecordTripCompletion(repo, SqlReputationRepository(session))(older)
    await RecordTripCompletion(repo, SqlReputationRepository(session))(historical)
    await session.commit()
    response = await client.get("/ratings/pending", headers=auth.headers(user_id=driver.id))
    assert response.status_code == 200
    entries = response.json()["items"]
    assert len(entries) == 4
    assert [p["tripId"] for p in entries] == [str(trip.trip_id)] * 2 + [str(older.trip_id)] * 2
    assert {p["rateeId"] for p in entries} == {str(first.id), str(second.id)}
    assert all(p["rateeRole"] == "rider" and p["direction"] == "from_campus" for p in entries)
    assert all(
        set(p)
        == {
            "tripId",
            "departureAt",
            "direction",
            "rateeId",
            "rateeFirstName",
            "rateeRole",
            "closesAt",
        }
        for p in entries
    )
    for rider in (first, second):
        pending = (
            await client.get("/ratings/pending", headers=auth.headers(user_id=rider.id))
        ).json()["items"]
        assert len(pending) == 2
        assert all(
            p["rateeId"] == str(driver.id)
            and p["rateeFirstName"] == driver.first_name
            and p["rateeRole"] == "driver"
            for p in pending
        )
    for excluded in (no_show, outsider):
        assert (
            await client.get("/ratings/pending", headers=auth.headers(user_id=excluded.id))
        ).json() == {"items": []}
    clock.current += timedelta(days=7)
    assert (
        await client.get("/ratings/pending", headers=auth.headers(user_id=driver.id))
    ).json() == {"items": []}


async def test_pair_release_and_hidden_rating_isolation(context, session):
    client, auth, clock, people, trip = context
    driver, first, second, *_ = people

    async def submit(rater, ratee, comment):
        return await client.post(
            "/ratings",
            json=body(trip, ratee.id, comment=comment),
            headers=auth.headers(user_id=rater.id),
        )

    response = await submit(driver, first, "Hidden comment")
    assert response.status_code == 201, response.text
    assert response.json()["visibleFrom"] is None
    assert set(response.json()) == {
        "id",
        "tripId",
        "rateeId",
        "stars",
        "comment",
        "createdAt",
        "visibleFrom",
    }
    await submit(driver, second, "Other pair")
    # No public/internal reputation update in #167, especially not for hidden ratings.
    public = await client.get(f"/users/{first.id}/profile", headers=auth.headers(user_id=second.id))
    assert public.status_code == 200
    assert public.json()["ratingCount"] == 0 and "Hidden comment" not in public.text
    internal = await client.get("/internal/users", params=[("ids", str(first.id))])
    assert internal.status_code == 200 and "Hidden comment" not in internal.text
    repo = SqlRatingRepository(session)
    assert await repo.visible_received([first.id, second.id, driver.id], clock.now()) == []
    # Pending has no reciprocal-submission metadata or contents.
    pending = await client.get("/ratings/pending", headers=auth.headers(user_id=first.id))
    assert len(pending.json()["items"]) == 1 and "Hidden comment" not in pending.text
    clock.current += timedelta(hours=1)
    reciprocal = await submit(first, driver, None)
    assert reciprocal.status_code == 201
    assert reciprocal.json()["visibleFrom"] is not None
    visible = await repo.visible_received([first.id, second.id, driver.id], clock.now())
    assert {(r.rater_id, r.ratee_id) for r in visible} == {
        (driver.id, first.id),
        (first.id, driver.id),
    }
    clock.current = trip.completed_at + timedelta(hours=72, microseconds=-1)
    assert await repo.visible_received([second.id], clock.now()) == []
    clock.current += timedelta(microseconds=1)
    assert len(await repo.visible_received([second.id], clock.now())) == 1


@pytest.mark.parametrize(
    "offset,expected",
    [
        (timedelta(microseconds=-1), 409),
        (timedelta(), 201),
        (timedelta(hours=72), 201),
        (timedelta(days=7, microseconds=-1), 201),
        (timedelta(days=7), 409),
    ],
)
async def test_exact_boundaries_and_late_visibility(context, offset, expected):
    client, auth, clock, people, trip = context
    clock.current = trip.completed_at + offset
    result = await client.post(
        "/ratings", json=body(trip, people[1].id), headers=auth.headers(user_id=trip.driver_id)
    )
    assert result.status_code == expected, result.text
    if expected == 201:
        visible = result.json()["visibleFrom"]
        assert (visible is not None) == (offset >= timedelta(hours=72))
        if visible:
            from datetime import datetime

            assert datetime.fromisoformat(visible.replace("Z", "+00:00")) == clock.now()
    else:
        assert result.json()["code"] == (
            "trip_not_completed" if offset < timedelta() else "rating_closed"
        )


@pytest.mark.parametrize(
    "case,code,status",
    [
        ("self", "cannot_rate_self", 422),
        ("missing", "trip_not_completed", 409),
        ("outsider", "not_on_trip", 403),
        ("no_show", "not_on_trip", 403),
        ("rider_pair", "not_on_trip", 403),
    ],
)
async def test_contract_errors(context, case, code, status):
    client, auth, _, people, trip = context
    rater, ratee = trip.driver_id, people[1].id
    if case == "self":
        ratee = rater
    elif case == "missing":
        trip = replace(trip, trip_id=uuid4())
    elif case == "outsider":
        rater = people[4].id
    elif case == "no_show":
        ratee = people[3].id
    else:
        rater, ratee = people[1].id, people[2].id
    response = await client.post(
        "/ratings", json=body(trip, ratee), headers=auth.headers(user_id=rater)
    )
    assert response.status_code == status and response.json()["code"] == code


@pytest.mark.parametrize(
    "extra",
    [
        {"stars": 0},
        {"stars": 6},
        {"stars": 1.5},
        {"stars": True},
        {"stars": "5"},
        {"comment": "x" * 501},
    ],
)
async def test_invalid_input(context, extra):
    client, auth, _, people, trip = context
    response = await client.post(
        "/ratings",
        json=body(trip, people[1].id, **extra),
        headers=auth.headers(user_id=trip.driver_id),
    )
    assert response.status_code == 422 and response.json()["code"] == "invalid_input"


async def test_concurrent_duplicate_and_reciprocal_submissions(context, session):
    client, auth, clock, people, trip = context
    driver, first, second, *_ = people

    async def submit(rater, ratee):
        return await client.post(
            "/ratings", json=body(trip, ratee.id), headers=auth.headers(user_id=rater.id)
        )

    # Separate HTTP requests open separate SQL UoWs, contending on the same pair row.
    duplicates = await asyncio.gather(submit(driver, first), submit(driver, first))
    assert sorted(r.status_code for r in duplicates) == [201, 409]
    assert next(r for r in duplicates if r.status_code == 409).json()["code"] == "already_rated"
    reciprocal = await asyncio.gather(submit(driver, second), submit(second, driver))
    assert [r.status_code for r in reciprocal] == [201, 201]
    assert await session.scalar(select(func.count()).select_from(ratings)) == 3
    visible = await SqlRatingRepository(session).visible_received(
        [driver.id, first.id, second.id], clock.now()
    )
    assert {(r.rater_id, r.ratee_id) for r in visible} == {
        (driver.id, second.id),
        (second.id, driver.id),
    }
    stats = await SqlReputationRepository(session).get_many([driver.id, first.id, second.id])
    assert [stats[p.id].rating_count for p in (driver, first, second)] == [1, 0, 1]


async def test_rating_and_early_release_roll_back_together(context, session, monkeypatch):
    client, auth, _, people, trip = context
    await client.post(
        "/ratings", json=body(trip, people[1].id), headers=auth.headers(user_id=trip.driver_id)
    )
    original = SqlRatingRepository.save_window

    async def fail_after_update(self, window):
        await original(self, window)
        raise RuntimeError("transaction fault")

    with monkeypatch.context() as patch:
        patch.setattr(SqlRatingRepository, "save_window", fail_after_update)
        with pytest.raises(RuntimeError, match="transaction fault"):
            await client.post(
                "/ratings",
                json=body(trip, trip.driver_id),
                headers=auth.headers(user_id=people[1].id),
            )
    assert await session.scalar(select(func.count()).select_from(ratings)) == 1
    window = await SqlRatingRepository(session).window(trip.trip_id, people[1].id)
    assert window.reveals_at == trip.completed_at + timedelta(hours=72)
    retry = await client.post(
        "/ratings", json=body(trip, trip.driver_id), headers=auth.headers(user_id=people[1].id)
    )
    assert retry.status_code == 201


async def test_trip_completed_delivery_replay_and_atomic_retry(session, redis_url, monkeypatch):
    redis = Redis.from_url(redis_url)
    await redis.flushdb()
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    consumer = StreamConsumer(
        redis=redis,
        session_factory=sessions,
        group="accounts",
        streams=[stream_name("trips")],
        tables=consumer_tables,
        retry_after_ms=0,
    )
    register_rating_handlers(consumer)
    await consumer.ensure_groups()
    participants = [
        User.register(Email.parse(f"event{i}@myumanitoba.ca"), "unused", "Event", "User")
        for i in range(3)
    ]
    for participant in participants:
        await SqlUserRepository(session).add(participant)
    await session.commit()
    driver, rider, no_show = (p.id for p in participants)
    payload = TripCompleted(
        trip_id=uuid4(),
        driver_id=driver,
        departure_at=FIXED_NOW,
        completed_at=FIXED_NOW,
        direction="to_campus",
        passengers=[
            {"request_id": uuid4(), "rider_id": rider, "status": "picked_up"},
            {"request_id": uuid4(), "rider_id": no_show, "status": "no_show"},
        ],
    )
    event = EventEnvelope.wrap(payload, producer="trips")
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
    original = SqlRatingRepository.add_window

    async def fail_window(self, window):
        await original(self, window)
        raise RuntimeError("window fault")

    with monkeypatch.context() as patch:
        patch.setattr(SqlRatingRepository, "add_window", fail_window)
        await consumer.process_once(block_ms=0)
    assert await session.scalar(select(func.count()).select_from(rating_completions)) == 0
    assert await session.scalar(select(func.count()).select_from(rating_windows)) == 0
    assert await session.scalar(select(func.count()).select_from(reputation)) == 0
    assert await session.scalar(select(func.count()).select_from(consumer_tables.processed)) == 0
    await consumer.process_once(block_ms=0)
    # Same event ID and another delivery with a new ID cannot reopen the pair window.
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
    distinct_event = EventEnvelope.wrap(payload, producer="trips")
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: distinct_event.to_json()})
    historical = payload.model_copy(update={"trip_id": uuid4(), "direction": None})
    historical_event = EventEnvelope.wrap(historical, producer="trips")
    historical_event = historical_event.model_copy(
        update={"payload": {k: v for k, v in historical_event.payload.items() if k != "direction"}}
    )
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: historical_event.to_json()})
    no_shows = payload.model_copy(
        update={
            "trip_id": uuid4(),
            "direction": None,
            "passengers": [payload.passengers[1]],
        }
    )
    no_show_event = EventEnvelope.wrap(no_shows, producer="trips")
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: no_show_event.to_json()})
    await consumer.process_once(block_ms=0)
    assert await session.scalar(select(func.count()).select_from(rating_completions)) == 3
    assert await session.scalar(select(func.count()).select_from(rating_windows)) == 1
    assert await session.scalar(select(func.count()).select_from(consumer_tables.processed)) == 4
    completion = await SqlRatingRepository(session).completion(payload.trip_id)
    assert completion.rider_ids == (rider,) and completion.direction == "to_campus"
    assert (await SqlRatingRepository(session).completion(historical.trip_id)).direction is None
    empty = await SqlRatingRepository(session).completion(no_shows.trip_id)
    assert empty.driver_id == driver and empty.rider_ids == () and empty.direction is None
    processed = await session.scalars(select(consumer_tables.processed.c.event_id))
    assert set(processed) == {
        event.event_id,
        distinct_event.event_id,
        historical_event.event_id,
        no_show_event.event_id,
    }
    await redis.aclose()


async def test_deadline_is_checked_after_waiting_for_the_pair_lock(context, session, monkeypatch):
    client, auth, clock, people, trip = context
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    waiting = asyncio.Event()
    original = SqlRatingRepository.window

    async def observed_window(self, trip_id, rider_id, *, for_update=False):
        if for_update:
            waiting.set()
        return await original(self, trip_id, rider_id, for_update=for_update)

    monkeypatch.setattr(SqlRatingRepository, "window", observed_window)
    async with sessions() as holder:
        await original(SqlRatingRepository(holder), trip.trip_id, people[1].id, for_update=True)
        clock.current = trip.completed_at + timedelta(days=7, microseconds=-1)
        request = asyncio.create_task(
            client.post(
                "/ratings",
                json=body(trip, people[1].id),
                headers=auth.headers(user_id=trip.driver_id),
            )
        )
        try:
            await asyncio.wait_for(waiting.wait(), timeout=5)
            assert not request.done()
            clock.current += timedelta(microseconds=1)
        finally:
            await holder.rollback()
        response = await asyncio.wait_for(request, timeout=5)
    assert response.status_code == 409 and response.json()["code"] == "rating_closed"
    assert await session.scalar(select(func.count()).select_from(ratings)) == 0


async def test_reciprocal_submissions_contend_on_the_same_pair(context, session, monkeypatch):
    client, auth, clock, people, trip = context
    first_locked, second_waiting, release_first = (asyncio.Event() for _ in range(3))
    original = SqlRatingRepository.window
    calls = 0

    async def contended_window(self, trip_id, rider_id, *, for_update=False):
        nonlocal calls
        assert for_update
        calls += 1
        if calls == 1:
            window = await original(self, trip_id, rider_id, for_update=True)
            first_locked.set()
            await asyncio.wait_for(release_first.wait(), timeout=5)
            return window
        second_waiting.set()
        return await original(self, trip_id, rider_id, for_update=True)

    monkeypatch.setattr(SqlRatingRepository, "window", contended_window)
    driver = asyncio.create_task(
        client.post(
            "/ratings",
            json=body(trip, people[1].id),
            headers=auth.headers(user_id=trip.driver_id),
        )
    )
    await asyncio.wait_for(first_locked.wait(), timeout=5)
    rider = asyncio.create_task(
        client.post(
            "/ratings",
            json=body(trip, trip.driver_id),
            headers=auth.headers(user_id=people[1].id),
        )
    )
    try:
        await asyncio.wait_for(second_waiting.wait(), timeout=5)
        assert not driver.done() and not rider.done()
    finally:
        release_first.set()
    responses = await asyncio.wait_for(asyncio.gather(driver, rider), timeout=5)
    assert [r.status_code for r in responses] == [201, 201]
    repo = SqlRatingRepository(session)
    assert len(await repo.visible_received([trip.driver_id, people[1].id], clock.now())) == 2
    window = await original(repo, trip.trip_id, people[1].id)
    for rating in await repo.visible_received([trip.driver_id, people[1].id], clock.now()):
        assert rating.visible_from(window, clock.now()) == clock.now()
    sibling = await original(repo, trip.trip_id, people[2].id)
    assert sibling.reveals_at == trip.completed_at + timedelta(hours=72)


async def test_database_uniqueness_does_not_depend_on_the_application_lock(context, session):
    from sqlalchemy.exc import IntegrityError

    from accounts.domain.ratings import Rating

    _, _, _, people, trip = context
    repo = SqlRatingRepository(session)
    first = Rating(trip.trip_id, trip.driver_id, people[1].id, 5, None, FIXED_NOW)
    await repo.add(first, people[1].id)
    await session.commit()
    with pytest.raises(IntegrityError, match="uq_ratings_trip_rater_ratee"):
        async with session.begin_nested():
            await repo.add(replace(first, id=uuid4()), people[1].id)
    assert await session.scalar(select(func.count()).select_from(ratings)) == 1
    # The same driver may still rate another rider on this occurrence.
    await repo.add(replace(first, id=uuid4(), ratee_id=people[2].id), people[2].id)
    assert await session.scalar(select(func.count()).select_from(ratings)) == 2


@pytest.mark.parametrize(
    "case,status,code",
    [
        ("driver", 409, "rating_closed"),
        ("rider", 409, "rating_closed"),
        ("outsider", 403, "not_on_trip"),
        ("no_show", 403, "not_on_trip"),
        ("riders", 403, "not_on_trip"),
        ("driver_self", 422, "cannot_rate_self"),
        ("rider_self", 422, "cannot_rate_self"),
    ],
)
async def test_historical_completion_errors_preserve_eligibility_and_self_validation(
    context,
    session,
    case,
    status,
    code,
):
    client, auth, _, people, trip = context
    historical = replace(trip, trip_id=uuid4(), direction=None)
    await RecordTripCompletion(SqlRatingRepository(session), SqlReputationRepository(session))(
        historical
    )
    await session.commit()
    driver, rider, sibling, no_show, outsider = people
    rater, ratee = {
        "driver": (driver.id, rider.id),
        "rider": (rider.id, driver.id),
        "outsider": (outsider.id, driver.id),
        "no_show": (driver.id, no_show.id),
        "riders": (rider.id, sibling.id),
        "driver_self": (driver.id, driver.id),
        "rider_self": (rider.id, rider.id),
    }[case]
    response = await client.post(
        "/ratings", json=body(historical, ratee), headers=auth.headers(user_id=rater)
    )
    assert response.status_code == status and response.json()["code"] == code
    assert await session.scalar(select(func.count()).select_from(ratings)) == 0
    assert (
        await session.scalar(
            select(func.count())
            .select_from(rating_windows)
            .where(rating_windows.c.trip_id == historical.trip_id)
        )
        == 0
    )
    pending = await client.get("/ratings/pending", headers=auth.headers(user_id=rater))
    assert pending.status_code == 200
    assert all(p["tripId"] != str(historical.trip_id) for p in pending.json()["items"])

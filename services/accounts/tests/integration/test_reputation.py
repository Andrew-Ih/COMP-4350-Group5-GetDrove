"""#168: real PostgreSQL profile totals, event counters and concurrency."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from accounts.adapters.api.dependencies import get_clock
from accounts.adapters.persistence.rating_repository import SqlRatingRepository
from accounts.adapters.persistence.reputation_repository import SqlReputationRepository
from accounts.adapters.persistence.tables import consumer as consumer_tables
from accounts.adapters.persistence.tables import rating_completions, rating_windows, reputation
from accounts.adapters.persistence.unit_of_work import SqlUnitOfWork
from accounts.adapters.persistence.user_repository import SqlUserRepository
from accounts.adapters.rating_events import register_rating_handlers
from accounts.application.late_cancellations import RecordDriverLateCancellation
from accounts.application.no_shows import RecordRiderNoShow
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
from trips.adapters.accounts import HTTPRiderProfileService


@pytest.fixture
async def context(session):
    people = [
        User.register(Email.parse(f"stats{i}@myumanitoba.ca"), "unused", f"Person{i}", "Private")
        for i in range(6)
    ]
    for person in people:
        await SqlUserRepository(session).add(person)
    await session.commit()
    app, auth, clock = create_app(), TestAuth(), FakeClock()
    auth.install(app)
    app.dependency_overrides[get_clock] = lambda: clock
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://accounts") as client:
        yield client, auth, clock, people
    await app.state.engine.dispose()


async def completed(session, people, *, driver=0, riders=(1,), direction="to_campus"):
    trip = CompletedTrip(
        uuid4(),
        people[driver].id,
        tuple(people[i].id for i in riders),
        FIXED_NOW,
        FIXED_NOW,
        direction,
    )
    await RecordTripCompletion(SqlRatingRepository(session), SqlReputationRepository(session))(trip)
    await session.commit()
    return trip


async def rate(context, trip, rater, ratee, stars):
    client, auth, _, people = context
    result = await client.post(
        "/ratings",
        json={
            "tripId": str(trip.trip_id),
            "rateeId": str(people[ratee].id),
            "stars": stars,
            "comment": "Private rating",
        },
        headers=auth.headers(user_id=people[rater].id),
    )
    assert result.status_code == 201, result.text
    return result.json()


async def profiles(context, index):
    client, auth, _, people = context
    result = await client.get(
        f"/users/{people[index].id}/profile", headers=auth.headers(user_id=people[0].id)
    )
    internal = await client.get("/internal/users", params={"ids": str(people[index].id)})
    assert result.status_code == internal.status_code == 200
    public, private = result.json(), internal.json()["users"][0]
    for field in ("rating", "ratingCount", "tripCount", "noShowCount"):
        assert public[field] == private[field]
    assert "Private rating" not in result.text + internal.text
    assert "email" not in private and "lastName" not in public
    return public


async def stored(session, user):
    return (await SqlReputationRepository(session).get_many([user.id]))[user.id]


async def test_unrated_users_have_null_rating_and_zero_counts(context, session):
    _, _, _, people = context
    public = await profiles(context, 1)
    assert (public["rating"], public["ratingCount"], public["tripCount"]) == (None, 0, 0)
    # Missing reputation is already the contractual all-zero representation.
    assert people[1].id not in await SqlReputationRepository(session).get_many([people[1].id])


async def test_no_shows_show_on_the_public_profile_and_internal_lookup(context, session):
    """#170: the count recorded from RiderNoShow reaches both views."""
    _, _, _, people = context
    for _ in range(2):
        await RecordRiderNoShow(SqlReputationRepository(session))(people[1].id)
    await session.commit()

    public = await profiles(context, 1)
    assert (public["noShowCount"], public["tripCount"]) == (2, 0)


async def test_late_cancellations_show_on_the_public_profile(context, session):
    """#134: the count recorded from DriverLateCancellation reaches the profile."""
    _, _, _, people = context
    await RecordDriverLateCancellation(SqlReputationRepository(session))(people[2].id)
    await session.commit()

    public = await profiles(context, 2)
    assert (public["lateCancellationCount"], public["noShowCount"]) == (1, 0)


async def test_time_release_updates_stored_and_both_api_views_without_new_activity(
    context, session
):
    _, _, clock, people = context
    trip = await completed(session, people)
    await rate(context, trip, 0, 1, 4)
    assert (await stored(session, people[1])).rating_count == 0
    clock.current += timedelta(hours=72, microseconds=-1)
    assert (await profiles(context, 1))["rating"] is None
    clock.current += timedelta(microseconds=1)
    public = await profiles(context, 1)
    assert (public["rating"], public["ratingCount"], public["tripCount"]) == (4, 1, 1)
    row = await stored(session, people[1])
    assert (row.rating_sum, row.rating_count, row.trip_count) == (4, 1, 1)
    # Trips' existing adapter calls the real internal API, triggering the same refresh.
    rider = (await HTTPRiderProfileService(context[0]).get_many([people[1].id]))[people[1].id]
    assert (rider.rating, rider.rating_count) == (4, 1)


async def test_reciprocal_release_updates_both_caches_without_revealing_a_sibling(context, session):
    _, _, clock, people = context
    trip = await completed(session, people, riders=(1, 2))
    await rate(context, trip, 0, 1, 5)
    await rate(context, trip, 0, 2, 1)
    clock.current += timedelta(hours=1)
    await rate(context, trip, 1, 0, 3)
    assert (await stored(session, people[0])).rating == 3
    assert (await stored(session, people[1])).rating == 5
    assert (await stored(session, people[2])).rating_count == 0
    assert (await profiles(context, 0))["rating"] == 3
    assert (await profiles(context, 1))["rating"] == 5
    assert (await profiles(context, 2))["rating"] is None


async def test_late_submission_and_multiple_ratings_have_accurate_average(context, session):
    _, _, clock, people = context
    trips = [await completed(session, people, driver=i) for i in (0, 2, 3)]
    clock.current += timedelta(days=4)
    for trip, driver, stars in zip(trips, (0, 2, 3), (5, 4, 4), strict=True):
        response = await rate(context, trip, driver, 1, stars)
        assert response["visibleFrom"] == response["createdAt"]
    row = await stored(session, people[1])
    assert (row.rating_sum, row.rating_count, row.rating, row.trip_count) == (13, 3, 4.33, 3)
    public = await profiles(context, 1)
    assert (public["rating"], public["ratingCount"], public["tripCount"]) == (4.33, 3, 3)
    rider = (await HTTPRiderProfileService(context[0]).get_many([people[1].id]))[people[1].id]
    assert (rider.rating, rider.rating_count) == (4.33, 3)


def consumer_for(session, redis, *, name="stats", batch_size=10):
    consumer = StreamConsumer(
        redis=redis,
        session_factory=async_sessionmaker(session.bind, expire_on_commit=False),
        group="accounts",
        streams=[stream_name("trips")],
        tables=consumer_tables,
        retry_after_ms=0,
        consumer_name=name,
        batch_size=batch_size,
    )
    register_rating_handlers(consumer)
    return consumer


def event_for(
    people, *, trip_id=None, direction="to_campus", statuses=((1, "picked_up"), (2, "no_show"))
):
    return EventEnvelope.wrap(
        TripCompleted(
            trip_id=trip_id or uuid4(),
            driver_id=people[0].id,
            departure_at=FIXED_NOW,
            completed_at=FIXED_NOW,
            direction=direction,
            passengers=[
                {"request_id": uuid4(), "rider_id": people[i].id, "status": status}
                for i, status in statuses
            ],
        ),
        producer="trips",
    )


async def send(redis, consumer, event):
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
    await consumer.process_once(block_ms=0)


async def test_completed_counters_follow_event_ids_not_trip_ids_and_include_historical(
    context, session, redis_url
):
    people = context[3]
    async with Redis.from_url(redis_url) as redis:
        await redis.flushdb()
        consumer = consumer_for(session, redis)
        await consumer.ensure_groups()
        first = event_for(people)
        await send(redis, consumer, first)
        await send(redis, consumer, first)
        assert (await stored(session, people[0])).trip_count == 1
        assert (await stored(session, people[1])).trip_count == 1
        assert people[2].id not in await SqlReputationRepository(session).get_many([people[2].id])
        distinct = first.model_copy(update={"event_id": uuid4()})
        await send(redis, consumer, distinct)
        assert (await stored(session, people[0])).trip_count == 2
        assert await session.scalar(select(func.count()).select_from(rating_completions)) == 1
        historical = event_for(people, direction=None, statuses=((2, "picked_up"), (1, "no_show")))
        historical = historical.model_copy(
            update={"payload": {k: v for k, v in historical.payload.items() if k != "direction"}}
        )
        await send(redis, consumer, historical)
        await send(redis, consumer, event_for(people, statuses=((1, "no_show"), (2, "no_show"))))
        await send(redis, consumer, event_for(people, statuses=()))
        # A malformed duplicate participant still counts once, including a driver in the roster.
        await send(
            redis,
            consumer,
            event_for(people, statuses=((1, "picked_up"), (1, "picked_up"), (0, "picked_up"))),
        )
        assert [(await stored(session, p)).trip_count for p in people[:3]] == [6, 3, 1]
        assert (
            await session.scalar(select(func.count()).select_from(consumer_tables.processed)) == 6
        )
        assert (
            await session.scalar(
                select(func.count())
                .select_from(rating_windows)
                .where(rating_windows.c.trip_id == historical.payload["tripId"])
            )
            == 0
        )
        assert (await profiles(context, 0))["tripCount"] == 6
        assert (await profiles(context, 2))["tripCount"] == 1


async def test_counter_failure_rolls_back_marker_snapshot_and_windows_then_retries_once(
    context, session, redis_url, monkeypatch
):
    people = context[3]
    async with Redis.from_url(redis_url) as redis:
        await redis.flushdb()
        consumer = consumer_for(session, redis)
        await consumer.ensure_groups()
        event = event_for(people)
        original = SqlReputationRepository.increment_completed

        async def failed(self, ids):
            await original(self, ids)
            raise RuntimeError("counter failure")

        with monkeypatch.context() as patch:
            patch.setattr(SqlReputationRepository, "increment_completed", failed)
            await send(redis, consumer, event)
        for table in (reputation, consumer_tables.processed, rating_completions, rating_windows):
            assert await session.scalar(select(func.count()).select_from(table)) == 0
        await consumer.process_once(block_ms=0)
        await send(redis, consumer, event)
        assert (await stored(session, people[0])).trip_count == 1
        assert (await stored(session, people[1])).trip_count == 1
        assert (
            await session.scalar(select(func.count()).select_from(consumer_tables.processed)) == 1
        )


async def test_concurrent_events_cannot_lose_completed_counts(context, session, redis_url):
    people = context[3]
    async with Redis.from_url(redis_url) as redis:
        await redis.flushdb()
        consumers = [
            consumer_for(session, redis, name=name, batch_size=1) for name in ("one", "two")
        ]
        await consumers[0].ensure_groups()
        for _ in range(2):
            await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event_for(people).to_json()})
        await asyncio.gather(*(c.process_once(block_ms=0) for c in consumers))
        assert (await stored(session, people[0])).trip_count == 2
        assert (await stored(session, people[1])).trip_count == 2
        assert (
            await session.scalar(select(func.count()).select_from(consumer_tables.processed)) == 2
        )


async def test_concurrent_visible_ratings_and_profile_refresh_preserve_all_totals(context, session):
    _, _, clock, people = context
    first, second = await completed(session, people), await completed(session, people, driver=2)
    clock.current += timedelta(days=4)
    # Separate public/internal requests may legitimately straddle a concurrent
    # commit. Compare their values only after the writers have completed.
    results = await asyncio.gather(
        rate(context, first, 0, 1, 5),
        rate(context, second, 2, 1, 1),
        context[0].get("/internal/users", params={"ids": str(people[1].id)}),
    )
    assert results[2].status_code == 200
    row = await stored(session, people[1])
    assert (row.rating_sum, row.rating_count, row.rating, row.trip_count) == (6, 2, 3, 2)
    assert (await profiles(context, 1))["rating"] == 3


async def test_counter_increment_and_read_refresh_preserve_other_fields(context, session):
    _, _, clock, people = context
    await session.execute(insert(reputation).values(user_id=people[1].id, no_show_count=2))
    await session.commit()
    trip = await completed(session, people)
    await rate(context, trip, 0, 1, 4)
    clock.current += timedelta(hours=72)
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)

    async def count():
        async with SqlUnitOfWork(sessions) as uow:
            await RecordTripCompletion(uow.ratings, uow.reputation)(replace(trip, trip_id=uuid4()))
            await uow.commit()

    _, response = await asyncio.gather(
        count(), context[0].get("/internal/users", params={"ids": str(people[1].id)})
    )
    assert response.status_code == 200
    assert (await profiles(context, 1))["rating"] == 4
    row = await stored(session, people[1])
    assert (row.rating_sum, row.rating_count, row.trip_count, row.no_show_count) == (4, 1, 2, 2)


async def test_clock_is_sampled_after_profile_refresh_lock(context, session, monkeypatch):
    _, _, clock, people = context
    trip = await completed(session, people)
    await rate(context, trip, 0, 1, 4)
    clock.current += timedelta(hours=72, microseconds=-1)
    # Force a changed refresh: unchanged reads correctly avoid locks entirely.
    await session.execute(
        update(reputation)
        .where(reputation.c.user_id == people[1].id)
        .values(rating_sum=5, rating_count=1)
    )
    await session.commit()
    waiting = asyncio.Event()
    original = SqlReputationRepository.lock_many

    async def observed(self, ids):
        waiting.set()
        await original(self, ids)

    sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    async with sessions() as holder:
        await original(SqlReputationRepository(holder), [people[1].id])
        monkeypatch.setattr(SqlReputationRepository, "lock_many", observed)
        request = asyncio.create_task(profiles(context, 1))
        try:
            await asyncio.wait_for(waiting.wait(), timeout=5)
            assert not request.done()
            clock.current += timedelta(microseconds=1)
        finally:
            await holder.rollback()
        public = await asyncio.wait_for(request, timeout=5)
    assert public["rating"] == 4 and (await stored(session, people[1])).rating_count == 1


async def test_rating_window_and_cached_totals_roll_back_together(context, session, monkeypatch):
    people = context[3]
    trip = await completed(session, people)
    await rate(context, trip, 0, 1, 5)
    original = SqlReputationRepository.save_rating_totals

    async def fail_after_refresh(self, totals):
        await original(self, totals)
        raise RuntimeError("aggregate failure")

    with monkeypatch.context() as patch:
        patch.setattr(SqlReputationRepository, "save_rating_totals", fail_after_refresh)
        with pytest.raises(RuntimeError, match="aggregate failure"):
            await rate(context, trip, 1, 0, 3)
    assert (await stored(session, people[0])).rating_count == 0
    assert (await stored(session, people[1])).rating_count == 0
    window = await SqlRatingRepository(session).window(trip.trip_id, people[1].id)
    assert window.reveals_at == trip.completed_at + timedelta(hours=72)
    assert await SqlRatingRepository(session).find(trip.trip_id, people[1].id, people[0].id) is None
    await rate(context, trip, 1, 0, 3)
    assert (await stored(session, people[0])).rating == 3
    assert (await stored(session, people[1])).rating == 5


@pytest.mark.parametrize("existing_row", [False, True])
async def test_unchanged_profile_reads_do_not_write_or_lock_reputation(
    context, session, existing_row
):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    if existing_row:
        await completed(session, context[3])
    statements = []

    def record(conn, cursor, statement, parameters, query_context, executemany):
        if "accounts.reputation" in statement.lower():
            statements.append(statement.upper())

    event.listen(Engine, "before_cursor_execute", record)
    try:
        await profiles(context, 1)
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    assert not any(
        sql.lstrip().startswith(("INSERT", "UPDATE", "DELETE")) or "FOR UPDATE" in sql
        for sql in statements
    )
    if not existing_row:
        assert await session.scalar(select(func.count()).select_from(reputation)) == 0


async def test_internal_batch_query_count_is_constant(context, session):
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    client, _, clock, people = context
    trip = await completed(session, people, riders=(1, 2, 3, 4, 5))
    clock.current += timedelta(days=4)
    for index in range(1, 6):
        await rate(context, trip, 0, index, index)
    calls = []

    def record(conn, cursor, statement, parameters, query_context, executemany):
        calls.append(statement)

    event.listen(Engine, "before_cursor_execute", record)
    try:
        counts = []
        for users in ([people[0]], people):
            calls.clear()
            response = await client.get(
                "/internal/users", params=[("ids", str(p.id)) for p in users]
            )
            assert response.status_code == 200
            assert len(response.json()["users"]) == len(users)
            counts.append(len(calls))
    finally:
        event.remove(Engine, "before_cursor_execute", record)
    assert counts[0] == counts[1]
    assert counts[0] <= 5  # bounded batch reads, independent of user/rating count


async def test_only_changed_totals_update_the_reputation_row_version(context, session):
    from sqlalchemy import text

    _, _, clock, people = context
    trip = await completed(session, people)
    await rate(context, trip, 0, 1, 4)

    async def version():
        return (
            await session.execute(
                text(
                    "SELECT xmin::text, ctid::text, updated_at "
                    "FROM accounts.reputation WHERE user_id=:id"
                ),
                {"id": people[1].id},
            )
        ).one()

    before = await version()
    await profiles(context, 1)
    assert await version() == before
    clock.current += timedelta(hours=72)
    assert (await profiles(context, 1))["rating"] == 4
    changed = await version()
    assert changed[0] != before[0]
    await profiles(context, 1)
    assert await version() == changed


async def test_opposite_role_submissions_counter_and_batch_read_do_not_deadlock(context, session):
    _, _, clock, people = context
    first = await completed(session, people)
    second = await completed(session, people, driver=1, riders=(0,))
    clock.current += timedelta(days=4)
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)

    async def increment():
        async with SqlUnitOfWork(sessions) as uow:
            await RecordTripCompletion(uow.ratings, uow.reputation)(replace(first, trip_id=uuid4()))
            await uow.commit()

    result = await asyncio.wait_for(
        asyncio.gather(
            rate(context, first, 0, 1, 5),
            rate(context, second, 1, 0, 3),
            increment(),
            context[0].get("/internal/users", params=[("ids", str(people[i].id)) for i in (1, 0)]),
        ),
        timeout=10,
    )
    assert result[3].status_code == 200
    stats = await SqlReputationRepository(session).get_many([people[0].id, people[1].id])
    assert (
        stats[people[0].id].rating,
        stats[people[0].id].rating_count,
        stats[people[0].id].trip_count,
    ) == (3, 1, 3)
    assert (
        stats[people[1].id].rating,
        stats[people[1].id].rating_count,
        stats[people[1].id].trip_count,
    ) == (5, 1, 3)


async def test_existing_safety_fields_are_not_changed_by_rating_refresh(context, session):
    client, _, clock, people = context
    await session.execute(insert(reputation).values(user_id=people[1].id, no_show_count=2))
    await session.commit()
    trip = await completed(session, people)
    clock.current += timedelta(days=4)
    await rate(context, trip, 0, 1, 5)
    public = await profiles(context, 1)
    internal = (await client.get("/internal/users", params={"ids": str(people[1].id)})).json()[
        "users"
    ][0]
    assert (await stored(session, people[1])).no_show_count == internal["noShowCount"] == 2
    # #134 owns this existing public-contract placeholder; #168 does not count it.
    assert public["lateCancellationCount"] == 0
    assert (public["rating"], public["ratingCount"], public["tripCount"]) == (5, 1, 1)

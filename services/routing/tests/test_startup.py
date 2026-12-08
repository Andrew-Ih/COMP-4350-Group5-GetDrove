"""Routing's startup and shutdown (#437): the real lifespan against PostgreSQL and Redis.

Every other test hands the app its dependencies directly, so nothing else runs the code that
builds them when the service starts. OSRM and the geocoder point at addresses that are never
called: starting doesn't contact them.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from events import EventEnvelope
from events.catalog import RequestDeclined
from events.streams import ENVELOPE_FIELD, stream_name
from routing.infrastructure import main

pytestmark = pytest.mark.usefixtures("routing_database")

OSRM_CAR, OSRM_FOOT = "http://osrm-car.test:5000", "http://osrm-foot.test:5000"


@pytest.fixture
async def redis(redis_url: str, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Redis]:
    """The service's settings, and a Redis with no streams or plans from other tests."""
    monkeypatch.setenv("ROUTING_REDIS_URL", redis_url)
    monkeypatch.setenv("ROUTING_OSRM_CAR_URL", OSRM_CAR)
    monkeypatch.setenv("ROUTING_OSRM_FOOT_URL", OSRM_FOOT)
    client = Redis.from_url(redis_url)
    await client.flushdb()
    yield client
    await client.flushdb()
    await client.aclose()


async def test_the_service_starts_answers_and_closes_what_it_opened(redis: Redis) -> None:
    app = main.create_app()

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            health = await client.get("/health")
        async with app.state.session_factory() as session:
            database = (await session.execute(text("SELECT 1"))).scalar_one()
        car, foot = app.state.osrm_car_client, app.state.osrm_foot_client

        assert health.json() == {"status": "ok", "service": "routing"}
        assert database == 1
        assert str(car.base_url).rstrip("/") == OSRM_CAR
        assert str(foot.base_url).rstrip("/") == OSRM_FOOT
        # The consumer joins its group on both streams it reads.
        for stream in (stream_name("trips"), stream_name("payments")):
            await _until(lambda s=stream: _has_group(redis, s, "routing"))

    assert car.is_closed and foot.is_closed


async def test_events_reach_the_handlers_through_the_consumer_it_starts(redis: Redis) -> None:
    """A declined request frees the trip's cached detour plans, so the next quote is worked
    out again: published to the real stream and handled by the consumer startup runs."""
    trip_id = uuid4()
    app = main.create_app()

    async with app.router.lifespan_context(app):
        await app.state.detour_plans.put(trip_id, "plan", [[0.0, 60.0], [60.0, 0.0]])
        entry = f"routing:detour:{trip_id}:plan"
        assert await redis.exists(entry) == 1

        declined = RequestDeclined(
            request_id=uuid4(),
            trip_id=trip_id,
            rider_id=uuid4(),
            driver_id=uuid4(),
            was_accepted=False,
        )
        envelope = EventEnvelope.wrap(declined, producer="trips")
        await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: envelope.to_json()})

        # Checked in Redis itself: the cache reads a slow Redis as "no plan", which would
        # pass this test without the event being handled.
        await _until(lambda: _gone(redis, entry))


async def test_a_consumer_that_stops_with_an_error_is_logged_and_shutdown_still_closes_up(
    redis: Redis, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Quotes keep working without the consumer, so the service stays up but says so loudly.
    Shutting down afterwards doesn't raise its error again, and still closes both Redis
    connections and the database pool."""
    closed: list[str] = []

    async def broken(self: object, stop: asyncio.Event) -> None:
        raise RuntimeError("lost the connection to Redis")

    def recording(
        name: str, close: Callable[..., Awaitable[None]]
    ) -> Callable[..., Awaitable[None]]:
        async def wrapper(self: object, *args: object, **kwargs: object) -> None:
            closed.append(name)
            await close(self, *args, **kwargs)

        return wrapper

    monkeypatch.setattr(main.StreamConsumer, "run", broken)
    monkeypatch.setattr(main.Redis, "aclose", recording("redis", main.Redis.aclose))
    monkeypatch.setattr(AsyncEngine, "dispose", recording("database", AsyncEngine.dispose))
    app = main.create_app()

    with caplog.at_level(logging.ERROR, logger=main.logger.name):
        async with app.router.lifespan_context(app):
            await _until(lambda: _logged(caplog, "Event consumer stopped"))

    assert sorted(closed) == ["database", "redis", "redis"]


async def _has_group(redis: Redis, stream: str, group: str) -> bool:
    if not await redis.exists(stream):
        return False
    return any(g["name"].decode() == group for g in await redis.xinfo_groups(stream))


async def _gone(redis: Redis, key: str) -> bool:
    return await redis.exists(key) == 0


async def _logged(caplog: pytest.LogCaptureFixture, message: str) -> bool:
    return any(message in record.getMessage() for record in caplog.records)


async def _until(check: Callable[[], Awaitable[bool]], seconds: float = 10) -> None:
    """Waits for something the service does in the background, failing after ``seconds``."""
    for _ in range(int(seconds / 0.05)):
        if await check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"Still not true after {seconds} s")

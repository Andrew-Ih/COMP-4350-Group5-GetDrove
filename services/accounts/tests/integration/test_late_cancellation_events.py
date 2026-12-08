"""``DriverLateCancellation`` from Trips counts once per cancellation, through the real
consumer (#134)."""

from datetime import timedelta
from uuid import uuid4

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from accounts.adapters.persistence.reputation_repository import SqlReputationRepository
from accounts.adapters.persistence.tables import consumer as consumer_tables
from accounts.adapters.persistence.user_repository import SqlUserRepository
from accounts.adapters.reputation_events import register_reputation_handlers
from accounts.domain.email import Email
from accounts.domain.user import User
from accounts.testing import FIXED_NOW
from events import EventEnvelope, stream_name
from events.catalog import DriverLateCancellation
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD


async def test_a_late_cancellation_counts_once_per_event(session, redis_url):
    redis = Redis.from_url(redis_url)
    await redis.flushdb()
    consumer = StreamConsumer(
        redis=redis,
        session_factory=async_sessionmaker(session.bind, expire_on_commit=False),
        group="accounts",
        streams=[stream_name("trips")],
        tables=consumer_tables,
        retry_after_ms=0,
    )
    register_reputation_handlers(consumer)
    await consumer.ensure_groups()
    driver = User.register(Email.parse("latedriver@myumanitoba.ca"), "unused", "Late", "Driver")
    await SqlUserRepository(session).add(driver)
    await session.commit()

    def late_cancellation() -> EventEnvelope:
        payload = DriverLateCancellation(
            trip_id=uuid4(),
            driver_id=driver.id,
            departure_at=FIXED_NOW,
            cancelled_at=FIXED_NOW - timedelta(minutes=30),
        )
        return EventEnvelope.wrap(payload, producer="trips")

    first = late_cancellation()
    # The same event delivered twice (an outbox retry) counts once.
    for event in (first, first):
        await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
    await consumer.process_once(block_ms=0)
    reputations = await SqlReputationRepository(session).get_many([driver.id])
    assert reputations[driver.id].late_cancellation_count == 1

    # Another late cancellation, of another trip, adds one more.
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: late_cancellation().to_json()})
    await consumer.process_once(block_ms=0)
    session.expire_all()
    reputation = (await SqlReputationRepository(session).get_many([driver.id]))[driver.id]
    assert (reputation.late_cancellation_count, reputation.no_show_count) == (2, 0)
    await redis.aclose()

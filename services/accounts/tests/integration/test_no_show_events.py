"""``RiderNoShow`` from Trips counts once per no-show, through the real consumer (#170)."""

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
from events.catalog import RiderNoShow
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD


async def test_rider_no_show_counts_once_per_event(session, redis_url):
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
    rider, driver = (
        User.register(Email.parse(f"noshow{i}@myumanitoba.ca"), "unused", "No", "Show")
        for i in range(2)
    )
    for user in (rider, driver):
        await SqlUserRepository(session).add(user)
    await session.commit()

    def no_show() -> EventEnvelope:
        payload = RiderNoShow(
            trip_id=uuid4(),
            request_id=uuid4(),
            rider_id=rider.id,
            driver_id=driver.id,
            departure_at=FIXED_NOW,
            marked_at=FIXED_NOW,
        )
        return EventEnvelope.wrap(payload, producer="trips")

    first = no_show()
    # The same event delivered twice (an outbox retry) counts once.
    for event in (first, first):
        await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
    await consumer.process_once(block_ms=0)
    reputations = await SqlReputationRepository(session).get_many([rider.id, driver.id])
    assert reputations[rider.id].no_show_count == 1
    assert driver.id not in reputations  # the driver's record is untouched

    # A second no-show, on another trip, adds one more.
    await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: no_show().to_json()})
    await consumer.process_once(block_ms=0)
    session.expire_all()
    reputations = await SqlReputationRepository(session).get_many([rider.id])
    assert reputations[rider.id].no_show_count == 2
    assert reputations[rider.id].trip_count == 0
    await redis.aclose()

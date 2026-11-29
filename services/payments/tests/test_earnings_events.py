"""PaymentCaptured to earnings entries with a real database and Redis (#163)."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from events import EventEnvelope, stream_name
from events.catalog import PaymentCaptured
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD
from payments.adapters.earnings_events import record_capture, register_earnings_handlers
from payments.adapters.hold_events import register_hold_handlers
from payments.adapters.persistence.tables import consumer as tables
from payments.adapters.persistence.tables import earnings_entries

CAPTURED_AT = datetime(2026, 7, 8, 15, 0, tzinfo=UTC)  # a Wednesday


def captured(amount_cents: int = 625, reason: str = "trip_completed") -> EventEnvelope:
    return EventEnvelope.wrap(
        PaymentCaptured(
            payment_id=uuid4(),
            trip_id=uuid4(),
            request_id=uuid4(),
            rider_id=uuid4(),
            driver_id=uuid4(),
            amount_cents=amount_cents,
            currency="CAD",
            reason=reason,  # type: ignore[arg-type]
            captured_at=CAPTURED_AT,
        ),
        producer="payments",
        correlation_id=str(uuid4()),
    )


@pytest.fixture
async def sessions(payments_database: str):
    engine = create_async_engine(payments_database, hide_parameters=True)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


async def deliver(sessions: async_sessionmaker[AsyncSession], event: EventEnvelope) -> None:
    async with sessions() as session, session.begin():
        await record_capture(event, session)


async def entries_for(sessions: async_sessionmaker[AsyncSession], payment_id: UUID):
    async with sessions() as session:
        rows = await session.execute(
            select(earnings_entries).where(earnings_entries.c.payment_id == payment_id)
        )
        return list(rows.mappings())


@pytest.mark.parametrize("reason", ["trip_completed", "no_show"])
async def test_a_capture_becomes_one_pending_entry_for_the_driver(sessions, reason) -> None:
    event = captured(reason=reason)
    data = event.payload_as(PaymentCaptured)

    await deliver(sessions, event)

    [entry] = await entries_for(sessions, data.payment_id)
    assert (entry["driver_id"], entry["trip_id"], entry["request_id"], entry["rider_id"]) == (
        data.driver_id,
        data.trip_id,
        data.request_id,
        data.rider_id,
    )
    assert (entry["amount_cents"], entry["currency"], entry["reason"]) == (625, "CAD", reason)
    assert entry["captured_at"] == CAPTURED_AT
    assert entry["status"] == "PENDING"
    assert entry["settled_at"] is None
    assert entry["settles_on"] == date(2026, 7, 13)  # the Monday after


async def test_the_same_capture_republished_is_recorded_once(sessions) -> None:
    event = captured()
    payment_id = event.payload_as(PaymentCaptured).payment_id

    await deliver(sessions, event)
    # Same charge, new event ID: processed_events can't tell, the payment ID can.
    await deliver(sessions, event.model_copy(update={"event_id": uuid4()}))

    assert len(await entries_for(sessions, payment_id)) == 1


async def test_a_capture_of_nothing_records_nothing(sessions) -> None:
    event = captured(amount_cents=0)

    await deliver(sessions, event)

    assert await entries_for(sessions, event.payload_as(PaymentCaptured).payment_id) == []


async def test_the_consumer_reads_payments_own_stream_once_per_event(
    sessions, payments_redis: str
) -> None:
    event = captured()
    payment_id = event.payload_as(PaymentCaptured).payment_id
    redis = Redis.from_url(payments_redis)
    group = f"payments-earnings-{uuid4()}"
    try:
        # Delivered twice, as Redis may after a crash.
        for _ in range(2):
            await redis.xadd(stream_name("payments"), {ENVELOPE_FIELD: event.to_json()})
        # Wired as in main.py: the hold handlers and the earnings handler on one consumer.
        consumer = StreamConsumer(
            redis=redis,
            session_factory=sessions,
            group=group,
            streams=[stream_name("trips"), stream_name("payments")],
            tables=tables,
        )
        register_hold_handlers(consumer)
        register_earnings_handlers(consumer)
        await consumer.ensure_groups()
        await consumer.process_once(block_ms=1)

        assert len(await entries_for(sessions, payment_id)) == 1
        async with sessions() as session:
            processed = await session.execute(
                select(tables.processed).where(tables.processed.c.event_id == event.event_id)
            )
            assert processed.first() is not None
        assert (await redis.xpending(stream_name("payments"), group))["pending"] == 0
    finally:
        await redis.aclose()

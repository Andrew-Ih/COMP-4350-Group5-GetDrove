"""Database rollback and concurrent completion deliveries use one provider operation."""

import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from events import EventEnvelope, stream_name
from events.catalog import PassengerOutcome, RequestAccepted, TripCompleted
from events.consumer import StreamConsumer
from events.outbox import OutboxPublisher
from events.streams import ENVELOPE_FIELD
from payments.adapters.completion_events import register_completion_handler
from payments.adapters.hold_events import OutboxHoldEvents, schedule_accepted
from payments.adapters.persistence.holds import SQLAlchemyHolds
from payments.adapters.persistence.tables import consumer as tables
from payments.adapters.persistence.tables import outbox
from payments.application.completed_trips import CaptureCompletedTrip
from payments.application.holds import HoldPayments
from payments.application.ports import PaymentIntentResult, PaymentIntentStatus
from payments.domain.holds import HoldStatus, SavedPaymentCard
from payments.infrastructure.hold_worker import HoldWorker
from services.payments.tests.test_hold_pipeline import NOW, accepted


async def test_parallel_completion_and_rollback(payments_database, monkeypatch):
    engine = create_async_engine(payments_database, hide_parameters=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    gateway, cards = AsyncMock(), AsyncMock()
    cards.for_rider.return_value = SavedPaymentCard("cus_fake", "pm_fake")
    gateway.authorize.return_value = PaymentIntentResult(
        "pi_complete", PaymentIntentStatus.REQUIRES_CAPTURE
    )
    operations = {}

    async def capture(*, payment_intent_id, idempotency_key):
        operations.setdefault(
            idempotency_key, PaymentIntentResult(payment_intent_id, PaymentIntentStatus.SUCCEEDED)
        )
        return operations[idempotency_key]

    gateway.capture.side_effect = capture
    worker = HoldWorker(sessions, cards, gateway)
    event = accepted()
    data = event.payload_as(RequestAccepted)
    completed = TripCompleted(
        trip_id=data.trip_id,
        driver_id=data.driver_id,
        departure_at=data.departure_at,
        completed_at=NOW,
        passengers=[
            PassengerOutcome(request_id=data.request_id, rider_id=data.rider_id, status="picked_up")
        ],
    )

    async def deliver():
        async with sessions() as session, session.begin():
            publisher = OutboxPublisher(
                session, outbox, producer="payments", correlation_id=event.correlation_id
            )
            await CaptureCompletedTrip(
                HoldPayments(SQLAlchemyHolds(session), gateway, OutboxHoldEvents(publisher)),
                publisher,
            )(completed)

    try:
        async with sessions() as session, session.begin():
            await schedule_accepted(event, session)
        await worker.process(data.request_id, now=event.occurred_at)
        original_publish = OutboxPublisher.publish

        async def crash(self, payload):
            await original_publish(self, payload)
            raise RuntimeError("crash after capture and outbox insertion")

        with monkeypatch.context() as patch:
            patch.setattr(OutboxPublisher, "publish", crash)
            with pytest.raises(RuntimeError, match="crash"):
                await deliver()
        async with sessions() as session:
            assert (
                await SQLAlchemyHolds(session).get(data.request_id)
            ).status is HoldStatus.AUTHORIZED
        await asyncio.gather(deliver(), deliver())
        assert len(operations) == 1
        assert gateway.capture.await_count == 2  # failed DB transaction + successful retry
        async with sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(outbox).where(
                            outbox.c.type == "PaymentCaptured",
                            outbox.c.envelope["payload"]["requestId"].astext
                            == str(data.request_id),
                        )
                    )
                )
                .mappings()
                .all()
            )
        assert len(rows) == 1
        assert rows[0]["envelope"]["correlationId"] == event.correlation_id
    finally:
        await engine.dispose()


async def test_completion_consumer_registration_and_duplicate_ids(
    payments_database, payments_redis
):
    from redis.asyncio import Redis

    engine = create_async_engine(payments_database, hide_parameters=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(payments_redis, socket_timeout=10)
    gateway = AsyncMock()
    # Empty completions exercise the real handler and deduplication without holds.
    envelope = EventEnvelope.wrap(
        TripCompleted(
            trip_id=uuid4(), driver_id=uuid4(), departure_at=NOW, completed_at=NOW, passengers=[]
        ),
        producer="trips",
    )
    try:
        consumer = StreamConsumer(
            redis=redis,
            session_factory=sessions,
            group=f"completion-{uuid4()}",
            streams=[stream_name("trips")],
            tables=tables,
        )
        register_completion_handler(consumer, gateway)
        await consumer.ensure_groups()
        for event in (envelope, envelope):
            await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
        await consumer.process_once(block_ms=1)
        gateway.capture.assert_not_awaited()
    finally:
        await redis.aclose()
        await engine.dispose()

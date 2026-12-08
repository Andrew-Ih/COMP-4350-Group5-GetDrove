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

    async def retrieve(*, payment_intent_id):
        return next(
            (v for v in operations.values() if v.id == payment_intent_id),
            PaymentIntentResult(payment_intent_id, PaymentIntentStatus.REQUIRES_CAPTURE),
        )

    gateway.retrieve_payment_intent.side_effect = retrieve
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
        assert gateway.capture.await_count == 1  # recovery reads succeeded provider state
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
        register_completion_handler(consumer, gateway, sessions)
        await consumer.ensure_groups()
        for event in (envelope, envelope):
            await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: event.to_json()})
        await consumer.process_once(block_ms=1)
        gateway.capture.assert_not_awaited()
    finally:
        await redis.aclose()
        await engine.dispose()


async def test_multi_rider_failure_commits_successes_and_replays_only_failed_rider(
    payments_database, payments_redis
):
    from redis.asyncio import Redis

    from payments.application.ports import PaymentDeclinedError
    from payments.domain.holds import PaymentHold

    engine = create_async_engine(payments_database, hide_parameters=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(payments_redis, socket_timeout=10)
    gateway = AsyncMock()
    trip, driver = uuid4(), uuid4()
    requests = sorted([uuid4() for _ in range(3)])
    holds = [
        PaymentHold(
            request_id=request,
            trip_id=trip,
            rider_id=uuid4(),
            driver_id=driver,
            amount_cents=625,
            currency="CAD",
            departure_at=NOW,
            authorize_at=NOW,
            status=HoldStatus.AUTHORIZED,
            stripe_id=f"pi_partial_{request}",
        )
        for request in requests
    ]
    provider_states = {h.stripe_id: PaymentIntentStatus.REQUIRES_CAPTURE for h in holds}
    broken = holds[1].stripe_id
    fail = True

    async def retrieve(*, payment_intent_id):
        return PaymentIntentResult(payment_intent_id, provider_states[payment_intent_id])

    async def capture(*, payment_intent_id, idempotency_key):
        if fail and payment_intent_id == broken:
            raise PaymentDeclinedError("permanent provider failure")
        provider_states[payment_intent_id] = PaymentIntentStatus.SUCCEEDED
        return PaymentIntentResult(payment_intent_id, PaymentIntentStatus.SUCCEEDED)

    gateway.retrieve_payment_intent.side_effect = retrieve
    gateway.capture.side_effect = capture
    envelope = EventEnvelope.wrap(
        TripCompleted(
            trip_id=trip,
            driver_id=driver,
            departure_at=NOW,
            completed_at=NOW,
            passengers=[
                PassengerOutcome(request_id=h.request_id, rider_id=h.rider_id, status="picked_up")
                for h in holds
            ],
        ),
        producer="trips",
        correlation_id=str(uuid4()),
    )
    consumer = StreamConsumer(
        redis=redis,
        session_factory=sessions,
        group=f"partial-{uuid4()}",
        streams=[stream_name("trips")],
        tables=tables,
        max_attempts=1,
    )
    register_completion_handler(consumer, gateway, sessions)
    try:
        async with sessions() as session, session.begin():
            for hold in holds:
                repository = SQLAlchemyHolds(session)
                await repository.schedule(hold)
                await repository.save(hold)
        await consumer.ensure_groups()
        await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: envelope.to_json()})
        await consumer.process_once(block_ms=1)
        async with sessions() as session:
            states = [(await SQLAlchemyHolds(session).get(h.request_id)).status for h in holds]
            assert states == [HoldStatus.CAPTURED, HoldStatus.AUTHORIZED, HoldStatus.CAPTURED]
            assert (
                await session.execute(
                    select(tables.failed).where(tables.failed.c.event_id == envelope.event_id)
                )
            ).first() is not None
            assert (
                await session.execute(
                    select(tables.processed).where(tables.processed.c.event_id == envelope.event_id)
                )
            ).first() is None
            rows = (
                (
                    await session.execute(
                        select(outbox).where(
                            outbox.c.type == "PaymentCaptured",
                            outbox.c.envelope["payload"]["tripId"].astext == str(trip),
                        )
                    )
                )
                .mappings()
                .all()
            )
            assert len(rows) == 2
        assert gateway.capture.await_count == 3  # includes the rider after the failure
        fail = False
        # Replay the same parked envelope after operator recovery.
        await redis.xadd(stream_name("trips"), {ENVELOPE_FIELD: envelope.to_json()})
        await consumer.process_once(block_ms=1)
        assert gateway.capture.await_count == 4  # only the failed rider is attempted
        async with sessions() as session:
            states = [(await SQLAlchemyHolds(session).get(h.request_id)).status for h in holds]
            assert all(state is HoldStatus.CAPTURED for state in states)
            rows = (
                (
                    await session.execute(
                        select(outbox).where(
                            outbox.c.type == "PaymentCaptured",
                            outbox.c.envelope["payload"]["tripId"].astext == str(trip),
                        )
                    )
                )
                .mappings()
                .all()
            )
            assert len(rows) == 3
            assert {row["envelope"]["payload"]["requestId"] for row in rows} == {
                str(h.request_id) for h in holds
            }
    finally:
        await redis.aclose()
        await engine.dispose()

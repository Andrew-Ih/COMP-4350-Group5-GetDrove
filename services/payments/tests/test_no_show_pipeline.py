"""No-show recovery with real consumer transactions, Redis and earnings (#155)."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from events import EventEnvelope, stream_name
from events.catalog import PassengerOutcome, RequestAccepted, RiderNoShow, TripCompleted
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD
from payments.adapters.completion_events import register_completion_handler
from payments.adapters.earnings_events import register_earnings_handlers
from payments.adapters.hold_events import register_no_show_handler, schedule_accepted
from payments.adapters.persistence.holds import SQLAlchemyHolds
from payments.adapters.persistence.tables import consumer as tables
from payments.adapters.persistence.tables import earnings_entries, outbox
from payments.application.ports import PaymentIntentResult, PaymentIntentStatus
from payments.domain.holds import HoldStatus, SavedPaymentCard
from payments.infrastructure.hold_worker import HoldWorker
from services.payments.tests.test_hold_pipeline import accepted


@pytest.mark.parametrize("percentage", [100, 50, 0])
async def test_no_show_recovers_rollback_and_completion_never_charges_again(
    payments_database, payments_redis, monkeypatch, percentage
):
    engine = create_async_engine(payments_database, hide_parameters=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(payments_redis, socket_timeout=10)
    gateway, cards = AsyncMock(), AsyncMock()
    cards.for_rider.return_value = SavedPaymentCard("cus_fake", "pm_fake")
    intent_id = f"pi_no_show_{uuid4().hex}"
    state = PaymentIntentResult(intent_id, PaymentIntentStatus.REQUIRES_CAPTURE)
    gateway.authorize.return_value = state
    original_time = datetime.now(UTC).replace(microsecond=0)
    amount = (625 * percentage + 50) // 100
    keys = {}

    async def retrieve(*, payment_intent_id):
        assert payment_intent_id == intent_id
        return state

    async def capture(*, payment_intent_id, idempotency_key, amount_cents=None):
        nonlocal state
        # An empty key cache after the rollback must not lead to another capture.
        assert state.status is PaymentIntentStatus.REQUIRES_CAPTURE
        assert amount_cents == amount
        state = PaymentIntentResult(
            intent_id,
            PaymentIntentStatus.SUCCEEDED,
            amount_received=amount_cents,
            currency="CAD",
            captured_at=original_time,
        )
        keys[idempotency_key] = state
        return state

    async def cancel(*, payment_intent_id, idempotency_key):
        nonlocal state
        assert state.status is PaymentIntentStatus.REQUIRES_CAPTURE
        state = PaymentIntentResult(intent_id, PaymentIntentStatus.CANCELED)
        return state

    gateway.retrieve_payment_intent.side_effect = retrieve
    gateway.capture.side_effect = capture
    gateway.cancel.side_effect = cancel
    accepted_event = accepted()
    data = accepted_event.payload_as(RequestAccepted)
    event = EventEnvelope.wrap(
        RiderNoShow(
            trip_id=data.trip_id,
            request_id=data.request_id,
            rider_id=data.rider_id,
            driver_id=data.driver_id,
            departure_at=data.departure_at,
            marked_at=original_time,
        ),
        producer="trips",
        correlation_id=str(uuid4()),
    )
    group = f"no-show-{uuid4()}"
    trips_stream = f"{stream_name('trips')}:{group}"
    payments_stream = f"{stream_name('payments')}:{group}"

    def consumer(policy):
        result = StreamConsumer(
            redis=redis,
            session_factory=sessions,
            group=group,
            streams=[trips_stream, payments_stream],
            tables=tables,
            max_attempts=1,
        )
        register_no_show_handler(result, gateway, policy)
        register_completion_handler(result, gateway, sessions)
        register_earnings_handlers(result)
        return result

    try:
        async with sessions() as session, session.begin():
            await schedule_accepted(accepted_event, session)
        await HoldWorker(sessions, cards, gateway).process(
            data.request_id, now=accepted_event.occurred_at
        )
        original_save = SQLAlchemyHolds.save

        async def crash_after_provider_success(self, hold):
            await original_save(self, hold)
            if hold.status in (HoldStatus.CAPTURED, HoldStatus.RELEASED):
                raise RuntimeError("simulated database rollback after provider success")

        initial = consumer(percentage)
        await initial.ensure_groups()
        with monkeypatch.context() as patch:
            patch.setattr(SQLAlchemyHolds, "save", crash_after_provider_success)
            await redis.xadd(trips_stream, {ENVELOPE_FIELD: event.to_json()})
            await initial.process_once(block_ms=1)
        async with sessions() as session:
            assert (
                await SQLAlchemyHolds(session).get(data.request_id)
            ).status is HoldStatus.AUTHORIZED
        assert state.status is (
            PaymentIntentStatus.CANCELED if percentage == 0 else PaymentIntentStatus.SUCCEEDED
        )
        keys.clear()  # model expiry of Stripe's idempotency cache
        # Changing the policy must not rewrite the amount of an existing charge.
        replay = consumer(0)
        await redis.xadd(trips_stream, {ENVELOPE_FIELD: event.to_json()})
        await replay.process_once(block_ms=1)
        duplicate = event.model_copy(update={"event_id": uuid4()})
        await redis.xadd(trips_stream, {ENVELOPE_FIELD: duplicate.to_json()})
        await replay.process_once(block_ms=1)
        completed = EventEnvelope.wrap(
            TripCompleted(
                trip_id=data.trip_id,
                driver_id=data.driver_id,
                departure_at=data.departure_at,
                completed_at=original_time,
                passengers=[
                    PassengerOutcome(
                        request_id=data.request_id, rider_id=data.rider_id, status="no_show"
                    )
                ],
            ),
            producer="trips",
        )
        await redis.xadd(trips_stream, {ENVELOPE_FIELD: completed.to_json()})
        await replay.process_once(block_ms=1)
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
            hold = await SQLAlchemyHolds(session).get(data.request_id)
        if percentage == 0:
            assert hold.status is HoldStatus.RELEASED
            assert rows == []
            gateway.capture.assert_not_awaited()
            gateway.cancel.assert_awaited_once()
        else:
            assert hold.status is HoldStatus.CAPTURED
            gateway.capture.assert_awaited_once()
            gateway.cancel.assert_not_awaited()
            assert len(rows) == 1
            payload = rows[0]["envelope"]["payload"]
            assert payload["amountCents"] == amount
            assert (
                datetime.fromisoformat(payload["capturedAt"].replace("Z", "+00:00"))
                == original_time
            )
            assert rows[0]["envelope"]["correlationId"] == event.correlation_id
            captured = EventEnvelope.model_validate(rows[0]["envelope"])
            for _ in range(2):
                await redis.xadd(payments_stream, {ENVELOPE_FIELD: captured.to_json()})
                await replay.process_once(block_ms=1)
            async with sessions() as session:
                earnings = (
                    (
                        await session.execute(
                            select(earnings_entries).where(
                                earnings_entries.c.request_id == data.request_id
                            )
                        )
                    )
                    .mappings()
                    .all()
                )
            assert len(earnings) == 1
            assert earnings[0]["amount_cents"] == amount
            assert earnings[0]["reason"] == "no_show"
            assert earnings[0]["captured_at"] == original_time
    finally:
        await redis.delete(trips_stream, payments_stream)
        await redis.aclose()
        await engine.dispose()

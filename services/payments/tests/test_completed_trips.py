"""Trip completion captures saved quotes once, leaving no-shows to #155."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from events.catalog import PassengerOutcome, TripCompleted
from payments.application.completed_trips import CaptureCompletedTrip
from payments.application.holds import HoldConflictError, HoldNeedsReconciliationError, HoldPayments
from payments.application.ports import (
    GatewayUnavailableError,
    PaymentIntentResult,
    PaymentIntentStatus,
)
from payments.domain.holds import HoldStatus, PaymentHold

NOW = datetime.now(UTC)


class MemoryHolds:
    def __init__(self, holds: list[PaymentHold]) -> None:
        self.items = {h.request_id: h for h in holds}

    async def lock(self, request_id: UUID) -> PaymentHold | None:
        return self.items.get(request_id)

    async def save(self, hold: PaymentHold) -> None:
        self.items[hold.request_id] = hold


@pytest.fixture
def world():
    trip, driver = uuid4(), uuid4()
    holds = [
        PaymentHold(
            request_id=uuid4(),
            trip_id=trip,
            rider_id=uuid4(),
            driver_id=driver,
            amount_cents=amount,
            currency="CAD",
            departure_at=NOW - timedelta(hours=1),
            authorize_at=NOW - timedelta(hours=2),
            status=HoldStatus.AUTHORIZED,
            stripe_id=f"pi_{index}",
        )
        for index, amount in enumerate((625, 900, 450))
    ]
    repository = MemoryHolds(holds)
    gateway, publisher = AsyncMock(), AsyncMock()

    async def capture(*, payment_intent_id, idempotency_key):
        return PaymentIntentResult(payment_intent_id, PaymentIntentStatus.SUCCEEDED)

    async def retrieve(*, payment_intent_id):
        return PaymentIntentResult(payment_intent_id, PaymentIntentStatus.REQUIRES_CAPTURE)

    gateway.retrieve_payment_intent.side_effect = retrieve
    gateway.capture.side_effect = capture
    payments = HoldPayments(repository, gateway, AsyncMock())
    data = TripCompleted(
        trip_id=trip,
        driver_id=driver,
        departure_at=holds[0].departure_at,
        completed_at=NOW,
        passengers=[
            PassengerOutcome(
                request_id=h.request_id,
                rider_id=h.rider_id,
                status="no_show" if i == 2 else "picked_up",
            )
            for i, h in enumerate(holds)
        ],
    )
    return CaptureCompletedTrip(payments, publisher), data, holds, repository, gateway, publisher


@pytest.mark.parametrize("direction", [None, "to_campus", "from_campus"])
async def test_saved_amounts_and_duplicate_completion(world, direction):
    use_case, data, holds, repository, gateway, publisher = world
    if direction is not None:
        data = data.model_copy(update={"direction": direction})
    await use_case(data)
    await use_case(data.model_copy())
    assert gateway.capture.await_count == 2
    assert {call.kwargs["idempotency_key"] for call in gateway.capture.await_args_list} == {
        f"capture:{h.request_id}" for h in holds[:2]
    }
    assert publisher.publish.await_count == 2
    events = [call.args[0] for call in publisher.publish.await_args_list]
    assert {e.amount_cents for e in events} == {625, 900}
    assert all(e.reason == "trip_completed" and e.driver_id == data.driver_id for e in events)
    assert {e.payment_id for e in events} == {h.request_id for h in holds[:2]}
    assert repository.items[holds[2].request_id].status is HoldStatus.AUTHORIZED


@pytest.mark.parametrize("field", ["trip_id", "driver_id", "rider_id", "departure_at"])
async def test_identity_mismatch_is_rejected_before_any_charge(world, field):
    use_case, data, holds, repository, gateway, publisher = world
    hold = holds[1]
    value = NOW if field == "departure_at" else uuid4()
    repository.items[hold.request_id] = replace(hold, **{field: value})
    with pytest.raises(HoldConflictError):
        await use_case(data)
    gateway.capture.assert_not_awaited()
    publisher.publish.assert_not_awaited()


async def test_missing_hold_is_retried(world):
    use_case, data, holds, repository, gateway, _publisher = world
    del repository.items[holds[0].request_id]
    with pytest.raises(ValueError, match="missing"):
        await use_case(data)
    gateway.capture.assert_not_awaited()


@pytest.mark.parametrize("status", [HoldStatus.SCHEDULED, HoldStatus.RELEASED, HoldStatus.FAILED])
async def test_unavailable_authorization_is_not_reported_as_paid(world, status):
    use_case, data, holds, repository, gateway, publisher = world
    # Single rider isolates failure from captures of other valid riders.
    data = data.model_copy(update={"passengers": data.passengers[:1]})
    repository.items[holds[0].request_id] = replace(holds[0], status=status)
    with pytest.raises(ValueError, match="authorized"):
        await use_case(data)
    gateway.capture.assert_not_awaited()
    publisher.publish.assert_not_awaited()


async def test_provider_failure_keeps_hold_retryable(world):
    use_case, data, _holds, repository, gateway, publisher = world
    gateway.capture.side_effect = GatewayUnavailableError()
    with pytest.raises(GatewayUnavailableError):
        await use_case(data)
    assert all(h.status is HoldStatus.AUTHORIZED for h in repository.items.values())
    publisher.publish.assert_not_awaited()


async def test_uncertain_provider_response_never_publishes_capture(world):
    use_case, data, _holds, _repository, gateway, publisher = world
    gateway.capture.side_effect = None
    gateway.capture.return_value = PaymentIntentResult("pi_wrong", PaymentIntentStatus.SUCCEEDED)
    with pytest.raises(HoldNeedsReconciliationError):
        await use_case(data)
    publisher.publish.assert_not_awaited()


async def test_duplicate_passenger_is_rejected(world):
    use_case, data, _holds, _repository, gateway, _publisher = world
    data = data.model_copy(update={"passengers": [data.passengers[0], data.passengers[0]]})
    with pytest.raises(HoldConflictError, match="repeats"):
        await use_case(data)
    gateway.capture.assert_not_awaited()


async def test_empty_or_all_no_show_trip_never_captures(world):
    use_case, data, _holds, _repository, gateway, publisher = world
    await use_case(data.model_copy(update={"passengers": []}))
    await use_case(data.model_copy(update={"passengers": data.passengers[2:]}))
    gateway.capture.assert_not_awaited()
    publisher.publish.assert_not_awaited()


@pytest.mark.parametrize("status", [PaymentIntentStatus.CANCELED, PaymentIntentStatus.PROCESSING])
async def test_reconciliation_never_recaptures_uncertain_or_cancelled_intent(world, status):
    use_case, data, _holds, _repository, gateway, publisher = world
    data = data.model_copy(update={"passengers": data.passengers[:1]})
    gateway.retrieve_payment_intent.side_effect = lambda *, payment_intent_id: PaymentIntentResult(
        payment_intent_id, status
    )
    with pytest.raises(HoldNeedsReconciliationError):
        await use_case(data)
    gateway.capture.assert_not_awaited()
    publisher.publish.assert_not_awaited()


async def test_replay_after_idempotency_key_expiry_recovers_succeeded_intent(world):
    use_case, data, holds, repository, gateway, publisher = world
    data = data.model_copy(update={"passengers": data.passengers[:1]})
    # The provider succeeded days ago; local state still says AUTHORIZED because
    # its original transaction rolled back. No idempotency cache is available.
    repository.items[holds[0].request_id] = replace(
        holds[0], first_attempt_at=NOW - timedelta(days=3)
    )
    gateway.retrieve_payment_intent.side_effect = lambda *, payment_intent_id: PaymentIntentResult(
        payment_intent_id, PaymentIntentStatus.SUCCEEDED
    )
    await use_case(data)
    await use_case(data)
    gateway.capture.assert_not_awaited()
    assert repository.items[holds[0].request_id].status is HoldStatus.CAPTURED
    publisher.publish.assert_awaited_once()

"""Policy, duplicate delivery and uncertain provider outcomes for #155."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from events.catalog import RiderNoShow
from payments.application.holds import HoldConflictError, HoldNeedsReconciliationError
from payments.application.no_shows import ChargeNoShow
from payments.application.ports import PaymentIntentResult, PaymentIntentStatus
from payments.domain.holds import HoldStatus
from services.payments.tests.test_holds import NOW, Setup


def event(s):
    h = s.hold
    return RiderNoShow(
        trip_id=h.trip_id,
        request_id=h.request_id,
        rider_id=h.rider_id,
        driver_id=h.driver_id,
        departure_at=h.departure_at,
        marked_at=NOW,
    )


@pytest.mark.parametrize(("percentage", "amount"), [(100, 625), (50, 313), (1, 6)])
async def test_policy_and_distinct_duplicate_events(percentage, amount):
    s = Setup()
    await s.authorize()
    publisher = AsyncMock()
    charge = ChargeNoShow(s.holds, s.gateway, publisher, percentage)
    await charge(event(s))
    await charge(event(s))
    s.gateway.capture.assert_awaited_once_with(
        payment_intent_id="pi_test",
        idempotency_key=f"capture:{s.hold.request_id}",
        amount_cents=amount,
    )
    publisher.publish.assert_awaited_once()
    captured = publisher.publish.call_args.args[0]
    assert captured.reason == "no_show"
    assert captured.amount_cents == amount
    assert captured.rider_id == s.hold.rider_id
    assert s.stored.status is HoldStatus.CAPTURED


async def test_zero_policy_releases_without_charge():
    s = Setup()
    await s.authorize()
    s.gateway.cancel.return_value = PaymentIntentResult("pi_test", PaymentIntentStatus.CANCELED)
    publisher = AsyncMock()
    await ChargeNoShow(s.holds, s.gateway, publisher, 0)(event(s))
    s.gateway.capture.assert_not_awaited()
    publisher.publish.assert_not_awaited()
    assert s.stored.status is HoldStatus.RELEASED


async def test_mismatched_identity_never_charges():
    from uuid import uuid4

    s = Setup()
    await s.authorize()
    data = event(s).model_copy(update={"rider_id": uuid4()})
    with pytest.raises(HoldConflictError):
        await ChargeNoShow(s.holds, s.gateway, AsyncMock())(data)
    s.gateway.capture.assert_not_awaited()


async def test_uncertain_capture_does_not_mark_paid_or_publish():
    s = Setup()
    await s.authorize()
    s.gateway.capture.return_value = PaymentIntentResult("pi_test", PaymentIntentStatus.PROCESSING)
    publisher = AsyncMock()
    with pytest.raises(HoldNeedsReconciliationError):
        await ChargeNoShow(s.holds, s.gateway, publisher)(event(s))
    assert s.stored.status is HoldStatus.AUTHORIZED
    publisher.publish.assert_not_awaited()


@pytest.mark.parametrize("status", [HoldStatus.RELEASED, HoldStatus.FAILED])
async def test_terminal_holds_never_charge(status):
    s = Setup()
    await s.holds.save(replace(s.hold, status=status))
    await ChargeNoShow(s.holds, s.gateway, AsyncMock())(event(s))
    s.gateway.capture.assert_not_awaited()


@pytest.mark.parametrize("percentage", [-1, 101])
def test_invalid_policy(percentage):
    with pytest.raises(ValueError):
        ChargeNoShow(AsyncMock(), AsyncMock(), AsyncMock(), percentage)

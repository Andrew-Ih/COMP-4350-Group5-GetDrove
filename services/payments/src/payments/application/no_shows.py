"""Charge a no-show's saved share, under the hold's transaction and row lock."""

from dataclasses import replace
from datetime import UTC, datetime

from events.catalog import PaymentCaptured, RiderNoShow
from events.ports import EventPublisher
from payments.application.holds import HoldConflictError, HoldNeedsReconciliationError
from payments.application.ports import HoldRepository, PaymentGatewayPort, PaymentIntentStatus
from payments.domain.holds import HoldStatus


class ChargeNoShow:
    def __init__(
        self,
        holds: HoldRepository,
        gateway: PaymentGatewayPort,
        publisher: EventPublisher,
        percentage: int = 100,
    ) -> None:
        if not 0 <= percentage <= 100:
            raise ValueError("No-show percentage must be between 0 and 100")
        self.holds = holds
        self.gateway = gateway
        self.publisher = publisher
        self.percentage = percentage

    async def __call__(self, data: RiderNoShow) -> None:
        hold = await self.holds.lock(data.request_id)
        if hold is None:
            raise ValueError("No-show payment hold is not available")
        if any(
            getattr(hold, field) != getattr(data, field)
            for field in ("trip_id", "rider_id", "driver_id", "departure_at")
        ):
            raise HoldConflictError("No-show conflicts with the saved payment hold")
        if hold.status in (HoldStatus.CAPTURED, HoldStatus.RELEASED, HoldStatus.FAILED):
            return
        if hold.release_requested:
            return
        if hold.status is not HoldStatus.AUTHORIZED or hold.stripe_id is None:
            raise ValueError("No-show hold is not authorized yet")
        result = await self.gateway.retrieve_payment_intent(payment_intent_id=hold.stripe_id)
        if result.id != hold.stripe_id:
            raise HoldNeedsReconciliationError("No-show retrieved a different PaymentIntent")
        amount = (hold.amount_cents * self.percentage + 50) // 100
        captured_at = datetime.now(UTC)
        if result.status is PaymentIntentStatus.SUCCEEDED:
            # The original capture may predate both this delivery and today's policy.
            # Use provider evidence, not a new capture request or a recalculated amount.
            if (
                result.amount_received is None
                or not 0 < result.amount_received <= hold.amount_cents
                or result.currency != hold.currency
                or result.captured_at is None
            ):
                raise HoldNeedsReconciliationError("Incomplete no-show capture evidence")
            amount = result.amount_received
            captured_at = result.captured_at
        elif amount == 0:
            if result.status is not PaymentIntentStatus.CANCELED:
                if result.status is not PaymentIntentStatus.REQUIRES_CAPTURE:
                    raise HoldNeedsReconciliationError("No-show authorization is uncertain")
                result = await self.gateway.cancel(
                    payment_intent_id=hold.stripe_id, idempotency_key=f"release:{hold.request_id}"
                )
            if result.id != hold.stripe_id or result.status is not PaymentIntentStatus.CANCELED:
                raise HoldNeedsReconciliationError("No-show release did not report success")
            await self.holds.save(replace(hold, status=HoldStatus.RELEASED))
            return
        else:
            if result.status is not PaymentIntentStatus.REQUIRES_CAPTURE:
                raise HoldNeedsReconciliationError("No-show authorization is not capturable")
            result = await self.gateway.capture(
                payment_intent_id=hold.stripe_id,
                idempotency_key=f"capture:{hold.request_id}",
                amount_cents=amount,
            )
            if (
                result.id != hold.stripe_id
                or result.status is not PaymentIntentStatus.SUCCEEDED
                or (result.amount_received is not None and result.amount_received != amount)
                or (result.currency is not None and result.currency != hold.currency)
            ):
                raise HoldNeedsReconciliationError(
                    "No-show capture did not report the expected amount"
                )
            captured_at = result.captured_at or captured_at
        await self.holds.save(replace(hold, status=HoldStatus.CAPTURED))
        await self.publisher.publish(
            PaymentCaptured(
                payment_id=hold.request_id,
                trip_id=hold.trip_id,
                request_id=hold.request_id,
                rider_id=hold.rider_id,
                driver_id=hold.driver_id,
                amount_cents=amount,
                currency=hold.currency,
                reason="no_show",
                captured_at=captured_at,
            )
        )

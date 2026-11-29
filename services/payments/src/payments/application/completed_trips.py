"""Capture picked-up riders' saved holds after the driver completes a trip (#71)."""

from datetime import UTC, datetime

from events.catalog import PaymentCaptured, TripCompleted
from events.ports import EventPublisher
from payments.application.holds import HoldConflictError, HoldPayments
from payments.domain.holds import HoldStatus, PaymentHold


class CaptureCompletedTrip:
    """The caller owns the transaction containing hold locks and outbox writes."""

    def __init__(self, payments: HoldPayments, publisher: EventPublisher) -> None:
        self.payments = payments
        self.publisher = publisher

    async def __call__(self, data: TripCompleted) -> None:
        # Consistent lock ordering prevents deadlocks between duplicate deliveries.
        passengers = sorted(data.passengers, key=lambda passenger: passenger.request_id)
        holds: list[PaymentHold] = []
        if len({p.request_id for p in passengers}) != len(passengers):
            raise HoldConflictError("Trip completion repeats a passenger request")
        for passenger in passengers:
            if passenger.status != "picked_up":
                continue
            hold = await self.payments.holds.lock(passenger.request_id)
            if hold is None:
                raise ValueError("Completed rider's payment hold is missing")
            if (
                hold.trip_id != data.trip_id
                or hold.driver_id != data.driver_id
                or hold.rider_id != passenger.rider_id
                or hold.departure_at != data.departure_at
            ):
                raise HoldConflictError("Trip completion conflicts with its saved payment hold")
            holds.append(hold)
        # Validate every identity before making the first provider call.
        for hold in holds:
            if hold.status is HoldStatus.CAPTURED:
                continue
            captured = await self.payments.capture(hold.request_id, reconcile=True)
            await self.publisher.publish(
                PaymentCaptured(
                    payment_id=captured.request_id,
                    trip_id=captured.trip_id,
                    request_id=captured.request_id,
                    rider_id=captured.rider_id,
                    driver_id=captured.driver_id,
                    amount_cents=captured.amount_cents,
                    currency=captured.currency,
                    reason="trip_completed",
                    captured_at=datetime.now(UTC),
                )
            )

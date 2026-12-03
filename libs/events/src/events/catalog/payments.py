"""Events published by the Payments service, on the ``events.payments`` stream."""

from datetime import datetime
from typing import ClassVar, Literal
from uuid import UUID

from pydantic import Field

from events.envelope import EventPayload

PaymentFailureReason = Literal["card_declined", "authentication_required", "no_card", "other"]


class PaymentHeld(EventPayload):
    """The rider's share is held on their card, ready to be charged after the trip (#70).
    No consumers yet."""

    event_type: ClassVar[str] = "PaymentHeld"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    amount_cents: int = Field(ge=0)
    currency: Literal["CAD"] = "CAD"


class PaymentFailed(EventPayload):
    """The hold couldn't be placed (#153).

    Consumers: Trips (marks the request ``payment_failed`` and frees the seat), Notifications
    (tells the rider what to do).
    """

    event_type: ClassVar[str] = "PaymentFailed"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    reason: PaymentFailureReason


class PaymentReleased(EventPayload):
    """A hold was cancelled because the ride won't happen (#72). No consumers yet."""

    event_type: ClassVar[str] = "PaymentReleased"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID


class PaymentCaptured(EventPayload):
    """A rider was charged: the hold was captured after the trip (#71), or a no-show was
    charged per the cancellation policy (#155). Consumers: Payments' own earnings (#163),
    Notifications (tells the rider what they paid)."""

    event_type: ClassVar[str] = "PaymentCaptured"
    event_version: ClassVar[int] = 1

    payment_id: UUID
    trip_id: UUID
    request_id: UUID
    rider_id: UUID
    driver_id: UUID
    amount_cents: int = Field(ge=0)
    currency: Literal["CAD"] = "CAD"
    reason: Literal["trip_completed", "no_show"]
    captured_at: datetime

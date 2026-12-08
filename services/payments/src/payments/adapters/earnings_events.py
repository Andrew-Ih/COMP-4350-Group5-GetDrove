"""Payments listens to its own ``PaymentCaptured`` events to record drivers' earnings (#163).

Through the event rather than inside the charge, so every kind of charge (after the trip,
#71, or for a no-show, #155) is recorded the same way, in the transaction that marks the
event handled.
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from events import EventEnvelope
from events.catalog import PaymentCaptured
from events.consumer import StreamConsumer
from payments.adapters.persistence.earnings import SQLAlchemyEarnings
from payments.application.earnings import Charge, RecordEarnings

logger = logging.getLogger(__name__)


async def record_capture(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(PaymentCaptured)
    recorded = await RecordEarnings(SQLAlchemyEarnings(session))(
        Charge(
            payment_id=data.payment_id,
            request_id=data.request_id,
            trip_id=data.trip_id,
            driver_id=data.driver_id,
            rider_id=data.rider_id,
            amount_cents=data.amount_cents,
            currency=data.currency,
            reason=data.reason,
            captured_at=data.captured_at,
        )
    )
    if not recorded and data.amount_cents > 0:
        logger.info(
            "Charge already recorded as earnings", extra={"payment_id": str(data.payment_id)}
        )


def register_earnings_handlers(consumer: StreamConsumer) -> None:
    consumer.on(PaymentCaptured)(record_capture)

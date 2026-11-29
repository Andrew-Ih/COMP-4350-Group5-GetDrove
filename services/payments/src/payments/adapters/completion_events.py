"""Trip completion consumer: capture and publish in the consumer's transaction."""

from sqlalchemy.ext.asyncio import AsyncSession

from events import EventEnvelope
from events.catalog import TripCompleted
from events.consumer import StreamConsumer
from events.outbox import OutboxPublisher
from payments.adapters.hold_events import OutboxHoldEvents
from payments.adapters.persistence.holds import SQLAlchemyHolds
from payments.adapters.persistence.tables import outbox
from payments.application.completed_trips import CaptureCompletedTrip
from payments.application.holds import HoldPayments
from payments.application.ports import PaymentGatewayPort


def register_completion_handler(consumer: StreamConsumer, gateway: PaymentGatewayPort) -> None:
    async def capture_completed_trip(event: EventEnvelope, session: AsyncSession) -> None:
        publisher = OutboxPublisher(
            session, outbox, producer="payments", correlation_id=event.correlation_id
        )
        payments = HoldPayments(SQLAlchemyHolds(session), gateway, OutboxHoldEvents(publisher))
        await CaptureCompletedTrip(payments, publisher)(event.payload_as(TripCompleted))

    consumer.on(TripCompleted)(capture_completed_trip)

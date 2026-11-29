"""Commit riders independently; retry failed riders without losing successful captures."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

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


def register_completion_handler(
    consumer: StreamConsumer,
    gateway: PaymentGatewayPort,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async def capture_completed_trip(event: EventEnvelope, session: AsyncSession) -> None:
        data = event.payload_as(TripCompleted)
        if len({p.request_id for p in data.passengers}) != len(data.passengers):
            raise ValueError("Trip completion repeats a passenger request")
        errors: list[Exception] = []
        for passenger in sorted(data.passengers, key=lambda p: p.request_id):
            if passenger.status != "picked_up":
                continue
            try:
                # Separate from the consumer deduplication transaction. Successful
                # riders stay committed even if another rider fails or enters DLQ.
                async with sessions() as rider_session, rider_session.begin():
                    publisher = OutboxPublisher(
                        rider_session,
                        outbox,
                        producer="payments",
                        correlation_id=event.correlation_id,
                    )
                    payments = HoldPayments(
                        SQLAlchemyHolds(rider_session), gateway, OutboxHoldEvents(publisher)
                    )
                    await CaptureCompletedTrip(payments, publisher)(
                        data.model_copy(update={"passengers": [passenger]})
                    )
            except Exception as exc:
                errors.append(exc)
        if errors:
            # Still attempt later riders. Retrying/replaying the original event
            # skips committed riders and recovers only the outstanding ones.
            raise ExceptionGroup("Some trip captures need recovery", errors)

    consumer.on(TripCompleted)(capture_completed_trip)

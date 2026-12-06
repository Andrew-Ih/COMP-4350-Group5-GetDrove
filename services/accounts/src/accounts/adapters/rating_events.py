"""Trip completion facts share the consumer's transaction and event-ID deduplication."""

from sqlalchemy.ext.asyncio import AsyncSession

from accounts.adapters.persistence.rating_repository import SqlRatingRepository
from accounts.adapters.persistence.reputation_repository import SqlReputationRepository
from accounts.application.ratings import RecordTripCompletion
from accounts.domain.ratings import CompletedTrip
from events import EventEnvelope
from events.catalog import TripCompleted
from events.consumer import StreamConsumer


def register_rating_handlers(consumer: StreamConsumer) -> None:
    @consumer.on(TripCompleted)
    async def completed(event: EventEnvelope, session: AsyncSession) -> None:
        data = event.payload_as(TripCompleted)
        rider_ids = tuple(
            sorted(
                {
                    p.rider_id
                    for p in data.passengers
                    if p.status == "picked_up" and p.rider_id != data.driver_id
                }
            )
        )
        await RecordTripCompletion(SqlRatingRepository(session), SqlReputationRepository(session))(
            CompletedTrip(
                data.trip_id,
                data.driver_id,
                rider_ids,
                data.departure_at,
                data.completed_at,
                data.direction,
            ),
        )

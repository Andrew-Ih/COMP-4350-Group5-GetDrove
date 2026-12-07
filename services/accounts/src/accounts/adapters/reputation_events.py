"""Trips' events that change a student's reputation: a rider's no-show (#170).

Each runs in the consumer's transaction with its event-ID deduplication row, so the count
and the "handled" mark are saved together or not at all.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from accounts.adapters.persistence.reputation_repository import SqlReputationRepository
from accounts.application.no_shows import RecordRiderNoShow
from events import EventEnvelope
from events.catalog import RiderNoShow
from events.consumer import StreamConsumer


def register_reputation_handlers(consumer: StreamConsumer) -> None:
    @consumer.on(RiderNoShow)
    async def no_show(event: EventEnvelope, session: AsyncSession) -> None:
        data = event.payload_as(RiderNoShow)
        await RecordRiderNoShow(SqlReputationRepository(session))(data.rider_id)

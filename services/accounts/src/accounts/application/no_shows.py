"""Count a rider's no-shows (#170), for their profile and for auto-accept (#171)."""

from uuid import UUID

from accounts.application.ports import ReputationRepository


class RecordRiderNoShow:
    """Called inside the stream consumer's transaction. The consumer skips an event ID it
    has already handled, so a redelivered ``RiderNoShow`` doesn't count twice."""

    def __init__(self, reputation: ReputationRepository) -> None:
        self._reputation = reputation

    async def __call__(self, rider_id: UUID) -> None:
        await self._reputation.increment_no_shows(rider_id)

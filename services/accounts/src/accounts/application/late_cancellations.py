"""Count a driver's late cancellations (#134), for the reliability record on their profile.

Trips publishes ``DriverLateCancellation`` only for a trip cancelled less than an hour before
departure, so every one counts.
"""

from uuid import UUID

from accounts.application.ports import ReputationRepository


class RecordDriverLateCancellation:
    """Called inside the stream consumer's transaction. The consumer skips an event ID it
    has already handled, so a redelivered event doesn't count twice."""

    def __init__(self, reputation: ReputationRepository) -> None:
        self._reputation = reputation

    async def __call__(self, driver_id: UUID) -> None:
        await self._reputation.increment_late_cancellations(driver_id)

"""Per-trip locking for the pickup plan (#161)."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class SQLAlchemyTripLock:
    """A PostgreSQL advisory lock that lasts until the transaction commits or rolls back."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def acquire(self, trip_id: UUID) -> None:
        # The prefix keeps the key apart from any other advisory lock in this database.
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"routing.stop_plan:{trip_id}"},
        )

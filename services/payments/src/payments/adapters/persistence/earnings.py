"""Drivers' earnings entries in PostgreSQL (#163)."""

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from payments.adapters.persistence.tables import earnings_entries
from payments.domain.earnings import EarningsEntry


class SQLAlchemyEarnings:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, entry: EarningsEntry) -> bool:
        result = await self.session.execute(
            insert(earnings_entries)
            .values(
                payment_id=entry.payment_id,
                request_id=entry.request_id,
                trip_id=entry.trip_id,
                driver_id=entry.driver_id,
                rider_id=entry.rider_id,
                amount_cents=entry.amount_cents,
                currency=entry.currency,
                reason=entry.reason,
                captured_at=entry.captured_at,
                settles_on=entry.settles_on,
                status=entry.status.value,
                settled_at=entry.settled_at,
            )
            # The same charge reported twice (a republished event) keeps its first entry.
            .on_conflict_do_nothing(index_elements=[earnings_entries.c.payment_id])
            .returning(earnings_entries.c.payment_id)
        )
        return result.first() is not None

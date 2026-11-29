"""Drivers' earnings entries in PostgreSQL: recorded (#163), read for the page (#164)
and paid out (#165)."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from payments.adapters.persistence.tables import earnings_entries, payment_holds
from payments.domain.earnings import EarnedCharge, EarningsEntry, EarningsStatus

entries = earnings_entries.c
holds = payment_holds.c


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

    async def charges_for_driver(
        self, driver_id: UUID, start: datetime | None, end: datetime | None
    ) -> list[EarnedCharge]:
        query = (
            select(
                entries.trip_id,
                entries.amount_cents,
                entries.status,
                entries.settles_on,
                entries.captured_at,
                holds.departure_at,
                holds.direction,
            )
            # Every charge comes from a hold; outer join so an entry still counts if not.
            .select_from(
                earnings_entries.outerjoin(payment_holds, holds.request_id == entries.request_id)
            )
            .where(entries.driver_id == driver_id)
        )
        if start is not None:
            query = query.where(entries.captured_at >= start)
        if end is not None:
            query = query.where(entries.captured_at < end)
        rows = await self.session.execute(query)
        return [
            EarnedCharge(
                trip_id=row.trip_id,
                amount_cents=row.amount_cents,
                status=EarningsStatus(row.status),
                settles_on=row.settles_on,
                captured_at=row.captured_at,
                # Without a hold, the charge time is the closest thing to the departure.
                departure_at=row.departure_at or row.captured_at,
                # Holds saved before Payments kept the direction don't know it (#164).
                direction=row.direction or "to_campus",
            )
            for row in rows
        ]

    async def settle_due(self, payout_day: date, at: datetime, limit: int) -> int:
        pending = EarningsStatus.PENDING.value
        # Claim the batch: rows another worker has locked are skipped, not waited for.
        due = (
            select(entries.payment_id)
            .where(entries.status == pending, entries.settles_on <= payout_day)
            .order_by(entries.settles_on, entries.payment_id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self.session.execute(
            update(earnings_entries)
            .where(entries.payment_id.in_(due), entries.status == pending)
            .values(status=EarningsStatus.SETTLED.value, settled_at=at)
            .returning(entries.payment_id)
        )
        return len(result.all())

"""The PostgreSQL ``ReputationRepository``: ratings, trips and no-shows in
accounts.reputation (#143)."""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from accounts.adapters.persistence.tables import reputation
from accounts.domain.reputation import Reputation


class SqlReputationRepository:
    """Works inside the caller's session and never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_many(self, user_ids: Collection[UUID]) -> dict[UUID, Reputation]:
        if not user_ids:
            return {}
        rows = await self._session.execute(
            select(reputation).where(reputation.c.user_id.in_(user_ids))
        )
        return {
            row.user_id: Reputation(
                user_id=row.user_id,
                rating_sum=row.rating_sum,
                rating_count=row.rating_count,
                trip_count=row.trip_count,
                no_show_count=row.no_show_count,
                late_cancellation_count=row.late_cancellation_count,
            )
            for row in rows
        }

    async def lock_many(self, user_ids: Collection[UUID]) -> None:
        wanted = sorted(set(user_ids))
        if not wanted:
            return
        await self._session.execute(
            pg_insert(reputation)
            .values([{"user_id": user_id} for user_id in wanted])
            .on_conflict_do_nothing(index_elements=[reputation.c.user_id])
        )
        await self._session.execute(
            select(reputation.c.user_id)
            .where(reputation.c.user_id.in_(wanted))
            .order_by(reputation.c.user_id)
            .with_for_update()
        )

    async def save_rating_totals(self, totals: Mapping[UUID, tuple[int, int]]) -> None:
        if not totals:
            return
        statement = pg_insert(reputation).values(
            [
                {
                    "user_id": user_id,
                    "rating_sum": totals[user_id][0],
                    "rating_count": totals[user_id][1],
                }
                for user_id in sorted(totals)
            ]
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[reputation.c.user_id],
                set_={
                    "rating_sum": statement.excluded.rating_sum,
                    "rating_count": statement.excluded.rating_count,
                    "updated_at": func.now(),
                },
                where=or_(
                    reputation.c.rating_sum != statement.excluded.rating_sum,
                    reputation.c.rating_count != statement.excluded.rating_count,
                ),
            )
        )

    async def increment_completed(self, user_ids: Collection[UUID]) -> None:
        wanted = sorted(set(user_ids))
        if not wanted:
            return
        await self._session.execute(
            pg_insert(reputation)
            .values([{"user_id": user_id, "trip_count": 1} for user_id in wanted])
            .on_conflict_do_update(
                index_elements=[reputation.c.user_id],
                set_={
                    "trip_count": reputation.c.trip_count + 1,
                    "updated_at": func.now(),
                },
            )
        )

    async def increment_no_shows(self, user_id: UUID) -> None:
        await self._session.execute(
            pg_insert(reputation)
            .values(user_id=user_id, no_show_count=1)
            .on_conflict_do_update(
                index_elements=[reputation.c.user_id],
                set_={
                    "no_show_count": reputation.c.no_show_count + 1,
                    "updated_at": func.now(),
                },
            )
        )

    async def increment_late_cancellations(self, user_id: UUID) -> None:
        await self._session.execute(
            pg_insert(reputation)
            .values(user_id=user_id, late_cancellation_count=1)
            .on_conflict_do_update(
                index_elements=[reputation.c.user_id],
                set_={
                    "late_cancellation_count": reputation.c.late_cancellation_count + 1,
                    "updated_at": func.now(),
                },
            )
        )

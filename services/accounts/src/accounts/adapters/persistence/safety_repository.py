"""Safety persistence; report contents have no public read operation."""

from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from accounts.adapters.persistence.tables import blocks, reports, users
from accounts.domain.safety import BlockedPerson, Report


class SqlSafetyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def block(self, blocker_id: UUID, blocked_id: UUID, now: datetime) -> bool:
        # The unique pair arbitrates concurrent retries. Only the winner publishes.
        result = await self._session.execute(
            insert(blocks)
            .values(blocker_id=blocker_id, blocked_id=blocked_id, blocked_at=now)
            .on_conflict_do_nothing()
            .returning(blocks.c.blocker_id)
        )
        return result.scalar_one_or_none() is not None

    async def unblock(self, blocker_id: UUID, blocked_id: UUID) -> None:
        await self._session.execute(
            delete(blocks).where(
                blocks.c.blocker_id == blocker_id, blocks.c.blocked_id == blocked_id
            )
        )

    async def outgoing(self, user_id: UUID) -> list[BlockedPerson]:
        result = await self._session.execute(
            select(blocks.c.blocked_id, users.c.first_name, blocks.c.blocked_at)
            .join(users, users.c.id == blocks.c.blocked_id)
            .where(blocks.c.blocker_id == user_id)
            .order_by(blocks.c.blocked_at.desc(), blocks.c.blocked_id)
        )
        return [BlockedPerson(row.blocked_id, row.first_name, row.blocked_at) for row in result]

    async def related(self, user_id: UUID) -> list[UUID]:
        outgoing = select(blocks.c.blocked_id.label("user_id")).where(
            blocks.c.blocker_id == user_id
        )
        incoming = select(blocks.c.blocker_id.label("user_id")).where(
            blocks.c.blocked_id == user_id
        )
        result = await self._session.execute(outgoing.union(incoming).order_by("user_id"))
        return list(result.scalars())

    async def report(self, report: Report) -> None:
        await self._session.execute(insert(reports).values(**asdict(report)))

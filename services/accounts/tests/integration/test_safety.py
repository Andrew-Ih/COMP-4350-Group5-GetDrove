"""PostgreSQL concurrency, atomic outbox writes and private report persistence."""

import asyncio

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from accounts.adapters.persistence.safety_repository import SqlSafetyRepository
from accounts.adapters.persistence.tables import blocks, outbox, reports
from accounts.adapters.persistence.unit_of_work import SqlUnitOfWork
from accounts.adapters.persistence.user_repository import SqlUserRepository
from accounts.application.safety import BlockUser, ReportUser, UnblockUser
from accounts.domain.email import Email
from accounts.domain.user import User
from accounts.testing import FIXED_NOW, FakeClock


@pytest.fixture
async def people(session):
    users = [
        User.register(Email.parse(f"block{i}@myumanitoba.ca"), "hash", "Student", "Test")
        for i in range(3)
    ]
    for user in users:
        await SqlUserRepository(session).add(user)
    await session.commit()
    return [user.id for user in users]


async def test_concurrent_block_retries_publish_once(session, people):
    a, b, _ = people
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    await asyncio.gather(*[BlockUser(SqlUnitOfWork(sessions), FakeClock())(a, b) for _ in range(5)])
    assert await session.scalar(select(func.count()).select_from(blocks)) == 1
    assert await session.scalar(select(func.count()).select_from(outbox)) == 1
    await BlockUser(SqlUnitOfWork(sessions), FakeClock())(b, a)
    repo = SqlSafetyRepository(session)
    assert await repo.related(a) == [b]
    await UnblockUser(SqlUnitOfWork(sessions))(a, b)
    assert await repo.related(a) == [b]
    assert await repo.outgoing(a) == []


async def test_rollback_removes_block_and_event(session, people):
    a, b, _ = people
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)

    class FailingCommit(SqlUnitOfWork):
        async def commit(self) -> None:
            raise RuntimeError("transaction interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        await BlockUser(FailingCommit(sessions), FakeClock())(a, b)
    assert await session.scalar(select(func.count()).select_from(blocks)) == 0
    assert await session.scalar(select(func.count()).select_from(outbox)) == 0


async def test_reports_allow_repeats_and_arbitrary_trip_context(session, people):
    a, b, trip = people
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    submit = ReportUser(SqlUnitOfWork(sessions), FakeClock())
    first = await submit(a, b, "other", trip, " private ")
    second = await submit(a, b, "other", None, None)
    assert first.id != second.id
    rows = (await session.execute(select(reports).order_by(reports.c.id))).mappings().all()
    assert len(rows) == 2
    row = next(r for r in rows if r["id"] == first.id)
    assert row["details"] == "private" and row["trip_id"] == trip
    assert row["created_at"] == FIXED_NOW
    assert await session.scalar(select(func.count()).select_from(outbox)) == 0

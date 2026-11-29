"""The weekly settlement (#165): due earnings are paid out, with a fake clock.

Database tests use dates in 2020, each its own week, so they never settle (or count on)
another test's rows in the shared test database.
"""

import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from payments.adapters.persistence.tables import earnings_entries
from payments.application.earnings import SettleEarnings
from payments.domain.earnings import payout_day
from payments.infrastructure.settlement_worker import SettlementWorker

# ---------------------------------------------------------------- when it's due (no Docker)


def test_the_payout_day_is_today_in_winnipeg() -> None:
    # Summer: Winnipeg is UTC-5 whichever tz rules are installed.
    sunday_night = datetime(2026, 7, 13, 4, 30, tzinfo=UTC)  # Sun Jul 12, 11:30 PM
    monday_early = datetime(2026, 7, 13, 5, 30, tzinfo=UTC)  # Mon Jul 13, 12:30 AM

    assert payout_day(sunday_night) == date(2026, 7, 12)  # Monday's payouts aren't due yet
    assert payout_day(monday_early) == date(2026, 7, 13)


class MemorySettlement:
    def __init__(self) -> None:
        self.calls: list[tuple[date, datetime, int]] = []

    async def settle_due(self, payout_day: date, at: datetime, limit: int) -> int:
        self.calls.append((payout_day, at, limit))
        return 0


async def test_settling_asks_for_whats_due_today_in_one_batch() -> None:
    settlement = MemorySettlement()
    now = datetime(2026, 7, 13, 14, 0, tzinfo=UTC)

    await SettleEarnings(settlement, batch=50)(now)

    assert settlement.calls == [(date(2026, 7, 13), now, 50)]


# ---------------------------------------------------------------- with a database


@pytest.fixture
async def sessions(payments_database: str):
    engine = create_async_engine(payments_database, hide_parameters=True)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


def at(day: date, hour: int = 15) -> datetime:
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=UTC)


async def entry(
    sessions: async_sessionmaker[AsyncSession],
    settles_on: date,
    *,
    settled_at: datetime | None = None,
) -> UUID:
    payment = uuid4()
    async with sessions() as session, session.begin():
        await session.execute(
            insert(earnings_entries).values(
                payment_id=payment,
                request_id=payment,
                trip_id=uuid4(),
                driver_id=uuid4(),
                rider_id=uuid4(),
                amount_cents=500,
                currency="CAD",
                reason="trip_completed",
                captured_at=at(settles_on - timedelta(days=5)),
                settles_on=settles_on,
                status="SETTLED" if settled_at else "PENDING",
                settled_at=settled_at,
            )
        )
    return payment


async def state(
    sessions: async_sessionmaker[AsyncSession], payment: UUID
) -> tuple[str, datetime | None]:
    async with sessions() as session:
        row = (
            await session.execute(
                select(earnings_entries.c.status, earnings_entries.c.settled_at).where(
                    earnings_entries.c.payment_id == payment
                )
            )
        ).one()
    return row.status, row.settled_at


async def test_due_earnings_are_paid_out_and_the_rest_wait(sessions) -> None:
    monday = date(2020, 1, 6)
    now = at(monday, 6)  # 1 AM Monday in Winnipeg
    due = await entry(sessions, monday)
    next_week = await entry(sessions, monday + timedelta(days=7))
    earlier = at(monday - timedelta(days=7))
    already = await entry(sessions, monday - timedelta(days=7), settled_at=earlier)

    await SettlementWorker(sessions, clock=lambda: now).run_once()

    assert await state(sessions, due) == ("SETTLED", now)
    assert await state(sessions, next_week) == ("PENDING", None)
    assert await state(sessions, already) == ("SETTLED", earlier)  # untouched


async def test_after_an_outage_the_first_run_catches_up(sessions) -> None:
    missed = [await entry(sessions, date(2020, 1, 13)), await entry(sessions, date(2020, 1, 20))]
    now = at(date(2020, 1, 27))

    await SettlementWorker(sessions, clock=lambda: now).run_once()

    for payment in missed:
        assert await state(sessions, payment) == ("SETTLED", now)


async def test_a_run_settles_everything_due_in_several_batches(sessions) -> None:
    monday = date(2020, 2, 3)
    payments = [await entry(sessions, monday) for _ in range(5)]

    settled = await SettlementWorker(sessions, clock=lambda: at(monday), batch=2).run_once()

    assert settled >= 5  # more than one batch of 2
    for payment in payments:
        assert (await state(sessions, payment))[0] == "SETTLED"


async def test_two_workers_at_once_settle_each_entry_once(sessions) -> None:
    monday = date(2020, 3, 2)
    payments = [await entry(sessions, monday) for _ in range(6)]
    times = iter([at(monday, 15), at(monday, 16)])
    first_now, second_now = next(times), next(times)
    workers = [
        SettlementWorker(sessions, clock=lambda: first_now, batch=1),
        SettlementWorker(sessions, clock=lambda: second_now, batch=1),
    ]

    await asyncio.gather(*(worker.run_once() for worker in workers))

    results = [await state(sessions, payment) for payment in payments]
    assert all(status == "SETTLED" for status, _ in results)
    # Each entry was settled by exactly one of them: its time is one worker's or the other's.
    assert {settled_at for _, settled_at in results} <= {first_now, second_now}


async def test_the_loop_keeps_going_after_a_failed_pass() -> None:
    stop = asyncio.Event()
    passes = 0

    class Flaky(SettlementWorker):
        async def run_once(self) -> int:
            nonlocal passes
            passes += 1
            if passes == 1:
                raise RuntimeError("database down")
            stop.set()
            return 0

    await asyncio.wait_for(Flaky(None, interval_seconds=0.01).run(stop), timeout=2)  # type: ignore[arg-type]

    assert passes == 2

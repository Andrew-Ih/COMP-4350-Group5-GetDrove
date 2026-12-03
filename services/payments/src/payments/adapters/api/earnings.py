"""Run the earnings-page queries (#164) in short read-only sessions."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from payments.adapters.persistence.earnings import SQLAlchemyEarnings
from payments.application.earnings import DriverEarnings, Term
from payments.domain.earnings import EarningsSummary, TripEarnings


def utc_now() -> datetime:
    return datetime.now(UTC)


class EarningsOperations:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        term: Term,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.sessions = sessions
        self.term = term
        self.clock = clock

    async def summary(self, driver_id: UUID, period: Literal["term", "all"]) -> EarningsSummary:
        async with self.sessions() as session, session.begin():
            earnings = DriverEarnings(SQLAlchemyEarnings(session), self.term, self.clock)
            return await earnings.summary(driver_id, period)

    async def trips(
        self, driver_id: UUID, period: Literal["term", "all"], limit: int, cursor: str | None
    ) -> tuple[list[TripEarnings], str | None]:
        async with self.sessions() as session, session.begin():
            earnings = DriverEarnings(SQLAlchemyEarnings(session), self.term, self.clock)
            return await earnings.trips(driver_id, period, limit, cursor)


def get_earnings(request: Request) -> EarningsOperations:
    return EarningsOperations(request.app.state.sessions, request.app.state.earnings_term)


EarningsService = Annotated[EarningsOperations, Depends(get_earnings)]

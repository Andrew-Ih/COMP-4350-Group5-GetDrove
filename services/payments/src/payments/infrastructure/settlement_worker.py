"""The weekly settlement's loop (#165): pays out due earnings, in batches, every so often.

Payouts are simulated: entries are marked ``SETTLED``; no money moves. Safe to run in
several copies of the service at once (each batch skips rows another is settling), and
after an outage the first pass settles everything that came due in the meantime.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from payments.adapters.persistence.earnings import SQLAlchemyEarnings
from payments.application.earnings import SettleEarnings

logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(UTC)


class SettlementWorker:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        *,
        clock: Callable[[], datetime] = utc_now,
        batch: int = 500,
        interval_seconds: float = 3600,
    ) -> None:
        self.sessions = sessions
        self.clock = clock
        self.batch = batch
        self.interval_seconds = interval_seconds

    async def run_once(self) -> int:
        """Settle everything due now, one batch per transaction; return how many."""
        total = 0
        while True:
            async with self.sessions() as session, session.begin():
                settled = await SettleEarnings(SQLAlchemyEarnings(session), self.batch)(
                    self.clock()
                )
            total += settled
            if settled < self.batch:
                break
        if total:
            logger.info("Weekly settlement paid out %d earnings entries", total)
        return total

    async def run(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                await self.run_once()
            except Exception:
                logger.exception("Weekly settlement failed; trying again next pass")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=self.interval_seconds)

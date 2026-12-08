"""Block, unblock and privately report another account."""

from uuid import UUID

from accounts.application.ports import Clock, UnitOfWork
from accounts.domain.errors import UserNotFoundError
from accounts.domain.safety import CannotBlockSelfError, Report, ReportReason
from events.catalog import UserBlocked


class BlockUser:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def __call__(self, blocker_id: UUID, blocked_id: UUID) -> None:
        if blocker_id == blocked_id:
            raise CannotBlockSelfError()
        async with self._uow as uow:
            if await uow.users.get(blocked_id) is None:
                raise UserNotFoundError()
            now = self._clock.now()
            if await uow.safety.block(blocker_id, blocked_id, now):
                await uow.events.publish(
                    UserBlocked(blocker_id=blocker_id, blocked_id=blocked_id, blocked_at=now)
                )
            await uow.commit()


class UnblockUser:
    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def __call__(self, blocker_id: UUID, blocked_id: UUID) -> None:
        async with self._uow as uow:
            if await uow.users.get(blocked_id) is None:
                raise UserNotFoundError()
            await uow.safety.unblock(blocker_id, blocked_id)
            await uow.commit()


class ReportUser:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def __call__(
        self,
        reporter_id: UUID,
        user_id: UUID,
        reason: ReportReason,
        trip_id: UUID | None,
        details: str | None,
    ) -> Report:
        report = Report(reporter_id, user_id, reason, trip_id, details, self._clock.now())
        async with self._uow as uow:
            if await uow.users.get(user_id) is None:
                raise UserNotFoundError()
            await uow.safety.report(report)
            await uow.commit()
        return report

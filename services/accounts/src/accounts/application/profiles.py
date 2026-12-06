"""Use cases for looking up other users (#143): the public profile any student can see,
and the batch lookup Trips uses for a driver's requests and auto-accept."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from accounts.application.ports import Clock, UnitOfWork
from accounts.application.reputation import refresh_rating_reputation
from accounts.domain.driver import Vehicle
from accounts.domain.errors import UserNotFoundError
from accounts.domain.reputation import Reputation
from accounts.domain.user import User


@dataclass(frozen=True)
class UserSummary:
    """What other people may know about a user. The API decides how much of it to show:
    the public profile drops the plate; Trips gets it, for riders accepted on a trip."""

    user: User
    reputation: Reputation
    is_driver: bool  # an approved driver
    vehicle: Vehicle | None  # approved drivers only


class GetPublicProfile:
    """GET /users/{id}/profile: 404 user_not_found for an unknown ID."""

    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def __call__(self, user_id: UUID) -> UserSummary:
        async with self._uow as uow:
            found = await _summaries(uow, [user_id], self._clock)
            if not found:
                raise UserNotFoundError("There's no user with this ID.")
            await uow.commit()
        return found[0]


class LookUpUsers:
    """GET /internal/users (for Trips): many users in one call, in the order asked, each
    once. Unknown IDs are left out."""

    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def __call__(self, user_ids: Sequence[UUID]) -> list[UserSummary]:
        async with self._uow as uow:
            found = await _summaries(uow, user_ids, self._clock)
            await uow.commit()
            return found


async def _summaries(uow: UnitOfWork, user_ids: Sequence[UUID], clock: Clock) -> list[UserSummary]:
    # Batch every lookup and refresh; 20 riders do not cause 20 rating queries.
    wanted = list(dict.fromkeys(user_ids))  # keeps the order, drops repeats
    users = {user.id: user for user in await uow.users.get_many(wanted)}
    drivers = await uow.drivers.get_many(users.keys())
    _, totals = await refresh_rating_reputation(uow, users.keys(), clock)
    reputations = await uow.reputation.get_many(users.keys())

    summaries = []
    for user_id in wanted:
        user = users.get(user_id)
        if user is None:
            continue
        profile = drivers.get(user_id)
        # Counters may advance independently after a read-only refresh. Ratings
        # always come from this request's authoritative visibility observation.
        total, count = totals[user_id]
        reputation = replace(
            reputations.get(user_id) or Reputation(user_id), rating_sum=total, rating_count=count
        )
        is_driver = profile is not None and profile.is_approved
        summaries.append(
            UserSummary(
                user=user,
                reputation=reputation,
                is_driver=is_driver,
                # A pending or rejected student's car isn't shown: they aren't driving.
                vehicle=profile.vehicle if profile is not None and is_driver else None,
            )
        )
    return summaries

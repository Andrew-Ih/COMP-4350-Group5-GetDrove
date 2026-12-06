"""One visibility rule for stored totals and public/internal profile responses (#168)."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from accounts.application.ports import Clock, UnitOfWork


async def refresh_rating_reputation(
    uow: UnitOfWork,
    user_ids: Collection[UUID],
    clock: Clock,
) -> tuple[datetime, dict[UUID, tuple[int, int]]]:
    wanted = sorted(set(user_ids))
    cached = await uow.reputation.get_many(wanted)
    now = clock.now()
    totals = await _visible_totals(uow, wanted, now)
    cached_totals = {user_id: (row.rating_sum, row.rating_count) for user_id, row in cached.items()}
    if all(cached_totals.get(user_id, (0, 0)) == total for user_id, total in totals.items()):
        # A missing row already represents zeros. Ordinary profile reads need
        # neither a write nor a row lock when the authoritative totals match.
        return now, totals

    # Serialize changed refreshes, then re-read at a fresh clock observation.
    # Never persist the optimistic snapshot: a concurrent writer may have won.
    await uow.reputation.lock_many(wanted)
    now = clock.now()
    totals = await _visible_totals(uow, wanted, now)
    await uow.reputation.save_rating_totals(totals)
    return now, totals


async def _visible_totals(
    uow: UnitOfWork,
    user_ids: Collection[UUID],
    now: datetime,
) -> dict[UUID, tuple[int, int]]:
    totals = {user_id: (0, 0) for user_id in user_ids}
    for rating in await uow.ratings.visible_received(user_ids, now):
        total, count = totals[rating.ratee_id]
        totals[rating.ratee_id] = (total + rating.stars, count + 1)
    return totals

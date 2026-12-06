"""Record completion facts, submit one rating and list the caller's pending pairs."""

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from accounts.application.ports import Clock, RatingRepository, ReputationRepository, UnitOfWork
from accounts.application.reputation import refresh_rating_reputation
from accounts.domain.ratings import (
    AlreadyRatedError,
    CannotRateSelfError,
    CompletedTrip,
    NotOnTripError,
    PendingRating,
    Rating,
    RatingWindow,
    TripNotCompletedError,
)


class RecordTripCompletion:
    """Called inside the stream consumer's transaction, including its deduplication row."""

    def __init__(self, repository: RatingRepository, reputation: ReputationRepository) -> None:
        self._repository, self._reputation = repository, reputation

    async def __call__(self, trip: CompletedTrip) -> None:
        # The consumer deduplicates event IDs, not trip IDs. Count even if this
        # occurrence's rating snapshot already exists, or direction is unknown.
        await self._reputation.increment_completed([trip.driver_id, *trip.rider_ids])
        if not await self._repository.record_completion(trip):
            return  # replay cannot reopen or extend a window, or repair historical direction
        if trip.direction is None:
            return  # keep completion facts, but no historical rating prompts/windows
        for rider_id in trip.rider_ids:
            await self._repository.add_window(RatingWindow.open(trip, rider_id))


@dataclass(frozen=True)
class SubmittedRating:
    rating: Rating
    visible_from: datetime | None


class SubmitRating:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def __call__(
        self, rater_id: UUID, trip_id: UUID, ratee_id: UUID, stars: int, comment: str | None
    ) -> SubmittedRating:
        if rater_id == ratee_id:
            raise CannotRateSelfError()
        async with self._uow as uow:
            trip = await uow.ratings.completion(trip_id)
            if trip is None:
                raise TripNotCompletedError()
            rider_id = trip.pair_rider(rater_id, ratee_id)
            window = await uow.ratings.window(trip_id, rider_id, for_update=True)
            # Sample after the lock: waiting must not let a submission cross the deadline.
            now = self._clock.now()
            trip.require_open(now)
            if window is None:
                raise NotOnTripError()
            if await uow.ratings.find(trip_id, rater_id, ratee_id) is not None:
                raise AlreadyRatedError()
            if len(await uow.users.get_many([rater_id, ratee_id])) != 2:
                raise NotOnTripError()
            rating = Rating(trip_id, rater_id, ratee_id, stars, comment, now)
            await uow.ratings.add(rating, rider_id)
            if await uow.ratings.find(trip_id, ratee_id, rater_id) is not None:
                window = replace(window, reveals_at=min(window.reveals_at, now))
                await uow.ratings.save_window(window)
            observed_at, _ = await refresh_rating_reputation(uow, [rater_id, ratee_id], self._clock)
            await uow.commit()
            return SubmittedRating(rating, rating.visible_from(window, observed_at))


class ListPendingRatings:
    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow, self._clock = uow, clock

    async def __call__(self, rater_id: UUID) -> list[PendingRating]:
        async with self._uow as uow:
            return await uow.ratings.pending(rater_id, self._clock.now())

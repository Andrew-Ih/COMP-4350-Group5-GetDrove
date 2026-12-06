"""Driver-rider rating pairs and their clocks (#167). No reputation aggregation."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

from common_web import ConflictError, ForbiddenError, InvalidInputError

SUBMISSION_WINDOW = timedelta(days=7)
BLIND_WINDOW = timedelta(hours=72)
Direction = Literal["to_campus", "from_campus"]


class CannotRateSelfError(InvalidInputError):
    code = "cannot_rate_self"
    title = "You cannot rate yourself"


class NotOnTripError(ForbiddenError):
    code = "not_on_trip"
    title = "You were not on this trip with them"


class TripNotCompletedError(ConflictError):
    code = "trip_not_completed"
    title = "The trip is not completed"


class RatingClosedError(ConflictError):
    code = "rating_closed"
    title = "The rating window has closed"


class AlreadyRatedError(ConflictError):
    code = "already_rated"
    title = "You have already rated this person for this trip"


@dataclass(frozen=True)
class CompletedTrip:
    trip_id: UUID
    driver_id: UUID
    rider_ids: tuple[UUID, ...]  # picked-up riders only, never no-shows
    departure_at: datetime
    completed_at: datetime
    direction: Direction | None

    def pair_rider(self, rater_id: UUID, ratee_id: UUID) -> UUID:
        if rater_id == ratee_id:
            raise CannotRateSelfError()
        if rater_id == self.driver_id and ratee_id in self.rider_ids:
            return ratee_id
        if ratee_id == self.driver_id and rater_id in self.rider_ids:
            return rater_id
        raise NotOnTripError()

    def require_open(self, now: datetime) -> None:
        if self.direction is None:
            raise RatingClosedError()
        if now < self.completed_at:
            raise TripNotCompletedError()
        if now >= self.completed_at + SUBMISSION_WINDOW:
            raise RatingClosedError()


@dataclass(frozen=True)
class RatingWindow:
    trip_id: UUID
    rider_id: UUID
    closes_at: datetime
    reveals_at: datetime  # scheduled release, brought forward by a reciprocal submission

    @classmethod
    def open(cls, trip: CompletedTrip, rider_id: UUID) -> "RatingWindow":
        return cls(
            trip.trip_id,
            rider_id,
            trip.completed_at + SUBMISSION_WINDOW,
            trip.completed_at + BLIND_WINDOW,
        )


@dataclass(frozen=True)
class Rating:
    trip_id: UUID
    rater_id: UUID
    ratee_id: UUID
    stars: int
    comment: str | None
    created_at: datetime
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.rater_id == self.ratee_id:
            raise CannotRateSelfError()
        if type(self.stars) is not int or not 1 <= self.stars <= 5:
            raise InvalidInputError("Use 1 to 5 stars.")
        if self.comment is not None and len(self.comment) > 500:
            raise InvalidInputError("Comments can contain at most 500 characters.")

    def visible_from(self, window: RatingWindow, now: datetime) -> datetime | None:
        at = max(self.created_at, window.reveals_at)
        return at if at <= now else None


@dataclass(frozen=True)
class PendingRating:
    trip_id: UUID
    departure_at: datetime
    direction: Direction
    ratee_id: UUID
    ratee_first_name: str
    ratee_role: Literal["driver", "rider"]
    closes_at: datetime

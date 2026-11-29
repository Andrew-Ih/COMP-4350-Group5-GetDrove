"""Passenger execution state, independent of a seat request's booking status."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from common_web.errors import ConflictError, ForbiddenError, NotFoundError


class TripNotStartableError(ConflictError):
    code = "trip_not_startable"
    title = "Only a scheduled trip can be started"


class TooEarlyToStartError(ConflictError):
    code = "too_early_to_start"
    title = "The trip can start from 30 minutes before departure"


class TripNotInProgressError(ConflictError):
    code = "trip_not_in_progress"
    title = "The trip is not in progress"


class PassengerAlreadyMarkedError(ConflictError):
    code = "passenger_already_marked"
    title = "The passenger has already been marked"


class PassengersNotMarkedError(ConflictError):
    code = "passengers_not_marked"
    title = "Every passenger must be marked before completing the trip"


class PassengerNotFoundError(NotFoundError):
    code = "passenger_not_found"
    title = "No passenger with this request ID on the trip"


class NotOnTripError(ForbiddenError):
    code = "not_on_trip"
    title = "Only the driver and accepted riders can see the trip day"


class TripCancelledError(ConflictError):
    code = "trip_cancelled"
    title = "The trip was cancelled"


class PassengerStatus(StrEnum):
    WAITING = "waiting"
    PICKED_UP = "picked_up"
    NO_SHOW = "no_show"


@dataclass
class TripPassenger:
    trip_id: UUID
    request_id: UUID
    rider_id: UUID
    pickup_label: str
    pickup_order: int | None
    status: PassengerStatus = PassengerStatus.WAITING
    marked_at: datetime | None = None

    def mark(self, outcome: PassengerStatus, now: datetime) -> None:
        if self.status is not PassengerStatus.WAITING:
            raise PassengerAlreadyMarkedError()
        if outcome not in (PassengerStatus.PICKED_UP, PassengerStatus.NO_SHOW):
            raise ValueError("A passenger outcome must be picked_up or no_show")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Passenger marking time must include a timezone")
        self.status = outcome
        self.marked_at = now

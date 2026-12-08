"""Interfaces used by Trips application use cases."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from trips.domain.auto_accept import AutoAcceptRules
from trips.domain.entities import Trip, TripSeries
from trips.domain.seat_request import RequestStatus, SeatRequest
from trips.domain.trip_execution import TripPassenger
from trips.domain.values import (
    Direction,
    Location,
    PickupOffer,
    Point,
    Quote,
    SearchWindow,
    TripMatch,
)


class TripRepository(Protocol):
    async def add(self, trip: Trip) -> None: ...

    async def get(self, trip_id: UUID) -> Trip | None:
        """The trip, whatever its status, or None if there's no trip with this ID."""
        ...

    async def search(
        self, window: SearchWindow, departs_after: datetime, exclude_driver_id: UUID
    ) -> list[Trip]:
        """Scheduled trips in this direction and time window, with a free seat, that haven't
        left yet, except the given driver's own."""
        ...

    async def list_by_driver(self, driver_id: UUID, now: datetime, *, past: bool) -> list[Trip]: ...

    async def get_active_or_upcoming_by_driver(self, driver_id: UUID, now: datetime) -> list[Trip]:
        """The driver's scheduled and in-progress trips that haven't arrived yet (#17)."""
        ...


class RiderTripRepository(Protocol):
    async def list_by_rider(
        self, rider_id: UUID, now: datetime, *, past: bool
    ) -> list[tuple[Trip, SeatRequest]]: ...


class TripSeriesRepository(Protocol):
    async def add(self, series: TripSeries) -> None: ...


class TripCancellationRepository(Protocol):
    async def get_for_update(self, trip_id: UUID) -> Trip | None: ...

    async def save_cancellation(self, trip: Trip) -> list[UUID]:
        """Persist the cancellation and return the riders whose requests were closed."""
        ...


class SeriesCancellationRepository(TripCancellationRepository, Protocol):
    async def get_cancellable_for_series(self, series_id: UUID, now: datetime) -> list[Trip]:
        """Lock scheduled future occurrences in a consistent order until transaction end."""
        ...


class TripSeriesLookup(Protocol):
    async def get_by_id(self, series_id: UUID) -> TripSeries | None: ...


class TripCancellationEvents(Protocol):
    async def trip_cancelled(self, trip: Trip, rider_ids: list[UUID]) -> None: ...

    async def driver_late_cancellation(self, trip: Trip, cancelled_at: datetime) -> None: ...


class TripExecutionLookup(Protocol):
    async def get(self, trip_id: UUID) -> Trip | None: ...
    async def get_for_update(self, trip_id: UUID) -> Trip | None: ...


class TripExecutionRepository(Protocol):
    async def accepted(self, trip_id: UUID) -> list[TripPassenger]: ...
    async def passengers(self, trip_id: UUID) -> list[TripPassenger]: ...
    async def save_trip(self, trip: Trip) -> None: ...
    async def add_passengers(self, passengers: list[TripPassenger]) -> None: ...
    async def save_passenger(self, passenger: TripPassenger) -> None: ...
    async def expire_pending(self, trip_id: UUID, now: datetime) -> list[tuple[UUID, UUID]]:
        """Expire pending requests and return their (request_id, rider_id) pairs."""
        ...


class TripExecutionEvents(Protocol):
    async def trip_started(self, trip: Trip, passengers: list[TripPassenger]) -> None: ...
    async def request_expired(
        self, trip: Trip, request_id: UUID, rider_id: UUID, now: datetime
    ) -> None: ...
    async def passenger_marked(self, trip: Trip, passenger: TripPassenger) -> None: ...
    async def trip_completed(self, trip: Trip, passengers: list[TripPassenger]) -> None: ...


@dataclass(frozen=True)
class PlannedStop:
    request_id: UUID
    order: int
    planned_at: datetime


@dataclass(frozen=True)
class PickupPlan:
    stops: list[PlannedStop]
    planned_arrival_at: datetime


class PickupPlanService(Protocol):
    async def get_plan(self, trip_id: UUID) -> PickupPlan | None:
        """None if Routing cannot provide a valid plan; never fabricate planned times."""
        ...


class RiderRequestLookup(Protocol):
    """What the trip detail needs from seat requests (#350)."""

    async def get_active_for_trip(self, trip_id: UUID, rider_id: UUID) -> SeatRequest | None:
        """The rider's pending or accepted request on this trip, if any."""
        ...


class ApprovedDrivers(Protocol):
    """Trips' copy of which students are approved to drive (#11), kept up to date from
    Accounts' DriverApproved and DriverRejected events. Read locally, so posting doesn't
    call Accounts, and an approval counts straight away, without logging in again."""

    async def is_approved(self, driver_id: UUID) -> bool: ...


class TripEvents(Protocol):
    async def trip_posted(self, trip_id: UUID) -> None:
        """Record TripPosted in the same transaction as the Trip."""
        ...


@dataclass(frozen=True)
class RouteEstimate:
    distance_meters: int
    duration_seconds: int


@dataclass(frozen=True)
class RiderProfile:
    id: UUID
    first_name: str
    rating: float | None
    rating_count: int
    no_show_count: int


@dataclass(frozen=True)
class DriverVehicle:
    """The driver's vehicle, with its plate (#361): only for the driver and their accepted
    riders."""

    make: str
    model: str
    colour: str
    plate: str


class DriverVehicleLookup(Protocol):
    async def get_vehicle(self, driver_id: UUID) -> DriverVehicle | None:
        """The driver's vehicle from Accounts (#143), or None if they have none (only approved
        drivers do) or Accounts doesn't know them. Raise AccountsUnavailableError if Accounts
        can't answer."""
        ...


class BlockLookup(Protocol):
    async def get_blocked_user_ids(self, user_id: UUID) -> set[UUID]:
        """Everyone this user blocked or was blocked by, from Accounts (#174).

        Raise AccountsUnavailableError if block status cannot be established. Only a
        valid response with no block partners may return an empty set.
        """
        ...


class RiderProfileService(Protocol):
    async def get_many(self, rider_ids: Sequence[UUID]) -> dict[UUID, RiderProfile]:
        """Names, ratings and no-shows for these riders in as few calls as possible.

        Unknown IDs are left out. Raise AccountsUnavailableError if Accounts can't answer.
        """
        ...


class RoutingService(Protocol):
    async def compute_route(
        self,
        trip_id: UUID,
        origin: Location,
        destination: Location,
        driver_id: UUID,
        direction: Direction,
    ) -> RouteEstimate:
        """``driver_id`` and ``direction`` let Routing show the whole route to the driver
        only, and hide the driver's own end from everyone else (#135)."""
        ...

    async def match(self, rider: Point, trip_ids: Sequence[UUID]) -> list[TripMatch]:
        """The trips the rider can walk to, with a pickup point for each. Raise
        RoutingUnavailableError if Routing can't answer."""
        ...

    async def pickup_points(
        self, trip_id: UUID, rider: Point, limit: int, exclude: Sequence[str]
    ) -> list[PickupOffer]:
        """Up to ``limit`` pickup points on the trip's route for the rider, best first, never
        one in ``exclude`` (#29). Empty if the route doesn't pass within walking distance, or
        the trip has no route. Raise RoutingUnavailableError if Routing can't answer."""
        ...


class PricingService(Protocol):
    async def quote(self, distance_meters: int) -> Quote:
        """The rider's share for riding this far. Raise PricingUnavailableError if Payments
        can't answer."""
        ...

    async def quote_many(self, distances_meters: Sequence[int]) -> list[Quote]:
        """``quote`` for each distance, in the same order, in as few calls as possible
        (#192). Raise PricingUnavailableError if Payments can't answer."""
        ...


class RiderCardService(Protocol):
    async def has_card(self, rider_id: UUID) -> bool:
        """Return saved-card status.

        Raise CardStatusUnavailableError if the status cannot be determined.
        """
        ...


class SeatRequestRepository(Protocol):
    async def lock_rider(self, rider_id: UUID) -> None:
        """Until the transaction ends, makes the rider's other seat requests wait (#359), so
        checking for an overlapping request and saving the new one happen one at a time for
        each rider. Other riders aren't affected."""
        ...

    async def add(self, request: SeatRequest) -> None: ...

    async def get(self, request_id: UUID) -> SeatRequest | None: ...

    async def get_active_for_trip(self, trip_id: UUID, rider_id: UUID) -> SeatRequest | None:
        """The rider's pending or accepted request on this trip, if any."""
        ...

    async def has_overlapping_active_request(
        self, rider_id: UUID, starts_at: datetime, ends_at: datetime
    ) -> bool:
        """Whether a pending or accepted request is on a trip overlapping this time."""
        ...

    async def list_accepted_pickups(self, trip_id: UUID) -> list[Location]: ...

    async def list_open_for_trip(self, trip_id: UUID) -> list[SeatRequest]:
        """The trip's pending requests first, then accepted ones, oldest first in each."""
        ...

    async def save_decision(self, request: SeatRequest, *, expected: RequestStatus) -> bool:
        """Save the request's new status only if it is still `expected`. False if not."""
        ...

    async def take_seat(self, trip_id: UUID) -> bool:
        """Take one seat in a single atomic update. False if none is left (#47)."""
        ...

    async def lock_trip(self, trip_id: UUID) -> None:
        """Locks the trip until the transaction ends, so its pickup order changes one
        accept, decline or cancel at a time (#310, #360)."""
        ...

    async def release_seat(self, trip_id: UUID) -> None:
        """Give one seat back (#48)."""
        ...

    async def place_accepted(self, request: SeatRequest, *, position: int | None) -> int:
        """Number a just-accepted request in the pickup order and push later ones down."""
        ...

    async def renumber_accepted(self, trip_id: UUID) -> None:
        """Number the trip's accepted requests 1..n in their current order."""
        ...


class SeatRequestEvents(Protocol):
    async def seat_requested(self, request: SeatRequest, trip: Trip) -> None: ...

    async def request_accepted(self, request: SeatRequest, trip: Trip) -> None: ...

    async def request_declined(
        self, request: SeatRequest, trip: Trip, *, was_accepted: bool
    ) -> None: ...

    async def request_cancelled(
        self, request: SeatRequest, trip: Trip, *, was_accepted: bool
    ) -> None: ...


class AutoAcceptRulesRepository(Protocol):
    """Each driver's auto-accept rules (#42)."""

    async def get(self, driver_id: UUID) -> AutoAcceptRules | None:
        """The driver's saved rules, or None if they've never set any."""
        ...

    async def save(self, driver_id: UUID, rules: AutoAcceptRules) -> None:
        """Saves the rules, replacing any the driver had."""
        ...


@dataclass(frozen=True)
class ShareClaims:
    trip_id: UUID
    request_id: UUID
    expires_at: datetime


class ShareTokens(Protocol):
    def issue(self, claims: ShareClaims) -> str: ...

    def read(self, token: str) -> ShareClaims | None:
        """None if the token is malformed or its signature is wrong. Expiry is checked by
        the use case, not here."""
        ...


class ShareRequestLookup(Protocol):
    """The two seat-request reads sharing needs."""

    async def get(self, request_id: UUID) -> SeatRequest | None: ...

    async def get_active_for_trip(self, trip_id: UUID, rider_id: UUID) -> SeatRequest | None: ...

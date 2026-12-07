"""Create a share link (#79) and open one (#80, #81)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from trips.application.ports import (
    DriverVehicle,
    DriverVehicleLookup,
    PickupPlan,
    PickupPlanService,
    PlannedStop,
    RiderProfile,
    RiderProfileService,
    ShareClaims,
    ShareRequestLookup,
    ShareTokens,
    TripExecutionLookup,
    TripExecutionRepository,
)
from trips.domain.entities import Trip
from trips.domain.errors import TripNotFoundError
from trips.domain.request_errors import AccountsUnavailableError
from trips.domain.seat_request import RequestStatus, SeatRequest
from trips.domain.sharing import (
    NotAcceptedRiderError,
    ShareLinkExpiredError,
    ShareLinkNotFoundError,
    TripNotShareableError,
    share_expiry,
)
from trips.domain.trip_execution import PassengerStatus
from trips.domain.values import TripStatus

FOLLOWABLE = frozenset({TripStatus.SCHEDULED, TripStatus.IN_PROGRESS})


async def _still_on_board(
    trip: Trip, request: SeatRequest, passengers: TripExecutionRepository
) -> bool:
    """Accepted and not marked a no-show (D9). The roster only exists once the trip starts."""
    if request.status is not RequestStatus.ACCEPTED:
        return False
    if trip.status is not TripStatus.IN_PROGRESS:
        return True
    roster = await passengers.passengers(trip.id)
    return not any(
        p.request_id == request.id and p.status is PassengerStatus.NO_SHOW for p in roster
    )


@dataclass(frozen=True)
class ShareTarget:
    trip: Trip
    request: SeatRequest


@dataclass(frozen=True)
class IssuedShare:
    token: str
    expires_at: datetime


class ShareTrip:
    """Split in two so the pickup-plan HTTP call happens after the database session."""

    def __init__(
        self,
        trips: TripExecutionLookup,
        requests: ShareRequestLookup,
        passengers: TripExecutionRepository,
        tokens: ShareTokens,
    ) -> None:
        self.trips = trips
        self.requests = requests
        self.passengers = passengers
        self.tokens = tokens

    async def authorize(self, trip_id: UUID, rider_id: UUID) -> ShareTarget:
        trip = await self.trips.get(trip_id)
        if trip is None:
            raise TripNotFoundError()
        request = await self.requests.get_active_for_trip(trip_id, rider_id)
        if request is None or request.status is not RequestStatus.ACCEPTED:
            raise NotAcceptedRiderError()
        if trip.status not in FOLLOWABLE:
            raise TripNotShareableError()
        if not await _still_on_board(trip, request, self.passengers):
            raise NotAcceptedRiderError()
        return ShareTarget(trip, request)

    def issue(self, target: ShareTarget, plan: PickupPlan | None) -> IssuedShare:
        expires_at = share_expiry(
            target.trip.departure_at, None if plan is None else plan.planned_arrival_at
        )
        token = self.tokens.issue(ShareClaims(target.trip.id, target.request.id, expires_at))
        return IssuedShare(token, expires_at)


@dataclass(frozen=True)
class LoadedShare:
    trip: Trip
    request: SeatRequest


class ViewSharedTrip:
    def __init__(
        self,
        trips: TripExecutionLookup,
        requests: ShareRequestLookup,
        passengers: TripExecutionRepository,
        tokens: ShareTokens,
        clock: Callable[[], datetime],
    ) -> None:
        self.trips = trips
        self.requests = requests
        self.passengers = passengers
        self.tokens = tokens
        self.clock = clock

    async def load(self, token: str) -> LoadedShare:
        claims = self.tokens.read(token)
        if claims is None:
            raise ShareLinkNotFoundError()
        if self.clock() >= claims.expires_at:
            raise ShareLinkExpiredError()
        trip = await self.trips.get(claims.trip_id)
        request = await self.requests.get(claims.request_id)
        if trip is None or request is None or request.trip_id != trip.id:
            raise ShareLinkNotFoundError()
        if trip.status not in FOLLOWABLE or not await _still_on_board(
            trip, request, self.passengers
        ):
            raise ShareLinkExpiredError()
        return LoadedShare(trip, request)


@dataclass(frozen=True)
class SharedTripResult:
    loaded: LoadedShare
    rider: RiderProfile
    driver: RiderProfile
    vehicle: DriverVehicle | None
    plan: PickupPlan | None
    stop: PlannedStop | None


async def enrich_shared_trip(
    loaded: LoadedShare,
    profiles: RiderProfileService,
    vehicles: DriverVehicleLookup,
    plans: PickupPlanService,
) -> SharedTripResult:
    ids = [loaded.trip.driver_id, loaded.request.rider_id]
    people = await profiles.get_many(ids)
    if any(user_id not in people for user_id in ids):
        raise AccountsUnavailableError("Accounts did not return the names for a shared trip.")
    vehicle = await vehicles.get_vehicle(loaded.trip.driver_id)
    plan = await plans.get_plan(loaded.trip.id)
    stop = (
        None
        if plan is None
        else next((s for s in plan.stops if s.request_id == loaded.request.id), None)
    )
    return SharedTripResult(
        loaded,
        people[loaded.request.rider_id],
        people[loaded.trip.driver_id],
        vehicle,
        plan,
        stop,
    )

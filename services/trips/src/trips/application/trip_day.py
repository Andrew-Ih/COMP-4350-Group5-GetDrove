"""Read and change one occurrence's execution under the existing trip-row lock."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from trips.application.ports import (
    DriverVehicle,
    DriverVehicleLookup,
    PickupPlan,
    PickupPlanService,
    RiderProfile,
    RiderProfileService,
    TripCancellationRepository,
    TripExecutionEvents,
    TripExecutionRepository,
)
from trips.domain.entities import Trip
from trips.domain.errors import TripNotFoundError
from trips.domain.request_errors import AccountsUnavailableError
from trips.domain.trip_execution import (
    NotOnTripError,
    PassengerNotFoundError,
    PassengerStatus,
    TripCancelledError,
    TripPassenger,
)
from trips.domain.values import TripStatus

TripAction = Literal["start", "picked_up", "no_show", "complete"]


@dataclass
class LoadedTripDay:
    trip: Trip
    passengers: list[TripPassenger]
    viewer_is_driver: bool
    passenger_count: int
    request_ids: frozenset[UUID]


@dataclass
class TripDayResult:
    loaded: LoadedTripDay
    profiles: dict[UUID, RiderProfile]
    vehicle: DriverVehicle | None
    plan: PickupPlan | None


class TripDay:
    def __init__(
        self,
        trips: TripCancellationRepository,
        repository: TripExecutionRepository,
        events: TripExecutionEvents,
        clock: Callable[[], datetime],
    ) -> None:
        self.trips = trips
        self.repository = repository
        self.events = events
        self.clock = clock

    async def load(self, trip_id: UUID, viewer_id: UUID, *, mutation: bool) -> LoadedTripDay:
        # The same lock as cancellation and request decisions. Reading the roster under
        # this lock also prevents a GET from combining old trip state with a new roster.
        trip = await self.trips.get_for_update(trip_id)
        if trip is None:
            raise TripNotFoundError()
        driver = trip.driver_id == viewer_id
        if mutation:
            trip.require_driver(viewer_id)
        passengers = (
            await self.repository.accepted(trip_id)
            if trip.status is TripStatus.SCHEDULED
            else await self.repository.passengers(trip_id)
        )
        if not driver and not any(p.rider_id == viewer_id for p in passengers):
            raise NotOnTripError()
        if not mutation and trip.status is TripStatus.CANCELLED:
            raise TripCancelledError()
        count = len(passengers)
        request_ids = frozenset(p.request_id for p in passengers)
        if not driver:
            passengers = [p for p in passengers if p.rider_id == viewer_id]
        return LoadedTripDay(trip, passengers, driver, count, request_ids)

    async def act(
        self,
        loaded: LoadedTripDay,
        action: TripAction,
        driver_id: UUID,
        request_id: UUID | None = None,
    ) -> None:
        trip, passengers = loaded.trip, loaded.passengers
        passenger = self.transition(loaded, action, driver_id, request_id)
        if action == "start":
            await self.repository.add_passengers(passengers)
            await self.repository.expire_pending(trip.id)
            await self.events.trip_started(trip, passengers)
        elif action == "complete":
            await self.events.trip_completed(trip, passengers)
        else:
            if passenger is None:
                raise PassengerNotFoundError()
            await self.repository.save_passenger(passenger)
            await self.events.passenger_marked(trip, passenger)
        await self.repository.save_trip(trip)

    def validate(
        self,
        loaded: LoadedTripDay,
        action: TripAction,
        driver_id: UUID,
        request_id: UUID | None,
    ) -> None:
        """Reject invalid actions before remote lookups without changing the snapshot."""
        self.transition(deepcopy(loaded), action, driver_id, request_id)

    def transition(
        self,
        loaded: LoadedTripDay,
        action: TripAction,
        driver_id: UUID,
        request_id: UUID | None,
    ) -> TripPassenger | None:
        trip, passengers = loaded.trip, loaded.passengers
        now = self.clock()
        if action == "start":
            trip.start(driver_id, now)
        elif action == "complete":
            trip.complete(driver_id, passengers, now)
        else:
            trip.require_driver(driver_id)
            trip.require_in_progress()
            passenger = next((p for p in passengers if p.request_id == request_id), None)
            if passenger is None:
                raise PassengerNotFoundError()
            passenger.mark(PassengerStatus(action), now)
            return passenger
        return None


async def enrich_trip_day(
    loaded: LoadedTripDay,
    profiles: RiderProfileService,
    vehicles: DriverVehicleLookup,
    plans: PickupPlanService,
) -> TripDayResult:
    ids = [loaded.trip.driver_id, *(p.rider_id for p in loaded.passengers)]
    people = await profiles.get_many(ids)
    if any(user_id not in people for user_id in ids):
        raise AccountsUnavailableError("Accounts did not return everyone needed for the trip day.")
    vehicle = await vehicles.get_vehicle(loaded.trip.driver_id)
    plan = await plans.get_plan(loaded.trip.id)
    return TripDayResult(loaded, people, vehicle, plan)

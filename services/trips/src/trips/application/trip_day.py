"""Trip-day reads and transactional lifecycle actions for one occurrence."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from trips.application.ports import (
    DriverVehicle,
    DriverVehicleLookup,
    PickupPlan,
    PickupPlanService,
    PlannedStop,
    RiderProfile,
    RiderProfileService,
    TripExecutionEvents,
    TripExecutionLookup,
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
    passengers: list[tuple[TripPassenger, PlannedStop | None]]


class TripDay:
    def __init__(
        self,
        trips: TripExecutionLookup,
        repository: TripExecutionRepository,
        events: TripExecutionEvents,
        clock: Callable[[], datetime],
    ) -> None:
        self.trips = trips
        self.repository = repository
        self.events = events
        self.clock = clock

    async def load(self, trip_id: UUID, viewer_id: UUID, *, mutation: bool) -> LoadedTripDay:
        trip = (
            await self.trips.get_for_update(trip_id) if mutation else await self.trips.get(trip_id)
        )
        if trip is None:
            raise TripNotFoundError()
        if not mutation and trip.status is TripStatus.CANCELLED:
            raise TripCancelledError()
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
        now = self.clock()
        if action == "start":
            trip.start(driver_id, now)
            await self.repository.add_passengers(passengers)
            expired = await self.repository.expire_pending(trip.id, now)
            await self.events.trip_started(trip, passengers)
            for expired_request_id, rider_id in expired:
                await self.events.request_expired(trip, expired_request_id, rider_id, now)
        elif action == "complete":
            trip.complete(driver_id, passengers, now)
            await self.events.trip_completed(trip, passengers)
        else:
            trip.require_driver(driver_id)
            trip.require_in_progress()
            passenger = next((p for p in passengers if p.request_id == request_id), None)
            if passenger is None:
                raise PassengerNotFoundError()
            passenger.mark(PassengerStatus(action), now)
            await self.repository.save_passenger(passenger)
            await self.events.passenger_marked(trip, passenger)
        await self.repository.save_trip(trip)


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
    if plan is not None and {s.request_id for s in plan.stops} != loaded.request_ids:
        plan = None
    stops = {} if plan is None else {s.request_id: s for s in plan.stops}
    passengers = [(p, stops.get(p.request_id)) for p in loaded.passengers]
    # Stable ordering retains stored pickup order when no plan is available.
    passengers.sort(key=lambda item: (item[1] is None, 0 if item[1] is None else item[1].order))
    return TripDayResult(loaded, people, vehicle, plan, passengers)

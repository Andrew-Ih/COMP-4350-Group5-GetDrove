from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from routing.application.ports import AcceptedStop, StoredPlan
from routing.application.stop_plans import StopPlans
from routing.domain.values import LatLng

TRIP = uuid4()
DEPARTURE = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
START, END = LatLng(lat=0, lng=0), LatLng(lat=0, lng=10)


class FakeStops:
    def __init__(self) -> None:
        self.rows: dict[UUID, AcceptedStop] = {}

    async def add(self, stop: AcceptedStop) -> None:
        self.rows.setdefault(stop.request_id, stop)

    async def remove(self, request_id: UUID) -> None:
        self.rows.pop(request_id, None)

    async def list_for_trip(self, trip_id: UUID) -> list[AcceptedStop]:
        return [s for s in self.rows.values() if s.trip_id == trip_id]

    async def delete_for_trip(self, trip_id: UUID) -> None:
        self.rows = {k: v for k, v in self.rows.items() if v.trip_id != trip_id}


class FakePlans:
    def __init__(self) -> None:
        self.plan: StoredPlan | None = None

    async def get(self, trip_id: UUID) -> StoredPlan | None:
        return self.plan

    async def save(self, plan: StoredPlan) -> None:
        if self.plan is None or not self.plan.frozen:
            self.plan = plan

    async def freeze(self, trip_id: UUID) -> None:
        if self.plan is not None:
            self.plan = replace(self.plan, frozen=True)

    async def delete(self, trip_id: UUID) -> None:
        self.plan = None


class FakeRoutes:
    async def route_ends(self, trip_id: UUID) -> tuple[LatLng, LatLng] | None:
        return START, END


class FakeDriving:
    async def durations(self, points: list[LatLng]) -> list[list[float]]:
        return [[abs(a.lng - b.lng) for b in points] for a in points]


class FakeLifecycle:
    def __init__(self) -> None:
        self.states: dict[UUID, str] = {}

    async def get(self, trip_id: UUID) -> str | None:
        return self.states.get(trip_id)

    async def mark(self, trip_id: UUID, state: str) -> None:
        if self.states.get(trip_id) != "ended":
            self.states[trip_id] = state


class FakeLock:
    def __init__(self) -> None:
        self.taken: list[UUID] = []

    async def acquire(self, trip_id: UUID) -> None:
        self.taken.append(trip_id)


class FakeRemoved:
    def __init__(self) -> None:
        self.ids: dict[UUID, UUID] = {}

    async def add(self, request_id: UUID, trip_id: UUID) -> None:
        self.ids[request_id] = trip_id

    async def contains(self, request_id: UUID) -> bool:
        return request_id in self.ids

    async def delete_for_trip(self, trip_id: UUID) -> None:
        self.ids = {k: v for k, v in self.ids.items() if v != trip_id}


def stop(lng: float, direction: str | None = None) -> AcceptedStop:
    return AcceptedStop(uuid4(), TRIP, uuid4(), LatLng(lat=0, lng=lng), DEPARTURE, direction)


def build() -> tuple[StopPlans, FakeStops, FakePlans]:
    stops, plans = FakeStops(), FakePlans()
    service = StopPlans(
        stops,
        plans,
        FakeLifecycle(),
        FakeRemoved(),
        FakeLock(),
        FakeRoutes(),
        FakeDriving(),  # type: ignore[arg-type]
    )
    return service, stops, plans


async def test_accepting_makes_a_plan_with_a_pickup_time_and_arrival() -> None:
    service, _, plans = build()

    await service.accepted(stop(4))

    assert plans.plan is not None
    assert plans.plan.version == 1
    assert plans.plan.stops[0].pickup_at == DEPARTURE + timedelta(seconds=4)
    assert plans.plan.arrival_at == DEPARTURE + timedelta(seconds=10)


async def test_a_second_rider_reorders_the_plan() -> None:
    service, _, plans = build()
    far, near = stop(8), stop(3)

    await service.accepted(far)
    await service.accepted(near)

    assert plans.plan is not None
    assert plans.plan.version == 2
    assert [s.request_id for s in plans.plan.stops] == [near.request_id, far.request_id]


async def test_the_same_accept_twice_keeps_one_stop() -> None:
    service, stops, plans = build()
    rider = stop(4)

    await service.accepted(rider)
    await service.accepted(rider)

    assert len(stops.rows) == 1
    assert plans.plan is not None
    assert len(plans.plan.stops) == 1


async def test_a_rider_leaving_removes_their_pickup() -> None:
    service, _, plans = build()
    leaving, staying = stop(3), stop(8)
    await service.accepted(leaving)
    await service.accepted(staying)

    await service.left(TRIP, leaving.request_id)

    assert plans.plan is not None
    assert [s.request_id for s in plans.plan.stops] == [staying.request_id]


async def test_the_last_rider_leaving_removes_the_plan() -> None:
    service, _, plans = build()
    rider = stop(4)
    await service.accepted(rider)

    await service.left(TRIP, rider.request_id)

    assert plans.plan is None


async def test_nothing_changes_after_the_trip_starts() -> None:
    service, stops, plans = build()
    rider = stop(4)
    await service.accepted(rider)
    await service.started(TRIP)
    frozen = plans.plan

    await service.accepted(stop(6))
    await service.left(TRIP, rider.request_id)

    assert plans.plan == frozen
    assert frozen is not None
    assert frozen.frozen
    assert len(stops.rows) == 1


async def test_ending_the_trip_deletes_the_plan_and_stops() -> None:
    service, stops, plans = build()
    await service.accepted(stop(4))

    await service.ended(TRIP)

    assert plans.plan is None
    assert stops.rows == {}


async def test_leaving_campus_the_plan_ends_at_the_last_drop_off() -> None:
    service, _, plans = build()

    await service.accepted(stop(4, "from_campus"))

    assert plans.plan is not None
    assert plans.plan.arrival_at == DEPARTURE + timedelta(seconds=4)  # not the route's 10 s


async def test_the_plan_says_when_it_was_computed() -> None:
    plans, stops = FakePlans(), FakeStops()
    now = datetime(2026, 12, 1, 11, 0, tzinfo=UTC)
    service = StopPlans(
        stops,
        plans,
        FakeLifecycle(),
        FakeRemoved(),
        FakeLock(),
        FakeRoutes(),  # type: ignore[arg-type]
        FakeDriving(),  # type: ignore[arg-type]
        clock=lambda: now,
    )

    await service.accepted(stop(4))

    assert plans.plan is not None
    assert plans.plan.computed_at == now


async def test_an_accept_arriving_after_the_trip_started_is_ignored_even_with_no_plan() -> None:
    """A retried RequestAccepted can be handled after TripStarted: there was no plan to freeze."""
    service, stops, plans = build()

    await service.started(TRIP)
    await service.accepted(stop(4))

    assert plans.plan is None
    assert stops.rows == {}


async def test_an_accept_replayed_after_the_trip_ended_changes_nothing() -> None:
    service, stops, plans = build()
    rider = stop(4)
    await service.accepted(rider)
    await service.ended(TRIP)

    await service.accepted(rider)

    assert plans.plan is None
    assert stops.rows == {}


async def test_a_rider_leaving_after_the_trip_ended_changes_nothing() -> None:
    service, stops, plans = build()
    await service.ended(TRIP)

    await service.left(TRIP, uuid4())

    assert plans.plan is None
    assert stops.rows == {}


async def test_a_trip_that_ended_cannot_start_again() -> None:
    service, _, plans = build()
    await service.ended(TRIP)

    await service.started(TRIP)
    await service.accepted(stop(4))

    assert plans.plan is None


@pytest.mark.parametrize("change", ["accepted", "left", "started", "ended"])
async def test_every_change_takes_the_trips_lock(change: str) -> None:
    lock = FakeLock()
    service = StopPlans(
        FakeStops(),
        FakePlans(),
        FakeLifecycle(),
        FakeRemoved(),
        lock,
        FakeRoutes(),
        FakeDriving(),  # type: ignore[arg-type]
    )
    actions = {
        "accepted": lambda: service.accepted(stop(4)),
        "left": lambda: service.left(TRIP, uuid4()),
        "started": lambda: service.started(TRIP),
        "ended": lambda: service.ended(TRIP),
    }

    await actions[change]()

    assert lock.taken == [TRIP]


async def test_an_accept_retried_after_the_rider_left_does_not_bring_them_back() -> None:
    service, stops, plans = build()
    rider = stop(4)
    await service.accepted(rider)
    await service.left(TRIP, rider.request_id)

    await service.accepted(rider)

    assert plans.plan is None
    assert stops.rows == {}


async def test_a_leave_seen_before_its_accept_keeps_the_rider_out() -> None:
    service, stops, plans = build()
    rider = stop(4)

    await service.left(TRIP, rider.request_id)
    await service.accepted(rider)

    assert plans.plan is None
    assert stops.rows == {}


async def test_one_rider_leaving_does_not_keep_other_riders_out() -> None:
    service, _, plans = build()
    leaving, joining = stop(3), stop(6)
    await service.accepted(leaving)
    await service.left(TRIP, leaving.request_id)

    await service.accepted(joining)
    await service.accepted(leaving)  # retried, and ignored

    assert plans.plan is not None
    assert [s.request_id for s in plans.plan.stops] == [joining.request_id]

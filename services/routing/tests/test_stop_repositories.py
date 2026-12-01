"""Integration tests for the accepted stops and pickup plan repositories (real PostgreSQL)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from routing.adapters.persistence.stops import (
    SQLAlchemyAcceptedStopRepository,
    SQLAlchemyRemovedRequestRepository,
    SQLAlchemyStopPlanRepository,
    SQLAlchemyTripLifecycleRepository,
)
from routing.application.ports import AcceptedStop, PlannedStop, StoredPlan
from routing.domain.values import LatLng
from routing.infrastructure.settings import get_settings

pytestmark = pytest.mark.usefixtures("routing_database")

DEPARTURE = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(get_settings().database_url)
    try:
        async with AsyncSession(engine) as session:
            yield session
            # No commit: closing the session rolls back test data.
    finally:
        await engine.dispose()


def stop(trip_id: UUID, lng: float = -97.15, direction: str | None = None) -> AcceptedStop:
    return AcceptedStop(uuid4(), trip_id, uuid4(), LatLng(lat=49.82, lng=lng), DEPARTURE, direction)


def plan(trip_id: UUID, version: int = 1, *, frozen: bool = False) -> StoredPlan:
    rider = PlannedStop(uuid4(), uuid4(), 49.82, -97.15, DEPARTURE + timedelta(minutes=5))
    return StoredPlan(
        trip_id=trip_id,
        version=version,
        stops=(rider,),
        duration_seconds=900,
        departure_at=DEPARTURE,
        arrival_at=DEPARTURE + timedelta(minutes=15),
        computed_at=DEPARTURE - timedelta(minutes=version),
        frozen=frozen,
    )


# ---------------------------------------------------------------- accepted stops


async def test_a_stop_comes_back_as_saved(session: AsyncSession) -> None:
    repository = SQLAlchemyAcceptedStopRepository(session)
    saved = stop(uuid4(), direction="from_campus")

    await repository.add(saved)

    assert await repository.list_for_trip(saved.trip_id) == [saved]


async def test_adding_the_same_stop_twice_keeps_one_row(session: AsyncSession) -> None:
    repository = SQLAlchemyAcceptedStopRepository(session)
    saved = stop(uuid4())

    await repository.add(saved)
    await repository.add(saved)

    assert await repository.list_for_trip(saved.trip_id) == [saved]


async def test_stops_are_listed_per_trip(session: AsyncSession) -> None:
    repository = SQLAlchemyAcceptedStopRepository(session)
    mine, other = uuid4(), uuid4()
    first, second, elsewhere = stop(mine), stop(mine), stop(other)
    for item in (first, second, elsewhere):
        await repository.add(item)

    listed = await repository.list_for_trip(mine)

    assert {s.request_id for s in listed} == {first.request_id, second.request_id}


async def test_removing_a_stop_leaves_the_others(session: AsyncSession) -> None:
    repository = SQLAlchemyAcceptedStopRepository(session)
    trip = uuid4()
    leaving, staying = stop(trip), stop(trip)
    await repository.add(leaving)
    await repository.add(staying)

    await repository.remove(leaving.request_id)
    await repository.remove(leaving.request_id)  # safe to repeat

    assert await repository.list_for_trip(trip) == [staying]


async def test_deleting_a_trips_stops_leaves_other_trips(session: AsyncSession) -> None:
    repository = SQLAlchemyAcceptedStopRepository(session)
    gone, kept = uuid4(), uuid4()
    await repository.add(stop(gone))
    survivor = stop(kept)
    await repository.add(survivor)

    await repository.delete_for_trip(gone)

    assert await repository.list_for_trip(gone) == []
    assert await repository.list_for_trip(kept) == [survivor]


# ---------------------------------------------------------------- pickup plans


async def test_a_plan_comes_back_as_saved(session: AsyncSession) -> None:
    repository = SQLAlchemyStopPlanRepository(session)
    saved = plan(uuid4())

    await repository.save(saved)

    assert await repository.get(saved.trip_id) == saved


async def test_an_unknown_trip_has_no_plan(session: AsyncSession) -> None:
    assert await SQLAlchemyStopPlanRepository(session).get(uuid4()) is None


async def test_saving_again_replaces_an_unfrozen_plan(session: AsyncSession) -> None:
    repository = SQLAlchemyStopPlanRepository(session)
    trip = uuid4()
    await repository.save(plan(trip, 1))
    newer = plan(trip, 2)

    await repository.save(newer)

    assert await repository.get(trip) == newer


async def test_a_frozen_plan_is_never_replaced(session: AsyncSession) -> None:
    repository = SQLAlchemyStopPlanRepository(session)
    trip = uuid4()
    first = plan(trip, 1)
    await repository.save(first)
    await repository.freeze(trip)

    await repository.save(plan(trip, 2))

    stored = await repository.get(trip)
    assert stored is not None
    assert stored.frozen
    assert stored.version == 1
    assert stored.stops == first.stops


async def test_freezing_twice_or_with_no_plan_is_fine(session: AsyncSession) -> None:
    repository = SQLAlchemyStopPlanRepository(session)
    trip = uuid4()

    await repository.freeze(trip)  # no plan: nothing happens
    await repository.save(plan(trip))
    await repository.freeze(trip)
    await repository.freeze(trip)

    stored = await repository.get(trip)
    assert stored is not None and stored.frozen


async def test_deleting_a_plan(session: AsyncSession) -> None:
    repository = SQLAlchemyStopPlanRepository(session)
    trip = uuid4()
    await repository.save(plan(trip))

    await repository.delete(trip)

    assert await repository.get(trip) is None


async def test_a_trip_with_no_events_has_no_state(session: AsyncSession) -> None:
    assert await SQLAlchemyTripLifecycleRepository(session).get(uuid4()) is None


async def test_a_started_trip_can_end(session: AsyncSession) -> None:
    repository = SQLAlchemyTripLifecycleRepository(session)
    trip = uuid4()

    await repository.mark(trip, "started")
    assert await repository.get(trip) == "started"
    await repository.mark(trip, "ended")

    assert await repository.get(trip) == "ended"


async def test_an_ended_trip_never_goes_back_to_started(session: AsyncSession) -> None:
    repository = SQLAlchemyTripLifecycleRepository(session)
    trip = uuid4()
    await repository.mark(trip, "ended")

    await repository.mark(trip, "started")

    assert await repository.get(trip) == "ended"


async def test_marking_the_same_state_twice_is_fine(session: AsyncSession) -> None:
    repository = SQLAlchemyTripLifecycleRepository(session)
    trip = uuid4()

    await repository.mark(trip, "started")
    await repository.mark(trip, "started")

    assert await repository.get(trip) == "started"


async def test_a_removed_request_is_remembered_until_its_trip_is_forgotten(
    session: AsyncSession,
) -> None:
    repository = SQLAlchemyRemovedRequestRepository(session)
    trip, request, other = uuid4(), uuid4(), uuid4()
    assert not await repository.contains(request)

    await repository.add(request, trip)
    await repository.add(request, trip)  # safe to repeat
    await repository.add(other, uuid4())

    assert await repository.contains(request)
    await repository.delete_for_trip(trip)
    assert not await repository.contains(request)
    assert await repository.contains(other)

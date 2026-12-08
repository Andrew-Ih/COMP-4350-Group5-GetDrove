"""Events for one trip arriving at once (#161), in separate transactions on real PostgreSQL."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from routing.adapters.persistence.locks import SQLAlchemyTripLock
from routing.adapters.persistence.stops import (
    SQLAlchemyAcceptedStopRepository,
    SQLAlchemyRemovedRequestRepository,
    SQLAlchemyStopPlanRepository,
    SQLAlchemyTripLifecycleRepository,
)
from routing.adapters.persistence.tables import (
    accepted_stops,
    removed_requests,
    stop_sequences,
    trip_lifecycles,
)
from routing.application.ports import AcceptedStop, StoredPlan
from routing.application.stop_plans import StopPlans
from routing.domain.values import LatLng
from routing.infrastructure.settings import get_settings

pytestmark = pytest.mark.usefixtures("routing_database")

DEPARTURE = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
START, END = LatLng(lat=49.8, lng=-97.0), LatLng(lat=49.8, lng=-97.0 + 10)

type Action = Callable[[StopPlans], Awaitable[None]]


class Routes:
    async def route_ends(self, trip_id: UUID) -> tuple[LatLng, LatLng]:
        return START, END


class SlowDriving:
    """Slow enough that transactions without a lock would each plan before the others commit."""

    async def durations(self, points: list[LatLng]) -> list[list[float]]:
        await asyncio.sleep(0.1)
        return [[abs(a.lng - b.lng) for b in points] for a in points]


@dataclass
class Trip:
    id: UUID
    sessions: async_sessionmaker[AsyncSession]

    async def run(self, action: Action) -> None:
        """One event handled the way the consumer does it: its own transaction."""
        async with self.sessions() as session, session.begin():
            await action(
                StopPlans(
                    SQLAlchemyAcceptedStopRepository(session),
                    SQLAlchemyStopPlanRepository(session),
                    SQLAlchemyTripLifecycleRepository(session),
                    SQLAlchemyRemovedRequestRepository(session),
                    SQLAlchemyTripLock(session),
                    Routes(),  # type: ignore[arg-type]
                    SlowDriving(),  # type: ignore[arg-type]
                )
            )

    def stop(self, east: float) -> AcceptedStop:
        point = LatLng(lat=49.8, lng=-97.0 + east)
        return AcceptedStop(uuid4(), self.id, uuid4(), point, DEPARTURE)

    async def plan(self) -> StoredPlan | None:
        async with self.sessions() as session:
            return await SQLAlchemyStopPlanRepository(session).get(self.id)

    async def stops(self) -> list[AcceptedStop]:
        async with self.sessions() as session:
            return await SQLAlchemyAcceptedStopRepository(session).list_for_trip(self.id)


def accepting(stop: AcceptedStop) -> Action:
    async def action(service: StopPlans) -> None:
        await service.accepted(stop)

    return action


def leaving(stop: AcceptedStop) -> Action:
    async def action(service: StopPlans) -> None:
        await service.left(stop.trip_id, stop.request_id)

    return action


async def starting(service: StopPlans) -> None:
    await service.started(TRIP_UNDER_TEST[0])


async def ending(service: StopPlans) -> None:
    await service.ended(TRIP_UNDER_TEST[0])


TRIP_UNDER_TEST: list[UUID] = [uuid4()]


@pytest.fixture
async def trip() -> AsyncIterator[Trip]:
    engine = create_async_engine(get_settings().database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    current = Trip(uuid4(), sessions)
    TRIP_UNDER_TEST[0] = current.id
    try:
        yield current
    finally:
        async with sessions.begin() as session:
            for table in (accepted_stops, removed_requests, stop_sequences, trip_lifecycles):
                await session.execute(delete(table).where(table.c.trip_id == current.id))
        await engine.dispose()


async def test_riders_accepted_at_once_all_end_up_in_the_plan(trip: Trip) -> None:
    riders = [trip.stop(east) for east in (2, 4, 6, 8)]

    await asyncio.gather(*(trip.run(accepting(rider)) for rider in reversed(riders)))

    plan = await trip.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [r.request_id for r in riders]
    assert len(await trip.stops()) == 4


async def test_an_accept_racing_a_leave_gives_the_right_roster(trip: Trip) -> None:
    staying, leaving_rider, joining = trip.stop(2), trip.stop(4), trip.stop(6)
    await trip.run(accepting(staying))
    await trip.run(accepting(leaving_rider))

    await asyncio.gather(trip.run(accepting(joining)), trip.run(leaving(leaving_rider)))

    plan = await trip.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [staying.request_id, joining.request_id]


async def test_a_start_racing_an_accept_leaves_a_fixed_plan(trip: Trip) -> None:
    first, second = trip.stop(2), trip.stop(4)
    await trip.run(accepting(first))

    await asyncio.gather(trip.run(accepting(second)), trip.run(starting))

    plan = await trip.plan()
    assert plan is not None
    assert plan.frozen
    riders = [s.request_id for s in plan.stops]
    assert riders in ([first.request_id], [first.request_id, second.request_id])


async def test_an_end_racing_an_accept_leaves_nothing_behind(trip: Trip) -> None:
    await asyncio.gather(trip.run(accepting(trip.stop(2))), trip.run(ending))

    assert await trip.plan() is None
    assert await trip.stops() == []


async def test_a_leave_racing_its_accept_never_leaves_the_rider_in_the_plan(
    trip: Trip,
) -> None:
    staying, leaving_rider = trip.stop(2), trip.stop(4)
    await trip.run(accepting(staying))

    await asyncio.gather(trip.run(accepting(leaving_rider)), trip.run(leaving(leaving_rider)))

    plan = await trip.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [staying.request_id]
    assert len(await trip.stops()) == 1

"""Routing's event handlers through a real Redis stream and PostgreSQL (#161): each event,
PaymentFailed, and events that arrive twice, late or after the trip is over."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from events import EventEnvelope, EventPayload
from events.catalog import (
    PaymentFailed,
    RequestAccepted,
    RequestCancelled,
    RequestDeclined,
    TripCancelled,
    TripCompleted,
    TripStarted,
)
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD
from routing.adapters.events.handlers import register_handlers
from routing.adapters.persistence.repository import SQLAlchemyRouteRepository
from routing.adapters.persistence.stops import (
    SQLAlchemyAcceptedStopRepository,
    SQLAlchemyStopPlanRepository,
    SQLAlchemyTripLifecycleRepository,
)
from routing.adapters.persistence.tables import (
    accepted_stops,
    routes,
    stop_sequences,
    trip_lifecycles,
)
from routing.adapters.persistence.tables import consumer as consumer_tables
from routing.application.ports import AcceptedStop, StoredPlan, TripState
from routing.domain.corridor import sample_route
from routing.domain.entities import Route
from routing.domain.errors import RoutingEngineUnavailableError
from routing.domain.values import Direction, LatLng
from routing.infrastructure.settings import get_settings

pytestmark = pytest.mark.usefixtures("routing_database")

DEPARTURE = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
START, END = LatLng(lat=49.8, lng=-97.20), LatLng(lat=49.8, lng=-97.10)


class DrivingByLongitude:
    """1000 seconds per degree of longitude, so a stop's place on the route is easy to read:
    0.02 degrees from the start is 20 s in. ``down`` makes OSRM fail."""

    def __init__(self) -> None:
        self.down = False

    async def durations(self, points: list[LatLng]) -> list[list[float]]:
        if self.down:
            raise RoutingEngineUnavailableError()
        return [[abs(a.lng - b.lng) * 1000 for b in points] for a in points]


class DetourPlans:
    def __init__(self) -> None:
        self.forgotten: list[UUID] = []

    async def forget(self, trip_id: UUID) -> None:
        self.forgotten.append(trip_id)


@dataclass
class Routing:
    redis: Redis
    streams: dict[str, str]
    sessions: async_sessionmaker[AsyncSession]
    consumer: StreamConsumer
    driving: DrivingByLongitude
    detours: DetourPlans
    trip_id: UUID
    driver_id: UUID

    async def send(
        self, payload: EventPayload, *, stream: str = "trips", times: int = 1
    ) -> EventEnvelope:
        envelope = EventEnvelope.wrap(payload, producer=stream)
        for _ in range(times):  # the relay can send the same event twice
            await self.redis.xadd(self.streams[stream], {ENVELOPE_FIELD: envelope.to_json()})
        await self.consumer.process_once(block_ms=0)
        return envelope

    def accepted(self, east: float, *, coordinates: bool = True) -> RequestAccepted:
        """A rider accepted ``east`` degrees of longitude along the route."""
        return RequestAccepted(
            request_id=uuid4(),
            trip_id=self.trip_id,
            rider_id=uuid4(),
            driver_id=self.driver_id,
            departure_at=DEPARTURE,
            pickup_label="Pembina pickup",
            direction="to_campus",
            amount_cents=400,
            auto_accepted=False,
            pickup_lat=START.lat if coordinates else None,
            pickup_lng=START.lng + east if coordinates else None,
        )

    def started(self) -> TripStarted:
        return TripStarted(
            trip_id=self.trip_id, driver_id=self.driver_id, started_at=DEPARTURE, rider_ids=[]
        )

    def cancelled(self) -> TripCancelled:
        return TripCancelled(
            trip_id=self.trip_id,
            driver_id=self.driver_id,
            series_id=None,
            departure_at=DEPARTURE,
            rider_ids=[],
        )

    def completed(self) -> TripCompleted:
        return TripCompleted(
            trip_id=self.trip_id,
            driver_id=self.driver_id,
            departure_at=DEPARTURE,
            completed_at=DEPARTURE + timedelta(minutes=30),
            passengers=[],
        )

    async def plan(self) -> StoredPlan | None:
        async with self.sessions() as session:
            return await SQLAlchemyStopPlanRepository(session).get(self.trip_id)

    async def stops(self) -> list[AcceptedStop]:
        async with self.sessions() as session:
            return await SQLAlchemyAcceptedStopRepository(session).list_for_trip(self.trip_id)

    async def state(self) -> TripState | None:
        async with self.sessions() as session:
            return await SQLAlchemyTripLifecycleRepository(session).get(self.trip_id)

    async def handled(self, envelope: EventEnvelope) -> int:
        processed = consumer_tables.processed
        async with self.sessions() as session:
            found = await session.scalar(
                select(func.count())
                .select_from(processed)
                .where(processed.c.event_id == envelope.event_id)
            )
            return found or 0


def leaves(kind: str, accepted: RequestAccepted) -> tuple[EventPayload, str]:
    """The event that takes an accepted rider out of the plan, and the stream it is on."""
    ids = {
        "request_id": accepted.request_id,
        "trip_id": accepted.trip_id,
        "rider_id": accepted.rider_id,
    }
    if kind == "cancelled":
        return RequestCancelled(**ids, driver_id=accepted.driver_id, was_accepted=True), "trips"
    if kind == "declined":
        return RequestDeclined(**ids, driver_id=accepted.driver_id, was_accepted=True), "trips"
    return PaymentFailed(**ids, reason="card_declined"), "payments"


LEAVING = ["cancelled", "declined", "payment_failed"]


@pytest.fixture
async def routing(redis_url: str) -> AsyncIterator[Routing]:
    redis = Redis.from_url(redis_url)
    engine = create_async_engine(get_settings().database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    suffix = uuid4().hex  # each test reads its own streams
    streams = {
        "trips": f"events.trips.test-{suffix}",
        "payments": f"events.payments.test-{suffix}",
    }
    consumer = StreamConsumer(
        redis=redis,
        session_factory=sessions,
        group="routing",
        streams=list(streams.values()),
        tables=consumer_tables,
        retry_after_ms=0,  # a failed event is tried again on the next read
    )
    driving, detours = DrivingByLongitude(), DetourPlans()
    register_handlers(consumer, detours, driving)  # type: ignore[arg-type]
    await consumer.ensure_groups()

    trip_id, driver_id = uuid4(), uuid4()
    route = Route(
        trip_id=trip_id,
        path=(START, END),
        distance_meters=8000,
        duration_seconds=100,
        driver_id=driver_id,
        direction=Direction.TO_CAMPUS,
    )
    async with sessions.begin() as session:
        await SQLAlchemyRouteRepository(session).save(route, sample_route(route))
    try:
        yield Routing(redis, streams, sessions, consumer, driving, detours, trip_id, driver_id)
    finally:
        async with sessions.begin() as session:
            for table in (accepted_stops, stop_sequences, trip_lifecycles, routes):
                await session.execute(delete(table).where(table.c.trip_id == trip_id))
        await redis.delete(*streams.values())
        await redis.aclose()
        await engine.dispose()


# ---------------------------------------------------------------- RequestAccepted


async def test_an_accepted_rider_gets_a_planned_pickup_time_and_arrival(routing: Routing) -> None:
    rider = routing.accepted(0.02)

    await routing.send(rider)

    plan = await routing.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [rider.request_id]
    assert plan.stops[0].pickup_at == DEPARTURE + timedelta(seconds=20)
    assert plan.arrival_at == DEPARTURE + timedelta(seconds=100)
    assert not plan.frozen
    assert routing.trip_id in routing.detours.forgotten


async def test_riders_are_planned_in_the_order_along_the_route(routing: Routing) -> None:
    far, near = routing.accepted(0.05), routing.accepted(0.02)

    await routing.send(far)
    await routing.send(near)

    plan = await routing.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [near.request_id, far.request_id]
    assert plan.version == 2


async def test_an_accept_from_before_coordinates_existed_is_handled_but_not_planned(
    routing: Routing,
) -> None:
    envelope = await routing.send(routing.accepted(0.02, coordinates=False))

    assert await routing.plan() is None
    assert await routing.stops() == []
    assert await routing.handled(envelope) == 1  # not retried, not parked


# ---------------------------------------------------------------- riders leaving


@pytest.mark.parametrize("kind", LEAVING)
async def test_a_rider_leaving_is_taken_out_of_the_plan(routing: Routing, kind: str) -> None:
    leaving, staying = routing.accepted(0.02), routing.accepted(0.05)
    await routing.send(leaving)
    await routing.send(staying)

    payload, stream = leaves(kind, leaving)
    await routing.send(payload, stream=stream)

    plan = await routing.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [staying.request_id]


@pytest.mark.parametrize("kind", LEAVING)
async def test_the_last_rider_leaving_removes_the_plan(routing: Routing, kind: str) -> None:
    rider = routing.accepted(0.02)
    await routing.send(rider)

    payload, stream = leaves(kind, rider)
    await routing.send(payload, stream=stream)

    assert await routing.plan() is None
    assert await routing.stops() == []


@pytest.mark.parametrize("kind", LEAVING)
async def test_a_leave_handled_before_its_accept_keeps_the_rider_out(
    routing: Routing, kind: str
) -> None:
    rider = routing.accepted(0.02)
    payload, stream = leaves(kind, rider)

    await routing.send(payload, stream=stream)
    await routing.send(rider)

    assert await routing.plan() is None
    assert await routing.stops() == []


@pytest.mark.parametrize("kind", LEAVING)
async def test_an_accept_retried_after_the_rider_left_is_ignored(
    routing: Routing, kind: str
) -> None:
    """OSRM is down when the accept arrives, the rider leaves while it waits to be retried,
    and the retry then succeeds."""
    rider = routing.accepted(0.02)
    routing.driving.down = True
    await routing.send(rider)  # fails, stays pending

    payload, stream = leaves(kind, rider)
    await routing.send(payload, stream=stream)  # handled; the accept is retried and fails again
    routing.driving.down = False
    await routing.consumer.process_once(block_ms=0)  # the accept is retried and succeeds

    assert await routing.plan() is None
    assert await routing.stops() == []


@pytest.mark.parametrize("kind", LEAVING)
async def test_an_accept_replayed_after_the_rider_left_is_ignored(
    routing: Routing, kind: str
) -> None:
    rider, staying = routing.accepted(0.02), routing.accepted(0.05)
    await routing.send(rider)
    await routing.send(staying)
    payload, stream = leaves(kind, rider)
    await routing.send(payload, stream=stream)

    await routing.send(rider)  # a new delivery of the same accept

    plan = await routing.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [staying.request_id]


# ---------------------------------------------------------------- the trip's lifecycle


async def test_trip_started_fixes_the_plan(routing: Routing) -> None:
    rider = routing.accepted(0.02)
    await routing.send(rider)

    await routing.send(routing.started())
    await routing.send(routing.accepted(0.05))  # accepted too late to be added

    plan = await routing.plan()
    assert plan is not None
    assert plan.frozen
    assert plan.version == 1
    assert [s.request_id for s in plan.stops] == [rider.request_id]
    assert await routing.state() == "started"


async def test_a_rider_leaving_after_the_trip_started_changes_nothing(routing: Routing) -> None:
    rider = routing.accepted(0.02)
    await routing.send(rider)
    await routing.send(routing.started())

    payload, stream = leaves("payment_failed", rider)
    await routing.send(payload, stream=stream)

    plan = await routing.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [rider.request_id]


async def test_trip_cancelled_removes_the_plan_and_stops(routing: Routing) -> None:
    await routing.send(routing.accepted(0.02))

    await routing.send(routing.cancelled())

    assert await routing.plan() is None
    assert await routing.stops() == []
    assert await routing.state() == "ended"
    assert routing.trip_id in routing.detours.forgotten


@pytest.mark.parametrize("direction", [None, "to_campus", "from_campus"])
async def test_trip_completed_removes_the_plan_and_stops(
    routing: Routing, direction: str | None
) -> None:
    await routing.send(routing.accepted(0.02))
    await routing.send(routing.started())

    event = routing.completed()
    if direction is not None:
        event = event.model_copy(update={"direction": direction})
    await routing.send(event)

    assert await routing.plan() is None
    assert await routing.stops() == []
    assert await routing.state() == "ended"


# ---------------------------------------------------------------- late and repeated events


async def test_an_accept_arriving_after_the_trip_started_is_ignored_with_no_plan(
    routing: Routing,
) -> None:
    await routing.send(routing.started())

    envelope = await routing.send(routing.accepted(0.02))

    assert await routing.plan() is None
    assert await routing.stops() == []
    assert await routing.handled(envelope) == 1


@pytest.mark.parametrize("ending", ["cancelled", "completed"])
async def test_an_accept_replayed_after_the_trip_ended_does_not_bring_the_plan_back(
    routing: Routing, ending: str
) -> None:
    rider = routing.accepted(0.02)
    await routing.send(rider)
    await routing.send(routing.cancelled() if ending == "cancelled" else routing.completed())

    await routing.send(rider)  # the relay sends it again later, as a new delivery

    assert await routing.plan() is None
    assert await routing.stops() == []


async def test_a_trip_that_ended_cannot_be_started_again(routing: Routing) -> None:
    await routing.send(routing.cancelled())

    await routing.send(routing.started())

    assert await routing.state() == "ended"


async def test_the_same_event_delivered_twice_is_handled_once(routing: Routing) -> None:
    envelope = await routing.send(routing.accepted(0.02), times=2)

    plan = await routing.plan()
    assert plan is not None
    assert plan.version == 1
    assert await routing.handled(envelope) == 1


async def test_an_accept_retried_after_the_trip_started_is_ignored(routing: Routing) -> None:
    """The case that needs the lifecycle: OSRM is down when the accept arrives, the trip
    starts while it waits to be retried, and the retry then succeeds."""
    routing.driving.down = True
    await routing.send(routing.accepted(0.02))  # fails, stays pending
    assert await routing.stops() == []  # nothing was kept from the failed attempt

    await routing.send(routing.started())  # also retries the accept, which fails again
    routing.driving.down = False
    await routing.consumer.process_once(block_ms=0)  # the accept is retried and succeeds

    assert await routing.state() == "started"
    assert await routing.plan() is None
    assert await routing.stops() == []


async def test_an_accept_that_fails_is_planned_when_it_is_retried(routing: Routing) -> None:
    rider = routing.accepted(0.02)
    routing.driving.down = True
    await routing.send(rider)
    assert await routing.plan() is None

    routing.driving.down = False
    await routing.consumer.process_once(block_ms=0)

    plan = await routing.plan()
    assert plan is not None
    assert [s.request_id for s in plan.stops] == [rider.request_id]

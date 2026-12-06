"""GET /internal/trips/{tripId}/pickup-plan with a real database (#160)."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from routing.adapters.persistence.stops import SQLAlchemyStopPlanRepository
from routing.adapters.persistence.tables import stop_sequences
from routing.application.ports import PlannedStop, StoredPlan
from routing.infrastructure.main import create_app
from routing.infrastructure.settings import get_settings

pytestmark = pytest.mark.usefixtures("routing_database")

DEPARTURE = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


@dataclass
class Api:
    client: AsyncClient
    sessions: async_sessionmaker[AsyncSession]
    trips: list[UUID] = field(default_factory=list)

    async def store(self, *, frozen: bool = False) -> StoredPlan:
        first = PlannedStop(uuid4(), uuid4(), 49.82, -97.15, DEPARTURE + timedelta(minutes=5))
        second = PlannedStop(uuid4(), uuid4(), 49.83, -97.14, DEPARTURE + timedelta(minutes=9))
        plan = StoredPlan(
            trip_id=uuid4(),
            version=2,
            stops=(first, second),
            duration_seconds=1200,
            departure_at=DEPARTURE,
            arrival_at=DEPARTURE + timedelta(minutes=20),
            computed_at=DEPARTURE - timedelta(minutes=1),
            frozen=frozen,
        )
        self.trips.append(plan.trip_id)
        async with self.sessions.begin() as session:
            await SQLAlchemyStopPlanRepository(session).save(plan)
        return plan


@pytest.fixture
async def api() -> AsyncIterator[Api]:
    engine = create_async_engine(get_settings().database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    app = create_app()
    app.state.session_factory = sessions
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            current = Api(client, sessions)
            yield current
    finally:
        async with sessions.begin() as session:
            await session.execute(
                delete(stop_sequences).where(stop_sequences.c.trip_id.in_(current.trips))
            )
        await engine.dispose()


async def test_the_plan_lists_the_stops_in_order(api: Api) -> None:
    plan = await api.store()

    response = await api.client.get(f"/internal/trips/{plan.trip_id}/pickup-plan")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["tripId"] == str(plan.trip_id)
    assert [(s["requestId"], s["order"]) for s in body["stops"]] == [
        (str(plan.stops[0].request_id), 1),
        (str(plan.stops[1].request_id), 2),
    ]
    assert datetime.fromisoformat(body["stops"][0]["plannedAt"]) == plan.stops[0].pickup_at
    assert datetime.fromisoformat(body["plannedArrivalAt"]) == plan.arrival_at
    assert datetime.fromisoformat(body["computedAt"]) == plan.computed_at
    assert body["fixed"] is False


async def test_a_started_trips_plan_is_fixed(api: Api) -> None:
    plan = await api.store()
    async with api.sessions.begin() as session:
        await SQLAlchemyStopPlanRepository(session).freeze(plan.trip_id)

    response = await api.client.get(f"/internal/trips/{plan.trip_id}/pickup-plan")

    assert response.json()["fixed"] is True


async def test_a_trip_with_no_plan_is_404(api: Api) -> None:
    response = await api.client.get(f"/internal/trips/{uuid4()}/pickup-plan")

    assert response.status_code == 404
    assert response.json()["code"] == "trip_not_found"


async def test_a_bad_trip_id_is_422(api: Api) -> None:
    response = await api.client.get("/internal/trips/not-a-uuid/pickup-plan")

    assert response.status_code == 422

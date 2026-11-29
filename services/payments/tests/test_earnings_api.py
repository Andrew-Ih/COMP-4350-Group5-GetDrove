"""GET /earnings and /earnings/trips with a real database (#164), and the hold keeping its
trip's direction."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from common_security.testing import TestAuth
from events import EventEnvelope
from events.catalog import RequestAccepted
from payments.adapters.api.earnings import EarningsOperations, get_earnings
from payments.adapters.hold_events import schedule_accepted
from payments.adapters.persistence.holds import SQLAlchemyHolds
from payments.adapters.persistence.tables import earnings_entries, payment_holds
from payments.application.earnings import Term
from payments.infrastructure.main import create_app

TERM = Term("Summer term 2026", date(2026, 7, 6), date(2026, 7, 31))
NOW = datetime(2026, 7, 22, 17, 0, tzinfo=UTC)
IN_TERM = datetime(2026, 7, 8, 15, 0, tzinfo=UTC)
BEFORE_TERM = datetime(2026, 6, 24, 15, 0, tzinfo=UTC)


@pytest.fixture
async def sessions(payments_database: str):
    engine = create_async_engine(payments_database, hide_parameters=True)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.fixture
def api(sessions):
    app = create_app()
    app.dependency_overrides[get_earnings] = lambda: EarningsOperations(sessions, TERM, lambda: NOW)
    auth = TestAuth()
    auth.install(app)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test"), auth


async def earned(
    sessions: async_sessionmaker[AsyncSession],
    driver: UUID,
    trip: UUID,
    *,
    cents: int = 500,
    captured: datetime = IN_TERM,
    direction: str | None = "from_campus",
    with_hold: bool = True,
    settled: bool = False,
) -> None:
    request = uuid4()
    departure = captured - timedelta(minutes=40)
    async with sessions() as session, session.begin():
        if with_hold:
            await session.execute(
                insert(payment_holds).values(
                    request_id=request,
                    trip_id=trip,
                    rider_id=uuid4(),
                    driver_id=driver,
                    amount_cents=cents,
                    currency="CAD",
                    departure_at=departure,
                    authorize_at=departure - timedelta(hours=1),
                    status="CAPTURED",
                    direction=direction,
                )
            )
        await session.execute(
            insert(earnings_entries).values(
                payment_id=request,
                request_id=request,
                trip_id=trip,
                driver_id=driver,
                rider_id=uuid4(),
                amount_cents=cents,
                currency="CAD",
                reason="trip_completed",
                captured_at=captured,
                settles_on=date(2026, 7, 13),
                status="SETTLED" if settled else "PENDING",
                settled_at=captured + timedelta(days=5) if settled else None,
            )
        )


async def test_the_summary_is_this_drivers_term_only(api, sessions) -> None:
    client, auth = api
    trip = uuid4()
    await earned(sessions, auth.user_id, trip, cents=500)
    await earned(sessions, auth.user_id, trip, cents=450, settled=True)
    await earned(sessions, auth.user_id, uuid4(), cents=999, captured=BEFORE_TERM)
    await earned(sessions, uuid4(), uuid4(), cents=777)  # another driver's

    response = await client.get("/earnings", headers=auth.headers())

    assert response.status_code == 200
    body = response.json()
    assert body["period"] == {
        "kind": "term",
        "label": "Summer term 2026",
        "startsOn": "2026-07-06",
        "endsOn": "2026-07-31",
    }
    assert (body["totalCents"], body["pendingCents"], body["settledCents"]) == (950, 500, 450)
    assert (body["tripCount"], body["seatCount"], body["pendingTripCount"]) == (1, 2, 1)
    assert body["nextPayoutOn"] == "2026-07-13"
    assert body["weeks"][0] == {"weekStart": "2026-07-06", "amountCents": 950}
    assert body["currency"] == "CAD"


async def test_all_time_includes_earlier_charges(api, sessions) -> None:
    client, auth = api
    await earned(sessions, auth.user_id, uuid4(), cents=500)
    await earned(sessions, auth.user_id, uuid4(), cents=300, captured=BEFORE_TERM)

    body = (await client.get("/earnings?period=all", headers=auth.headers())).json()

    assert body["period"]["kind"] == "all"
    assert (body["period"]["startsOn"], body["period"]["endsOn"]) == (None, None)
    assert (body["totalCents"], body["tripCount"]) == (800, 2)
    assert body["weeks"][0] == {"weekStart": "2026-06-22", "amountCents": 300}


async def test_a_driver_with_no_earnings_gets_zeros(api) -> None:
    client, auth = api

    body = (await client.get("/earnings", headers=auth.headers())).json()

    assert (body["totalCents"], body["tripCount"], body["nextPayoutOn"]) == (0, 0, None)
    assert [week["amountCents"] for week in body["weeks"]] == [0, 0, 0]


async def test_trips_come_with_their_departure_and_direction(api, sessions) -> None:
    client, auth = api
    trip = uuid4()
    await earned(sessions, auth.user_id, trip, cents=500, direction="from_campus")
    await earned(sessions, auth.user_id, trip, cents=450, direction="from_campus")

    body = (await client.get("/earnings/trips", headers=auth.headers())).json()

    assert body == {
        "items": [
            {
                "tripId": str(trip),
                "departureAt": "2026-07-08T14:20:00Z",
                "direction": "from_campus",
                "riderCount": 2,
                "amountCents": 950,
                "status": "pending",
                "settlesOn": "2026-07-13",
            }
        ],
        "nextCursor": None,
    }


@pytest.mark.parametrize("missing", ["direction", "hold"])
async def test_a_trip_with_no_recorded_direction_shows_as_to_campus(
    api, sessions, missing: str
) -> None:
    """Holds saved before Payments kept the direction (#164)."""
    client, auth = api
    await earned(sessions, auth.user_id, uuid4(), direction=None, with_hold=missing == "direction")

    [item] = (await client.get("/earnings/trips", headers=auth.headers())).json()["items"]

    assert item["direction"] == "to_campus"


async def test_trips_page_with_a_cursor(api, sessions) -> None:
    client, auth = api
    for day in range(3):
        await earned(sessions, auth.user_id, uuid4(), captured=IN_TERM + timedelta(days=day))

    first = (await client.get("/earnings/trips?limit=2", headers=auth.headers())).json()
    second = (
        await client.get(
            f"/earnings/trips?limit=2&cursor={first['nextCursor']}", headers=auth.headers()
        )
    ).json()

    assert len(first["items"]) == 2 and first["nextCursor"] is not None
    assert len(second["items"]) == 1 and second["nextCursor"] is None
    assert first["items"][0]["departureAt"] > first["items"][1]["departureAt"]


async def test_a_bad_cursor_is_422(api) -> None:
    client, auth = api

    response = await client.get("/earnings/trips?cursor=nonsense", headers=auth.headers())

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"


# ---------------------------------------------------------------- the hold keeps the direction


async def test_an_accepted_request_saves_which_way_the_trip_goes(sessions) -> None:
    data = RequestAccepted(
        request_id=uuid4(),
        trip_id=uuid4(),
        rider_id=uuid4(),
        driver_id=uuid4(),
        departure_at=datetime.now(UTC) + timedelta(hours=12),
        pickup_label="Test pickup",
        direction="from_campus",
        amount_cents=625,
        currency="CAD",
        auto_accepted=False,
    )
    event = EventEnvelope.wrap(data, producer="trips", correlation_id=str(uuid4()))

    async with sessions() as session, session.begin():
        await schedule_accepted(event, session)
    async with sessions() as session:
        hold = await SQLAlchemyHolds(session).get(data.request_id)

    assert hold is not None and hold.direction == "from_campus"

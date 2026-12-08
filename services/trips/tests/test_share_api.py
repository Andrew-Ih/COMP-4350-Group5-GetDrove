"""The share endpoints end to end, with the runner replaced: this is where the public
response is checked, since it's the privacy boundary."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from trips.adapters.api.dependencies import IssuedLink, get_share, share_url
from trips.domain.request_errors import AccountsUnavailableError
from trips.domain.values import Direction, TripStatus
from trips.infrastructure.main import create_app

DEPARTURE = datetime(2026, 12, 7, 16, 0, tzinfo=UTC)
ARRIVAL = datetime(2026, 12, 7, 16, 40, tzinfo=UTC)
PICKUP_AT = datetime(2026, 12, 7, 16, 10, tzinfo=UTC)
SAMPLE_VALUE = "abc"

PUBLIC_FIELDS = {
    "status",
    "direction",
    "departureAt",
    "driverFirstName",
    "vehicle",
    "riderFirstName",
    "pickupLabel",
    "plannedPickupAt",
    "plannedArrivalAt",
    "campusLabel",
}


class _Runner:
    def __init__(
        self,
        *,
        result: Any = None,
        link: IssuedLink | None = None,
        error: Exception | None = None,
    ) -> None:
        self.result = result
        self.link = link
        self.error = error

    async def view(self, token: str) -> Any:
        if self.error:
            raise self.error
        return self.result

    async def create(self, trip_id: Any, rider_id: Any) -> Any:
        if self.error:
            raise self.error
        return self.link


def _result(
    *, direction: Direction = Direction.TO_CAMPUS, vehicle: bool = True, plan: bool = True
) -> tuple[SimpleNamespace, list[str]]:
    """A shared trip full of private values, and those values, so a test can check that
    none of them reach the public page."""
    private_ids = [uuid4(), uuid4(), uuid4(), uuid4()]
    trip = SimpleNamespace(
        id=private_ids[0],
        driver_id=private_ids[1],
        status=TripStatus.IN_PROGRESS,
        direction=direction,
        departure_at=DEPARTURE,
        origin=SimpleNamespace(label="Origin label", lat=49.123456, lng=-97.123456),
        destination=SimpleNamespace(label="Destination label", lat=49.654321, lng=-97.654321),
    )
    request = SimpleNamespace(
        id=private_ids[2],
        rider_id=private_ids[3],
        pickup=SimpleNamespace(label="Osborne St & River Ave", lat=49.777777, lng=-97.777777),
    )
    result = SimpleNamespace(
        loaded=SimpleNamespace(trip=trip, request=request),
        rider=SimpleNamespace(first_name="Priya"),
        driver=SimpleNamespace(first_name="Andrew"),
        vehicle=SimpleNamespace(make="Mazda", model="3", colour="Black", plate="GDR418")
        if vehicle
        else None,
        plan=SimpleNamespace(planned_arrival_at=ARRIVAL) if plan else None,
        stop=SimpleNamespace(planned_at=PICKUP_AT) if plan else None,
    )
    private = [str(i) for i in private_ids] + [
        "49.123456",
        "49.654321",
        "49.777777",
        "-97.123456",
        "-97.654321",
        "-97.777777",
    ]
    return result, private


def _client(runner: _Runner, auth: TestAuth | None = None) -> AsyncClient:
    app = create_app()
    if auth is not None:
        auth.install(app)
    app.dependency_overrides[get_share] = lambda: runner
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_the_public_page_has_exactly_the_documented_fields() -> None:
    result, private = _result()
    client = _client(_Runner(result=result))

    response = await client.get("/shared/abcdefghijklmnop")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == PUBLIC_FIELDS
    assert set(body["vehicle"]) == {"make", "model", "colour", "plate"}
    assert body["status"] == "in_progress"
    assert body["driverFirstName"] == "Andrew"
    assert body["riderFirstName"] == "Priya"
    assert body["pickupLabel"] == "Osborne St & River Ave"
    assert not [value for value in private if value in response.text]


@pytest.mark.parametrize(
    ("direction", "campus"),
    [(Direction.TO_CAMPUS, "Destination label"), (Direction.FROM_CAMPUS, "Origin label")],
)
async def test_the_campus_label_is_the_campus_end_of_the_trip(
    direction: Direction, campus: str
) -> None:
    result, _ = _result(direction=direction)
    client = _client(_Runner(result=result))

    response = await client.get("/shared/abcdefghijklmnop")

    assert response.json()["campusLabel"] == campus


async def test_without_a_vehicle_or_plan_those_fields_are_null() -> None:
    result, _ = _result(vehicle=False, plan=False)
    client = _client(_Runner(result=result))

    body = (await client.get("/shared/abcdefghijklmnop")).json()

    assert body["vehicle"] is None
    assert body["plannedPickupAt"] is None
    assert body["plannedArrivalAt"] is None


async def test_accounts_being_down_is_a_503() -> None:
    client = _client(_Runner(error=AccountsUnavailableError("Accounts is down")))

    response = await client.get("/shared/abcdefghijklmnop")

    assert response.status_code == 503
    assert response.json()["code"] == "accounts_unavailable"


async def test_creating_a_link_returns_201_with_the_link() -> None:
    auth = TestAuth()
    link = IssuedLink(
        url=f"https://site.example/shared/{SAMPLE_VALUE}",
        token=SAMPLE_VALUE,
        expires_at=ARRIVAL,
    )
    client = _client(_Runner(link=link), auth)

    response = await client.post(f"/{uuid4()}/share", headers=auth.headers())

    assert response.status_code == 201
    body = response.json()
    assert body["url"] == f"https://site.example/shared/{SAMPLE_VALUE}"
    assert body["token"] == SAMPLE_VALUE
    assert "expiresAt" in body


@pytest.mark.parametrize("public_url", ["https://site.example", "https://site.example/"])
def test_the_link_is_the_public_url_then_shared_then_the_token(public_url: str) -> None:
    assert share_url(public_url, SAMPLE_VALUE) == f"https://site.example/shared/{SAMPLE_VALUE}"

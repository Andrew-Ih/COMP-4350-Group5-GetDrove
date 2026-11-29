"""The shared trip-day contract (#156): authentication, errors, and API wiring."""

from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from trips.adapters.api.dependencies import get_trip_day
from trips.adapters.api.schemas import PassengerStatus, TripDay
from trips.domain.errors import TripNotFoundError
from trips.infrastructure.main import create_app

TRIP = uuid4()
REQUEST = uuid4()
ENDPOINTS = [
    ("get", f"/{TRIP}/day"),
    ("post", f"/{TRIP}/start"),
    ("post", f"/{TRIP}/passengers/{REQUEST}/picked-up"),
    ("post", f"/{TRIP}/passengers/{REQUEST}/no-show"),
    ("post", f"/{TRIP}/complete"),
]


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth) -> AsyncClient:
    app = create_app()
    auth.install(app)
    app.dependency_overrides[get_trip_day] = lambda: AsyncMock(
        execute=AsyncMock(side_effect=TripNotFoundError())
    )
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_the_trip_day_and_its_errors() -> None:
    paths: dict[str, Any] = create_app().openapi()["paths"]

    day = paths["/{trip_id}/day"]["get"]["responses"]
    start = paths["/{trip_id}/start"]["post"]["responses"]
    picked_up = paths["/{trip_id}/passengers/{request_id}/picked-up"]["post"]["responses"]
    no_show = paths["/{trip_id}/passengers/{request_id}/no-show"]["post"]["responses"]
    complete = paths["/{trip_id}/complete"]["post"]["responses"]

    assert {"200", "401", "403", "404", "409"} <= set(day)
    assert "too_early_to_start" in start["409"]["description"]
    assert "trip_not_startable" in start["409"]["description"]
    for marked in (picked_up, no_show):
        assert "passenger_already_marked" in marked["409"]["description"]
        assert "passenger_not_found" in marked["404"]["description"]
    assert "passengers_not_marked" in complete["409"]["description"]
    assert "not_trip_driver" in complete["403"]["description"]


@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
async def test_a_login_is_needed(client: AsyncClient, method: str, path: str) -> None:
    response = await client.request(method.upper(), path)

    assert response.status_code == 401


@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
async def test_endpoints_reach_the_implemented_service(
    client: AsyncClient, auth: TestAuth, method: str, path: str
) -> None:
    response = await client.request(method.upper(), path, headers=auth.headers())

    assert response.status_code == 404
    assert response.json()["code"] == "trip_not_found"


@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
async def test_invalid_path_id(client: AsyncClient, auth: TestAuth, method: str, path: str) -> None:
    response = await client.request(
        method, path.replace(str(TRIP), "not-a-uuid"), headers=auth.headers()
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"


def test_a_trip_day_is_camel_case_with_passenger_statuses() -> None:
    day = TripDay.model_validate(
        {
            "tripId": str(uuid4()),
            "status": "in_progress",
            "direction": "to_campus",
            "departureAt": "2026-12-02T13:35:00Z",
            "canStartFrom": "2026-12-02T13:05:00Z",
            "startedAt": "2026-12-02T13:31:00Z",
            "completedAt": None,
            "plannedArrivalAt": "2026-12-02T14:16:00Z",
            "campusLabel": "University Centre, Fort Garry",
            "driver": {"id": str(uuid4()), "firstName": "Maya", "rating": 4.8, "vehicle": None},
            "passengers": [
                {
                    "requestId": str(uuid4()),
                    "riderId": str(uuid4()),
                    "firstName": "Priya",
                    "pickupLabel": "Osborne St & River Ave",
                    "pickupOrder": 1,
                    "plannedPickupAt": "2026-12-02T13:52:00Z",
                    "status": "picked_up",
                    "markedAt": "2026-12-02T13:53:00Z",
                }
            ],
            "passengerCount": 1,
            "viewerRole": "driver",
        }
    )

    assert day.passengers[0].status is PassengerStatus.PICKED_UP
    assert "canStartFrom" in day.model_dump(by_alias=True)

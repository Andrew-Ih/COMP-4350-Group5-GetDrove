"""The Sprint 3 Payments contract: earnings (#164) and removing a card (#464). The endpoints
exist, need a login and validate their input; removing a card returns 501 until #464.
The earnings endpoints are built: see test_earnings_api.py."""

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from payments.adapters.api.schemas import Earnings
from payments.infrastructure.main import create_app

ENDPOINTS = [
    ("GET", "/earnings"),
    ("GET", "/earnings/trips"),
    ("DELETE", "/methods/pm_123"),
]


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth) -> AsyncClient:
    app = create_app()
    auth.install(app)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_earnings_and_removing_a_card() -> None:
    paths = create_app().openapi()["paths"]

    assert "get" in paths["/earnings"]
    assert "get" in paths["/earnings/trips"]
    remove = paths["/methods/{payment_method_id}"]["delete"]["responses"]
    assert "card_in_use" in remove["409"]["description"]
    assert "card_not_found" in remove["404"]["description"]


@pytest.mark.parametrize(("method", "path"), ENDPOINTS)
async def test_a_login_is_needed(client: AsyncClient, method: str, path: str) -> None:
    assert (await client.request(method, path)).status_code == 401


@pytest.mark.parametrize(("method", "path"), [e for e in ENDPOINTS if e[0] == "DELETE"])
async def test_not_implemented_yet(
    client: AsyncClient, auth: TestAuth, method: str, path: str
) -> None:
    response = await client.request(method, path, headers=auth.headers())

    assert response.status_code == 501
    assert response.json()["code"] == "not_implemented"


@pytest.mark.parametrize("query", ["?period=week", "/trips?limit=0", "/trips?limit=51"])
async def test_bad_query_is_422(client: AsyncClient, auth: TestAuth, query: str) -> None:
    response = await client.get(f"/earnings{query}", headers=auth.headers())

    assert response.status_code == 422


def test_earnings_are_camel_case() -> None:
    earnings = Earnings.model_validate(
        {
            "period": {
                "kind": "term",
                "label": "Fall term 2026",
                "startsOn": "2026-09-02",
                "endsOn": "2026-12-18",
            },
            "totalCents": 28640,
            "pendingCents": 1860,
            "settledCents": 26780,
            "tripCount": 24,
            "seatCount": 61,
            "pendingTripCount": 2,
            "nextPayoutOn": "2026-10-09",
            "weeks": [{"weekStart": "2026-08-31", "amountCents": 3820}],
        }
    )

    assert earnings.currency == "CAD"
    assert "pendingTripCount" in earnings.model_dump(by_alias=True)

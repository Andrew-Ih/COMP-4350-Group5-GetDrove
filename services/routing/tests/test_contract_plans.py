"""The Sprint 3 Routing contract: the pickup plan (#160) and the walking route (#471).
Both return 501 until implemented."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from routing.infrastructure.main import create_app

WALK = {"origin": {"lat": 49.874, "lng": -97.141}, "destination": {"lat": 49.872, "lng": -97.143}}


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth) -> AsyncClient:
    app = create_app()
    app.state.place_finder = None
    auth.install(app)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_the_plan_and_the_walk() -> None:
    paths = create_app().openapi()["paths"]

    assert "get" in paths["/internal/trips/{trip_id}/pickup-plan"]
    assert "post" in paths["/walk"]


async def test_the_pickup_plan_is_not_implemented_yet(client: AsyncClient) -> None:
    response = await client.get(f"/internal/trips/{uuid4()}/pickup-plan")

    assert response.status_code == 501


async def test_the_walk_needs_a_login(client: AsyncClient) -> None:
    assert (await client.post("/walk", json=WALK)).status_code == 401


async def test_the_walk_is_not_implemented_yet(client: AsyncClient, auth: TestAuth) -> None:
    response = await client.post("/walk", json=WALK, headers=auth.headers())

    assert response.status_code == 501


async def test_a_bad_point_is_422(client: AsyncClient, auth: TestAuth) -> None:
    bad = {**WALK, "origin": {"lat": 91, "lng": 0}}

    assert (await client.post("/walk", json=bad, headers=auth.headers())).status_code == 422

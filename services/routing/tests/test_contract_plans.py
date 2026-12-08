"""The Sprint 3 Routing contract: the pickup plan (#160) and the walking route (#471)."""

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from routing.adapters.api.dependencies import get_walk
from routing.application.get_walk import GetWalk
from routing.application.ports import WalkingRoute
from routing.domain.errors import NoWalkingRouteError, RoutingEngineUnavailableError
from routing.domain.values import LatLng
from routing.infrastructure.main import create_app

WALK = {"origin": {"lat": 49.874, "lng": -97.141}, "destination": {"lat": 49.872, "lng": -97.143}}


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
def app(auth: TestAuth) -> FastAPI:
    app = create_app()
    app.state.place_finder = None
    auth.install(app)
    use(app, FakeWalking())  # no OSRM without the lifespan
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_the_plan_and_the_walk() -> None:
    paths = create_app().openapi()["paths"]

    assert "get" in paths["/internal/trips/{trip_id}/pickup-plan"]
    assert "post" in paths["/walk"]


async def test_the_walk_needs_a_login(client: AsyncClient) -> None:
    assert (await client.post("/walk", json=WALK)).status_code == 401


class FakeWalking:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.asked: list[tuple[LatLng, LatLng]] = []

    async def walking_route(self, origin: LatLng, destination: LatLng) -> WalkingRoute:
        self.asked.append((origin, destination))
        if self.error:
            raise self.error
        return WalkingRoute(
            path=(origin, LatLng(lat=49.873, lng=-97.141), destination),
            distance_meters=320,
            duration_seconds=240,
        )


def use(app: FastAPI, walking: FakeWalking) -> None:
    app.dependency_overrides[get_walk] = lambda: GetWalk(walking)


async def test_the_walk_follows_the_streets(
    app: FastAPI, client: AsyncClient, auth: TestAuth
) -> None:
    walking = FakeWalking()
    use(app, walking)

    response = await client.post("/walk", json=WALK, headers=auth.headers())

    assert response.status_code == 200
    assert response.json() == {
        "geometry": {
            "type": "LineString",
            "coordinates": [[-97.141, 49.874], [-97.141, 49.873], [-97.143, 49.872]],
        },
        "distanceMeters": 320,
        "durationSeconds": 240,
    }
    assert walking.asked == [(LatLng(lat=49.874, lng=-97.141), LatLng(lat=49.872, lng=-97.143))]


async def test_points_more_than_3_km_apart_are_422_without_asking_osrm(
    app: FastAPI, client: AsyncClient, auth: TestAuth
) -> None:
    walking = FakeWalking()
    use(app, walking)
    far = {**WALK, "destination": {"lat": 49.80, "lng": -97.143}}  # about 8 km south

    response = await client.post("/walk", json=far, headers=auth.headers())

    assert response.status_code == 422
    assert walking.asked == []


async def test_no_walking_route_is_422(app: FastAPI, client: AsyncClient, auth: TestAuth) -> None:
    use(app, FakeWalking(NoWalkingRouteError()))

    assert (await client.post("/walk", json=WALK, headers=auth.headers())).status_code == 422


async def test_osrm_down_is_503(app: FastAPI, client: AsyncClient, auth: TestAuth) -> None:
    use(app, FakeWalking(RoutingEngineUnavailableError()))

    response = await client.post("/walk", json=WALK, headers=auth.headers())

    assert response.status_code == 503
    assert response.json()["code"] == "routing_engine_unavailable"


async def test_a_bad_point_is_422(client: AsyncClient, auth: TestAuth) -> None:
    bad = {**WALK, "origin": {"lat": 91, "lng": 0}}

    assert (await client.post("/walk", json=bad, headers=auth.headers())).status_code == 422

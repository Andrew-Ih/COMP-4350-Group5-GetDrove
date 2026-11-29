"""The Sprint 3 Accounts contract: ratings (#167), blocks and reports (#173), the internal
block lookup (#174). The endpoints exist, need a login, validate input and return 501."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from accounts.adapters.api.schemas import PublicProfile, RateRequest
from accounts.infrastructure.main import create_app
from common_security.testing import TestAuth

USER = uuid4()
RATE = {"tripId": str(uuid4()), "rateeId": str(USER), "stars": 5, "comment": "Smooth ride"}
REPORT = {"userId": str(USER), "reason": "unsafe_driving"}
ENDPOINTS = [
    ("POST", "/ratings", RATE),
    ("GET", "/ratings/pending", None),
    ("GET", "/blocks", None),
    ("PUT", f"/blocks/{USER}", None),
    ("DELETE", f"/blocks/{USER}", None),
    ("POST", "/reports", REPORT),
]


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth) -> AsyncClient:
    app = create_app()
    auth.install(app)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_ratings_blocks_and_reports() -> None:
    paths = create_app().openapi()["paths"]

    assert "already_rated" in paths["/ratings"]["post"]["responses"]["409"]["description"]
    assert (
        "cannot_block_self" in paths["/blocks/{user_id}"]["put"]["responses"]["422"]["description"]
    )
    assert "post" in paths["/reports"]
    assert "get" in paths["/internal/blocks"]


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_a_login_is_needed(
    client: AsyncClient, method: str, path: str, body: dict[str, object] | None
) -> None:
    assert (await client.request(method, path, json=body)).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_not_implemented_yet(
    client: AsyncClient, auth: TestAuth, method: str, path: str, body: dict[str, object] | None
) -> None:
    response = await client.request(method, path, json=body, headers=auth.headers())

    assert response.status_code == 501


async def test_the_internal_lookup_is_not_implemented_yet(client: AsyncClient) -> None:
    assert (await client.get(f"/internal/blocks?userId={USER}")).status_code == 501


@pytest.mark.parametrize("stars", [0, 6])
def test_stars_are_1_to_5(stars: int) -> None:
    with pytest.raises(ValueError):
        RateRequest.model_validate({**RATE, "stars": stars})


def test_a_report_needs_a_known_reason() -> None:
    from accounts.adapters.api.schemas import ReportRequest

    with pytest.raises(ValueError):
        ReportRequest.model_validate({**REPORT, "reason": "rude"})


def test_profiles_start_with_zero_no_shows_and_late_cancellations() -> None:
    profile = PublicProfile.model_validate(
        {
            "id": str(USER),
            "firstName": "Sam",
            "rating": None,
            "ratingCount": 0,
            "tripCount": 0,
            "isDriver": False,
            "vehicle": None,
        }
    )

    assert (profile.no_show_count, profile.late_cancellation_count) == (0, 0)

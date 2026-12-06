"""The Sprint 3 Accounts contract: ratings (#167), blocks and reports (#173), the internal
block lookup (#174). Ratings are implemented; blocks and reports remain 501 stubs."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from accounts.adapters.api.schemas import InternalBlocks, InternalUser, PublicProfile, RateRequest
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


def test_rating_and_block_contracts_keep_pair_and_directional_semantics() -> None:
    paths = create_app().openapi()["paths"]
    rating = paths["/ratings"]["post"]["description"]
    assert "authenticated rater, ratee" in rating
    assert "each eligible rider" in rating and "per driver-rider pair" in rating
    assert "72 hours after completion" in rating
    assert "immediately visible" in rating and "Hidden ratings" in rating
    assert "closesAt is exclusive" in rating
    assert "trip_not_completed" in rating
    assert "trip_count" in PublicProfile.model_fields and "trip_count" in InternalUser.model_fields
    assert set(paths["/blocks/{user_id}"]) == {"put", "delete"}
    assert "outgoing block" in paths["/blocks/{user_id}"]["delete"]["description"]
    block = paths["/blocks/{user_id}"]["put"]["description"]
    assert "Existing pending/accepted bookings remain unchanged" in block
    assert "cancellation, chat, history and rating access" in block
    report = paths["/reports"]["post"]["description"]
    assert "without verifying the referenced trip" in report
    assert "Repeated reports are allowed" in report and "No moderation API" in report
    lookup = paths["/internal/blocks"]["get"]
    assert [p["name"] for p in lookup["parameters"]] == ["userId"]
    assert "incoming blocks" in lookup["description"]
    assert set(InternalBlocks.model_fields) == {"user_id", "blocked_user_ids"}


def test_pending_rating_shape_is_compatible_with_the_merged_frontend() -> None:
    spec = create_app().openapi()["components"]["schemas"]
    assert set(spec["PendingRating"]["required"]) == {
        "tripId",
        "departureAt",
        "direction",
        "rateeId",
        "rateeFirstName",
        "rateeRole",
        "closesAt",
    }
    assert spec["RateRequest"]["properties"]["stars"]["minimum"] == 1
    assert spec["RateRequest"]["properties"]["stars"]["maximum"] == 5
    assert "now < closesAt" in spec["PendingRating"]["properties"]["closesAt"]["description"]
    assert {s["type"] for s in spec["Rating"]["properties"]["visibleFrom"]["anyOf"]} == {
        "string",
        "null",
    }


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_a_login_is_needed(
    client: AsyncClient, method: str, path: str, body: dict[str, object] | None
) -> None:
    assert (await client.request(method, path, json=body)).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS[2:])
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

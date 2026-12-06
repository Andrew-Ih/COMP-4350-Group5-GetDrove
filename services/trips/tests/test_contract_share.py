"""The share-link contract (#79, #80, #81) and the `blocked` refusal (#174)."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from common_security.testing import TestAuth
from trips.adapters.api.schemas import AutoAcceptRules, SharedTrip, SharedTripVehicle, ShareLink
from trips.infrastructure.main import create_app


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth) -> AsyncClient:
    app = create_app()
    auth.install(app)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_sharing_and_blocking() -> None:
    paths = create_app().openapi()["paths"]

    share = paths["/{trip_id}/share"]["post"]["responses"]
    shared = paths["/shared/{token}"]["get"]["responses"]
    request = paths["/{trip_id}/requests"]["post"]["responses"]
    assert "not_accepted_rider" in share["403"]["description"]
    assert "share_link_expired" in shared["410"]["description"]
    assert "blocked" in request["403"]["description"]


def test_required_block_checks_document_fail_closed_accounts_errors() -> None:
    paths = create_app().openapi()["paths"]
    for path, method in [("/search", "get"), ("/{trip_id}/requests", "post")]:
        response = paths[path][method]["responses"]["503"]
        assert "accounts_unavailable" in response["description"]
        assert "block" in response["description"]
    assert set(AutoAcceptRules.model_fields) == {"enabled", "max_detour_minutes", "min_rating"}
    assert paths["/search"]["get"]["responses"]["503"]["description"].startswith(
        "Matching or block checks are unavailable right now"
    )


def test_share_expiry_contract_includes_rider_revocation_and_departure_fallback() -> None:
    paths = create_app().openapi()["paths"]
    shared = paths["/shared/{token}"]["get"]
    assert (
        "not marked no-show" in paths["/{trip_id}/share"]["post"]["responses"]["403"]["description"]
    )
    assert "cancellation, removal or no-show" in shared["description"]
    assert "share_link_expired" in shared["responses"]["410"]["description"]
    expiry = ShareLink.model_json_schema(by_alias=True)["properties"]["expiresAt"]["description"]
    assert "departure plus 2 hours" in expiry
    assert "rider cancellation, removal or no-show" in expiry


def test_share_contract_restricts_active_states_and_public_fields() -> None:
    paths = create_app().openapi()["paths"]
    assert "/api/public/share/{token}" not in paths
    assert "security" not in paths["/shared/{token}"]["get"]
    assert SharedTrip.model_json_schema()["properties"]["status"]["enum"] == [
        "scheduled",
        "in_progress",
    ]
    assert set(SharedTrip.model_fields) == {
        "status",
        "direction",
        "departure_at",
        "driver_first_name",
        "vehicle",
        "rider_first_name",
        "pickup_label",
        "planned_pickup_at",
        "planned_arrival_at",
        "campus_label",
    }
    assert set(SharedTripVehicle.model_fields) == {"make", "model", "colour", "plate"}
    assert (
        "accounts_unavailable" in paths["/shared/{token}"]["get"]["responses"]["503"]["description"]
    )


@pytest.mark.parametrize("status", ["scheduled", "in_progress", "completed", "cancelled"])
def test_only_active_trips_can_be_successful_public_responses(status: str) -> None:
    payload = {
        "status": status,
        "direction": "to_campus",
        "departureAt": "2026-07-06T12:45:00Z",
        "driverFirstName": "Driver",
        "vehicle": None,
        "riderFirstName": "Rider",
        "pickupLabel": "Public meeting point",
        "plannedPickupAt": None,
        "plannedArrivalAt": None,
        "campusLabel": "Campus",
    }
    if status in {"scheduled", "in_progress"}:
        assert SharedTrip.model_validate(payload).status == status
    else:
        with pytest.raises(ValidationError) as error:
            SharedTrip.model_validate(payload)
        assert [e["loc"] for e in error.value.errors()] == [("status",)]


async def test_sharing_needs_a_login(client: AsyncClient) -> None:
    assert (await client.post(f"/{uuid4()}/share")).status_code == 401


async def test_sharing_is_not_implemented_yet(client: AsyncClient, auth: TestAuth) -> None:
    response = await client.post(f"/{uuid4()}/share", headers=auth.headers())

    assert response.status_code == 501


async def test_a_shared_trip_opens_without_a_login(client: AsyncClient) -> None:
    """501 for now, but not 401: the person it's sent to has no account."""
    response = await client.get("/shared/abcdefghijklmnop")

    assert response.status_code == 501


@pytest.mark.parametrize("token", ["short", "x" * 513])
async def test_a_malformed_token_is_422(client: AsyncClient, token: str) -> None:
    assert (await client.get(f"/shared/{token}")).status_code == 422

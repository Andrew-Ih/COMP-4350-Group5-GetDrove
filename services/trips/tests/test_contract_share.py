"""The share-link contract (#79, #80, #81) and the `blocked` refusal (#174)."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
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

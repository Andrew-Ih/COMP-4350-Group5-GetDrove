"""The trip chat contract (#62): read and post, members only, read-only after the trip.
What the endpoints return is in test_chat_api.py."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from notifications.adapters.api.schemas import PostChatMessage
from notifications.infrastructure.main import create_app

PATH = f"/trips/{uuid4()}/messages"


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth) -> AsyncClient:
    app = create_app()
    auth.install(app)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def test_spec_documents_the_chat_and_its_errors() -> None:
    path = create_app().openapi()["paths"]["/trips/{trip_id}/messages"]

    assert "not_a_member" in path["get"]["responses"]["403"]["description"]
    assert "chat_closed" in path["post"]["responses"]["409"]["description"]


async def test_a_login_is_needed(client: AsyncClient) -> None:
    assert (await client.get(PATH)).status_code == 401
    assert (await client.post(PATH, json={"body": "hi"})).status_code == 401


@pytest.mark.parametrize("body", ["", "   ", "x" * 501])
async def test_an_empty_or_long_message_is_422(
    client: AsyncClient, auth: TestAuth, body: str
) -> None:
    response = await client.post(PATH, json={"body": body}, headers=auth.headers())

    assert response.status_code == 422


def test_a_message_is_trimmed() -> None:
    assert PostChatMessage.model_validate({"body": "  hi  "}).body == "hi"

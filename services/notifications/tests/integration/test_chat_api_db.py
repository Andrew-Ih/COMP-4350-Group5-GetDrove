"""The trip chat's endpoints (#62) on a real PostgreSQL: the real ``TripChat`` dependency,
its sessions and transactions, end to end."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from common_security.testing import TestAuth
from notifications.adapters.persistence.trip_chats import SQLAlchemyTripChats
from notifications.adapters.persistence.trip_members import SQLAlchemyTripMembers
from notifications.application.trip_chat_events import TripChatEvents
from notifications.domain.notification_email import Contact
from notifications.infrastructure.main import create_app
from notifications.testing import FakeContactDirectory

TRIP, MAYA = uuid4(), uuid4()


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    me = UUID(str(auth.user_id))
    app = create_app()
    auth.install(app)
    app.state.sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    app.state.contacts = FakeContactDirectory(
        {MAYA: Contact("Maya", "maya@myumanitoba.ca"), me: Contact("Noah", "noah@myumanitoba.ca")}
    )
    # Maya drives; I'm her accepted rider.
    async with session.begin():
        await SQLAlchemyTripMembers(session).add_driver(TRIP, MAYA)
        await SQLAlchemyTripMembers(session).add_rider(TRIP, me)
        await TripChatEvents(SQLAlchemyTripChats(session)).rider_accepted(trip_id=TRIP, rider_id=me)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=auth.headers()
    ) as client:
        yield client


async def test_a_posted_message_is_saved_and_read_back_in_order(client: AsyncClient) -> None:
    first = await client.post(f"/trips/{TRIP}/messages", json={"body": "On my way"})
    second = await client.post(f"/trips/{TRIP}/messages", json={"body": "At the corner"})
    page = await client.get(f"/trips/{TRIP}/messages")
    newer = await client.get(f"/trips/{TRIP}/messages", params={"after": first.json()["id"]})

    assert (first.status_code, second.status_code, page.status_code) == (201, 201, 200)
    assert [m["body"] for m in page.json()["messages"]] == [
        "Maya accepted you",
        "On my way",
        "At the corner",
    ]
    assert [m["body"] for m in newer.json()["messages"]] == ["At the corner"]
    assert first.json()["id"] < second.json()["id"]


async def test_after_the_trip_ends_posting_is_refused_and_nothing_is_saved(
    client: AsyncClient, session: AsyncSession
) -> None:
    async with session.begin():
        await TripChatEvents(SQLAlchemyTripChats(session)).trip_completed(trip_id=TRIP)

    post = await client.post(f"/trips/{TRIP}/messages", json={"body": "Thanks!"})
    page = await client.get(f"/trips/{TRIP}/messages")

    assert (post.status_code, post.json()["code"]) == (409, "chat_closed")
    assert "Thanks!" not in [m["body"] for m in page.json()["messages"]]
    assert page.json()["closed"] is True


async def test_a_trip_nobody_has_asked_to_join_has_no_chat_yet(client: AsyncClient) -> None:
    """Nothing has happened on this trip, so trip_members has no one, as the events leave it:
    the answer is "no chat yet" (404), not "not a member" (403)."""
    new_trip = uuid4()

    read = await client.get(f"/trips/{new_trip}/messages")
    post = await client.post(f"/trips/{new_trip}/messages", json={"body": "Hello?"})

    assert (read.status_code, read.json()["code"]) == (404, "chat_not_found")
    assert (post.status_code, post.json()["code"]) == (404, "chat_not_found")

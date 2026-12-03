"""The trip chat's endpoints (#62, #63) over HTTP, with in-memory stores: the JSON the chat
screen (#64) reads, and the error codes it checks."""

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from notifications.adapters.api.dependencies import get_trip_chat
from notifications.application.trip_chat import (
    ChatLine,
    ChatView,
    ReadTripChat,
    SendChatMessage,
    first_names,
)
from notifications.application.trip_chat_events import TripChatEvents
from notifications.domain.notification_email import Contact
from notifications.infrastructure.main import create_app
from notifications.testing import FakeContactDirectory, InMemoryTripChats, InMemoryTripMembers

TRIP = uuid4()
MAYA = uuid4()


class FakeTripChat:
    """``TripChat`` on in-memory stores instead of PostgreSQL."""

    def __init__(self) -> None:
        self.members = InMemoryTripMembers()
        self.chats = InMemoryTripChats()
        self.contacts = FakeContactDirectory()

    async def read(
        self, *, trip_id: UUID, user_id: UUID, after: int | None, limit: int
    ) -> ChatView:
        return await ReadTripChat(self.members, self.chats, self.contacts).execute(
            trip_id=trip_id, user_id=user_id, after=after, limit=limit
        )

    async def send(self, *, trip_id: UUID, user_id: UUID, body: str) -> ChatLine:
        name = (await first_names(self.contacts, [user_id])).get(user_id)
        return await SendChatMessage(self.members, self.chats).execute(
            trip_id=trip_id, user_id=user_id, body=body, sender_name=name
        )


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
def me(auth: TestAuth) -> UUID:
    """The logged-in user (``TestAuth``'s default)."""
    return UUID(str(auth.user_id))


@pytest.fixture
def chat() -> FakeTripChat:
    return FakeTripChat()


@pytest.fixture
async def client(auth: TestAuth, chat: FakeTripChat) -> AsyncIterator[AsyncClient]:
    app = create_app()
    auth.install(app)
    app.dependency_overrides[get_trip_chat] = lambda: chat
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=auth.headers()
    ) as client:
        yield client


async def on_the_trip(chat: FakeTripChat, me: UUID) -> None:
    """Maya drives; I'm her accepted rider, so the chat has started."""
    chat.contacts.known.update(
        {MAYA: Contact("Maya", "maya@myumanitoba.ca"), me: Contact("Noah", "noah@myumanitoba.ca")}
    )
    await chat.members.add_driver(TRIP, MAYA)
    await chat.members.add_rider(TRIP, me)
    await TripChatEvents(chat.chats).rider_accepted(trip_id=TRIP, rider_id=me)


async def test_reading_the_chat_returns_members_messages_and_whether_it_is_closed(
    client: AsyncClient, chat: FakeTripChat, me: UUID
) -> None:
    await on_the_trip(chat, me)
    await chat.chats.add_message(TRIP, MAYA, "Leaving now")

    response = await client.get(f"/trips/{TRIP}/messages")

    assert response.status_code == 200
    page = response.json()
    assert page["members"] == [
        {"userId": str(MAYA), "firstName": "Maya", "role": "driver"},
        {"userId": str(me), "firstName": "Noah", "role": "rider"},
    ]
    system, message = page["messages"]
    assert system["kind"] == "system"
    assert system["body"] == "Maya accepted you"
    assert (system["senderId"], system["senderName"], system["senderRole"]) == (None, None, None)
    assert message == {
        "id": message["id"],
        "kind": "message",
        "senderId": str(MAYA),
        "senderName": "Maya",
        "senderRole": "driver",
        "body": "Leaving now",
        "sentAt": message["sentAt"],
        "mine": False,
    }
    assert page["closed"] is False
    # No email addresses or phone numbers anywhere in the chat.
    assert "@" not in response.text


async def test_polling_with_after_returns_only_newer_messages(
    client: AsyncClient, chat: FakeTripChat, me: UUID
) -> None:
    await on_the_trip(chat, me)
    first = await chat.chats.add_message(TRIP, MAYA, "Leaving now")
    await chat.chats.add_message(TRIP, MAYA, "Five minutes away")
    assert first is not None

    response = await client.get(f"/trips/{TRIP}/messages", params={"after": first.id})

    assert [m["body"] for m in response.json()["messages"]] == ["Five minutes away"]


async def test_posting_returns_201_with_the_message_as_mine(
    client: AsyncClient, chat: FakeTripChat, me: UUID
) -> None:
    await on_the_trip(chat, me)

    response = await client.post(f"/trips/{TRIP}/messages", json={"body": "  On my way  "})

    assert response.status_code == 201
    sent = response.json()
    assert (sent["body"], sent["senderName"], sent["senderRole"], sent["mine"]) == (
        "On my way",
        "Noah",
        "rider",
        True,
    )


async def test_someone_not_on_the_trip_gets_403_not_a_member(
    client: AsyncClient, chat: FakeTripChat, me: UUID
) -> None:
    await chat.members.add_driver(TRIP, MAYA)
    await chat.chats.start(TRIP)

    read = await client.get(f"/trips/{TRIP}/messages")
    post = await client.post(f"/trips/{TRIP}/messages", json={"body": "Hi"})

    assert (read.status_code, read.json()["code"]) == (403, "not_a_member")
    assert (post.status_code, post.json()["code"]) == (403, "not_a_member")


async def test_a_rider_who_left_gets_403(client: AsyncClient, chat: FakeTripChat, me: UUID) -> None:
    """#63: cancelling, being removed or a failed card all take access away."""
    await on_the_trip(chat, me)
    await chat.members.remove_rider(TRIP, me)

    response = await client.get(f"/trips/{TRIP}/messages")

    assert (response.status_code, response.json()["code"]) == (403, "not_a_member")


async def test_no_accepted_rider_yet_is_404_chat_not_found(
    client: AsyncClient, chat: FakeTripChat, me: UUID
) -> None:
    await chat.members.add_driver(TRIP, me)  # I drive; someone requested, nobody accepted

    response = await client.get(f"/trips/{TRIP}/messages")

    assert (response.status_code, response.json()["code"]) == (404, "chat_not_found")


async def test_posting_after_the_trip_is_409_chat_closed_but_reading_works(
    client: AsyncClient, chat: FakeTripChat, me: UUID
) -> None:
    await on_the_trip(chat, me)
    await TripChatEvents(chat.chats).trip_completed(trip_id=TRIP)

    post = await client.post(f"/trips/{TRIP}/messages", json={"body": "Thanks!"})
    read = await client.get(f"/trips/{TRIP}/messages")

    assert (post.status_code, post.json()["code"]) == (409, "chat_closed")
    assert read.status_code == 200
    assert read.json()["closed"] is True

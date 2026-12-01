"""ReadTripChat and SendChatMessage (#62, #63): members only, names from Accounts with
fallbacks, system messages worded for the reader, read-only once the trip ends."""

from uuid import UUID, uuid4

import pytest

from notifications.application.trip_chat import ReadTripChat, SendChatMessage
from notifications.application.trip_chat_events import TripChatEvents
from notifications.domain.chat import ChatMessageKind
from notifications.domain.errors import ChatClosedError, ChatNotFoundError, NotAChatMemberError
from notifications.domain.notification_email import Contact
from notifications.domain.trip_members import TripRole
from notifications.testing import FakeContactDirectory, InMemoryTripChats, InMemoryTripMembers

TRIP, MAYA, NOAH, PRIYA, STRANGER = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()


class Trip:
    """Maya drives; Noah is accepted (so the chat has started)."""

    def __init__(self) -> None:
        self.members = InMemoryTripMembers()
        self.chats = InMemoryTripChats()
        self.contacts = FakeContactDirectory(
            {
                MAYA: Contact("Maya", "maya@myumanitoba.ca"),
                NOAH: Contact("Noah", "noah@myumanitoba.ca"),
                PRIYA: Contact("Priya", "priya@myumanitoba.ca"),
            }
        )
        self.events = TripChatEvents(self.chats)

    async def accept(self, rider: UUID) -> None:
        await self.members.add_driver(TRIP, MAYA)
        await self.members.add_rider(TRIP, rider)
        await self.events.rider_accepted(trip_id=TRIP, rider_id=rider)

    async def read(self, user: UUID, after: int | None = None, limit: int = 50):  # type: ignore[no-untyped-def]
        return await ReadTripChat(self.members, self.chats, self.contacts).execute(
            trip_id=TRIP, user_id=user, after=after, limit=limit
        )

    async def send(self, user: UUID, body: str, name: str | None = "Someone"):  # type: ignore[no-untyped-def]
        return await SendChatMessage(self.members, self.chats).execute(
            trip_id=TRIP, user_id=user, body=body, sender_name=name
        )


@pytest.fixture
async def trip() -> Trip:
    trip = Trip()
    await trip.accept(NOAH)
    return trip


async def test_members_see_who_is_on_the_trip_driver_first(trip: Trip) -> None:
    view = await trip.read(NOAH)

    assert [(m.first_name, m.role) for m in view.members] == [
        ("Maya", TripRole.DRIVER),
        ("Noah", TripRole.RIDER),
    ]
    assert not view.closed


async def test_messages_show_their_sender_and_whether_they_are_mine(trip: Trip) -> None:
    await trip.send(MAYA, "Leaving now")
    await trip.send(NOAH, "Red parka at Pembina")

    view = await trip.read(NOAH)

    written = [m for m in view.messages if m.kind is ChatMessageKind.MESSAGE]
    assert [(m.sender_name, m.sender_role, m.body, m.mine) for m in written] == [
        ("Maya", TripRole.DRIVER, "Leaving now", False),
        ("Noah", TripRole.RIDER, "Red parka at Pembina", True),
    ]


async def test_system_messages_are_worded_for_each_reader(trip: Trip) -> None:
    [for_noah] = (await trip.read(NOAH)).messages
    [for_maya] = (await trip.read(MAYA)).messages

    assert (for_noah.kind, for_noah.body, for_noah.sender_id, for_noah.mine) == (
        ChatMessageKind.SYSTEM,
        "Maya accepted you",
        None,
        False,
    )
    assert for_maya.body == "You accepted Noah"


async def test_polling_with_after_returns_only_newer_messages(trip: Trip) -> None:
    first = await trip.send(MAYA, "Leaving now")
    await trip.send(NOAH, "See you soon")

    view = await trip.read(NOAH, after=first.id)

    assert [m.body for m in view.messages] == ["See you soon"]


async def test_limit_caps_the_page(trip: Trip) -> None:
    for n in range(3):
        await trip.send(MAYA, f"Message {n}")

    view = await trip.read(NOAH, limit=2)

    assert len(view.messages) == 2


async def test_someone_not_on_the_trip_is_refused(trip: Trip) -> None:
    with pytest.raises(NotAChatMemberError):
        await trip.read(STRANGER)
    with pytest.raises(NotAChatMemberError):
        await trip.send(STRANGER, "Hi")


async def test_a_rider_who_left_loses_access_and_is_still_named(trip: Trip) -> None:
    """#63: once Noah leaves he gets 403; the others still see who he was."""
    await trip.accept(PRIYA)
    await trip.send(NOAH, "Running late")
    await trip.members.remove_rider(TRIP, NOAH)
    await trip.events.rider_left(trip_id=TRIP, rider_id=NOAH)

    with pytest.raises(NotAChatMemberError):
        await trip.read(NOAH)
    with pytest.raises(NotAChatMemberError):
        await trip.send(NOAH, "Wait!")

    view = await trip.read(PRIYA)
    assert [m.first_name for m in view.members] == ["Maya", "Priya"]
    late = next(m for m in view.messages if m.body == "Running late")
    assert (late.sender_name, late.sender_role) == ("Noah", TripRole.RIDER)
    assert view.messages[-1].body == "Noah is no longer on this trip"


async def test_posting_locks_the_chat_before_checking_who_is_a_member(trip: Trip) -> None:
    """The event that removes a rider takes the chat's lock too. Checking membership only
    once the lock is held means a rider removed at the same moment can't post after losing
    access. The real race runs on PostgreSQL in test_chat_api_db.py."""
    steps: list[str] = []
    lock, active = trip.chats.lock, trip.members.active

    async def recorded_lock(trip_id: UUID):  # type: ignore[no-untyped-def]
        steps.append("lock")
        return await lock(trip_id)

    async def recorded_active(trip_id: UUID):  # type: ignore[no-untyped-def]
        steps.append("check membership")
        return await active(trip_id)

    trip.chats.lock = recorded_lock  # type: ignore[method-assign]
    trip.members.active = recorded_active  # type: ignore[method-assign]

    await trip.send(NOAH, "On my way")

    assert steps == ["lock", "check membership"]


async def test_the_driver_has_no_chat_before_anyone_asks_for_a_seat() -> None:
    """Nothing has happened yet, so trip_members is empty, the way the events leave it:
    the driver gets 404 "no chat yet", not 403."""
    trip = Trip()

    with pytest.raises(ChatNotFoundError):
        await trip.read(MAYA)
    with pytest.raises(ChatNotFoundError):
        await trip.send(MAYA, "Hello?")
    assert await trip.chats.messages(TRIP, after=None, limit=50) == []


async def test_the_driver_has_no_chat_while_requests_are_only_pending() -> None:
    trip = Trip()
    await trip.members.add_driver(TRIP, MAYA)  # SeatRequested adds the driver, nobody accepted

    with pytest.raises(ChatNotFoundError):
        await trip.read(MAYA)
    with pytest.raises(ChatNotFoundError):
        await trip.send(MAYA, "Hello?")


async def test_a_stranger_is_told_there_is_no_chat_yet_before_anyone_is_accepted() -> None:
    trip = Trip()

    with pytest.raises(ChatNotFoundError):
        await trip.read(STRANGER)
    with pytest.raises(ChatNotFoundError):
        await trip.send(STRANGER, "Hi")


async def test_a_completed_trip_can_be_read_but_not_written_to(trip: Trip) -> None:
    await trip.send(MAYA, "Leaving now")
    await trip.events.trip_completed(trip_id=TRIP)

    view = await trip.read(NOAH)

    assert view.closed
    assert view.messages[-1].body == "The trip is complete, so this chat is now read-only"
    with pytest.raises(ChatClosedError):
        await trip.send(NOAH, "Thanks!")


async def test_a_cancelled_trip_stays_readable_for_its_members(trip: Trip) -> None:
    await trip.events.trip_cancelled(trip_id=TRIP)

    view = await trip.read(NOAH)

    assert view.closed
    assert view.messages[-1].body == "Maya cancelled the trip"


async def test_with_accounts_down_the_chat_still_works_without_names(trip: Trip) -> None:
    await trip.send(MAYA, "Leaving now")
    trip.contacts.unavailable = True

    view = await trip.read(NOAH)

    assert [m.first_name for m in view.members] == ["Driver", "Rider"]
    assert [m.body for m in view.messages] == ["Driver accepted you", "Leaving now"]
    assert view.messages[1].sender_name == "Driver"


async def test_names_are_asked_for_once_per_page(trip: Trip) -> None:
    await trip.send(MAYA, "Leaving now")
    await trip.send(MAYA, "Five minutes away")

    await trip.read(NOAH)

    assert len(trip.contacts.asked) == 1
    assert sorted(map(str, trip.contacts.asked[0])) == sorted(map(str, [MAYA, NOAH]))


async def test_a_sent_message_comes_back_as_mine_with_my_role(trip: Trip) -> None:
    sent = await trip.send(NOAH, "On my way", name="Noah")

    assert (sent.sender_id, sent.sender_name, sent.sender_role, sent.body, sent.mine) == (
        NOAH,
        "Noah",
        TripRole.RIDER,
        "On my way",
        True,
    )
    assert sent.id == (await trip.read(NOAH)).messages[-1].id


async def test_a_sent_message_without_a_name_uses_the_fallback(trip: Trip) -> None:
    sent = await trip.send(MAYA, "Leaving now", name=None)

    assert sent.sender_name == "Driver"

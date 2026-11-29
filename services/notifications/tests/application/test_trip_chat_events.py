"""TripChatEvents (#61): the chat starts with the first accepted rider, says who joins and
leaves, and becomes read-only when the trip is completed or cancelled."""

from uuid import uuid4

import pytest

from notifications.application.trip_chat_events import TripChatEvents
from notifications.domain.chat import ChatEvent
from notifications.domain.errors import ChatClosedError
from notifications.testing import InMemoryTripChats

TRIP, DRIVER, RIDER, SECOND_RIDER = uuid4(), uuid4(), uuid4(), uuid4()


@pytest.fixture
def chats() -> InMemoryTripChats:
    return InMemoryTripChats()


@pytest.fixture
def events(chats: InMemoryTripChats) -> TripChatEvents:
    return TripChatEvents(chats)


async def test_there_is_no_chat_before_a_rider_is_accepted(chats: InMemoryTripChats) -> None:
    assert await chats.get(TRIP) is None
    assert await chats.add_message(TRIP, DRIVER, "Anyone?") is None


async def test_the_first_accepted_rider_starts_the_chat(
    chats: InMemoryTripChats, events: TripChatEvents
) -> None:
    await events.rider_accepted(trip_id=TRIP, rider_id=RIDER)

    chat = await chats.get(TRIP)
    assert chat is not None
    assert not chat.closed
    assert chats.events(TRIP) == [(ChatEvent.RIDER_JOINED, RIDER)]


async def test_more_riders_join_the_same_chat(
    chats: InMemoryTripChats, events: TripChatEvents
) -> None:
    await events.rider_accepted(trip_id=TRIP, rider_id=RIDER)
    started = await chats.get(TRIP)

    await events.rider_accepted(trip_id=TRIP, rider_id=SECOND_RIDER)

    assert await chats.get(TRIP) == started
    assert chats.events(TRIP) == [
        (ChatEvent.RIDER_JOINED, RIDER),
        (ChatEvent.RIDER_JOINED, SECOND_RIDER),
    ]


async def test_a_rider_who_leaves_is_mentioned(
    chats: InMemoryTripChats, events: TripChatEvents
) -> None:
    await events.rider_accepted(trip_id=TRIP, rider_id=RIDER)

    await events.rider_left(trip_id=TRIP, rider_id=RIDER)

    assert chats.events(TRIP)[-1] == (ChatEvent.RIDER_LEFT, RIDER)


async def test_leaving_a_trip_with_no_chat_starts_nothing(
    chats: InMemoryTripChats, events: TripChatEvents
) -> None:
    await events.rider_left(trip_id=TRIP, rider_id=RIDER)

    assert await chats.get(TRIP) is None
    assert chats.saved == []


@pytest.mark.parametrize(
    ("end", "event"),
    [("trip_completed", ChatEvent.TRIP_COMPLETED), ("trip_cancelled", ChatEvent.TRIP_CANCELLED)],
)
async def test_the_end_of_the_trip_is_the_last_message_and_closes_the_chat(
    chats: InMemoryTripChats, events: TripChatEvents, end: str, event: ChatEvent
) -> None:
    await events.rider_accepted(trip_id=TRIP, rider_id=RIDER)
    await chats.add_message(TRIP, DRIVER, "Leaving now")

    await getattr(events, end)(trip_id=TRIP)

    chat = await chats.get(TRIP)
    assert chat is not None
    assert chat.closed
    assert chats.events(TRIP)[-1] == (event, None)
    with pytest.raises(ChatClosedError):
        await chats.add_message(TRIP, RIDER, "Thanks!")


async def test_the_chat_stays_readable_after_it_closes(
    chats: InMemoryTripChats, events: TripChatEvents
) -> None:
    await events.rider_accepted(trip_id=TRIP, rider_id=RIDER)
    await chats.add_message(TRIP, DRIVER, "Leaving now")

    await events.trip_completed(trip_id=TRIP)

    bodies = [m.body for m in await chats.messages(TRIP, after=None, limit=50)]
    assert "Leaving now" in bodies


async def test_ending_a_trip_with_no_chat_starts_nothing(
    chats: InMemoryTripChats, events: TripChatEvents
) -> None:
    await events.trip_cancelled(trip_id=TRIP)

    assert await chats.get(TRIP) is None
    assert chats.saved == []

"""SQLAlchemyTripChats (#61) against a real PostgreSQL."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from notifications.adapters.persistence.tables import chat_messages
from notifications.adapters.persistence.trip_chats import SQLAlchemyTripChats
from notifications.domain.chat import MAX_MESSAGE_LENGTH, ChatEvent, ChatMessageKind
from notifications.domain.errors import ChatClosedError

DRIVER, RIDER = uuid4(), uuid4()


async def started(session: AsyncSession) -> tuple[SQLAlchemyTripChats, object]:
    chats, trip = SQLAlchemyTripChats(session), uuid4()
    await chats.start(trip)
    return chats, trip


async def test_a_trip_has_no_chat_until_it_starts(session: AsyncSession) -> None:
    chats, trip = SQLAlchemyTripChats(session), uuid4()

    assert await chats.get(trip) is None
    assert await chats.add_message(trip, DRIVER, "Anyone?") is None
    assert await chats.add_event(trip, ChatEvent.RIDER_JOINED, RIDER) is None


async def test_starting_twice_keeps_the_first_start(session: AsyncSession) -> None:
    chats, trip = await started(session)
    first = await chats.get(trip)

    await chats.start(trip)

    assert await chats.get(trip) == first
    assert first is not None and not first.closed


async def test_messages_come_back_oldest_first_and_after_an_id(session: AsyncSession) -> None:
    chats, trip = await started(session)
    joined = await chats.add_event(trip, ChatEvent.RIDER_JOINED, RIDER)
    hello = await chats.add_message(trip, RIDER, "Red parka at Pembina")
    leaving = await chats.add_message(trip, DRIVER, "Leaving now")
    assert joined and hello and leaving

    everything = await chats.messages(trip, after=None, limit=50)
    newer = await chats.messages(trip, after=hello.id, limit=50)

    assert [m.id for m in everything] == [joined.id, hello.id, leaving.id]
    assert joined.id < hello.id < leaving.id
    assert [m.body for m in newer] == ["Leaving now"]


async def test_a_message_and_a_system_message_keep_what_they_need(session: AsyncSession) -> None:
    chats, trip = await started(session)

    said = await chats.add_message(trip, RIDER, "On my way")
    joined = await chats.add_event(trip, ChatEvent.RIDER_JOINED, RIDER)

    assert said is not None and joined is not None
    assert (said.kind, said.sender_id, said.body, said.event) == (
        ChatMessageKind.MESSAGE,
        RIDER,
        "On my way",
        None,
    )
    assert (joined.kind, joined.sender_id, joined.body, joined.event, joined.subject_id) == (
        ChatMessageKind.SYSTEM,
        None,
        None,
        ChatEvent.RIDER_JOINED,
        RIDER,
    )
    assert said.sent_at.tzinfo is not None


async def test_limit_caps_how_many_come_back(session: AsyncSession) -> None:
    chats, trip = await started(session)
    for n in range(5):
        await chats.add_message(trip, DRIVER, f"Message {n}")

    first_two = await chats.messages(trip, after=None, limit=2)

    assert [m.body for m in first_two] == ["Message 0", "Message 1"]


async def test_each_trip_only_sees_its_own_messages(session: AsyncSession) -> None:
    chats, trip = await started(session)
    other = uuid4()
    await chats.start(other)
    await chats.add_message(trip, DRIVER, "Mine")
    await chats.add_message(other, DRIVER, "Theirs")

    assert [m.body for m in await chats.messages(trip, after=None, limit=50)] == ["Mine"]


async def test_a_closed_chat_keeps_its_messages_and_refuses_new_ones(
    session: AsyncSession,
) -> None:
    chats, trip = await started(session)
    await chats.add_message(trip, DRIVER, "Leaving now")
    await chats.add_event(trip, ChatEvent.TRIP_COMPLETED)

    await chats.close(trip)
    closed = await chats.get(trip)
    await chats.close(trip)

    assert closed is not None and closed.closed
    assert await chats.get(trip) == closed  # closing again keeps the first time
    with pytest.raises(ChatClosedError):
        await chats.add_message(trip, RIDER, "Thanks!")
    assert [m.body for m in await chats.messages(trip, after=None, limit=50)] == [
        "Leaving now",
        None,
    ]


async def test_closing_a_trip_with_no_chat_changes_nothing(session: AsyncSession) -> None:
    chats, trip = SQLAlchemyTripChats(session), uuid4()

    await chats.close(trip)

    assert await chats.get(trip) is None


@pytest.mark.parametrize("body", ["", "x" * (MAX_MESSAGE_LENGTH + 1)], ids=["empty", "too-long"])
async def test_the_database_refuses_bodies_outside_1_to_500(
    session: AsyncSession, body: str
) -> None:
    chats, trip = await started(session)

    with pytest.raises(IntegrityError):
        await chats.add_message(trip, RIDER, body)


async def test_the_database_refuses_a_message_with_no_sender(session: AsyncSession) -> None:
    _, trip = await started(session)

    with pytest.raises(IntegrityError):
        await session.execute(
            insert(chat_messages).values(trip_id=trip, kind="message", body="Who am I?")
        )


async def test_a_second_writer_waits_so_ids_appear_in_order(database_url: str) -> None:
    """The guarantee polling relies on: while one message for a trip isn't committed yet,
    a second one for the same trip waits, so it can't get a later ID and be seen first."""
    engine = create_async_engine(database_url)
    trip = uuid4()
    try:
        async with AsyncSession(engine) as setup, setup.begin():
            await SQLAlchemyTripChats(setup).start(trip)

        async with AsyncSession(engine) as first, AsyncSession(engine) as second:
            await first.begin()
            earlier = await SQLAlchemyTripChats(first).add_message(trip, DRIVER, "First")

            async def write_second() -> int:
                async with second.begin():
                    later = await SQLAlchemyTripChats(second).add_message(trip, RIDER, "Second")
                    assert later is not None
                    return later.id

            waiting = asyncio.create_task(write_second())
            await asyncio.sleep(0.5)
            assert not waiting.done(), "the second writer should wait for the first to commit"

            await first.commit()
            later_id = await asyncio.wait_for(waiting, timeout=5)

        assert earlier is not None
        assert later_id > earlier.id
    finally:
        await engine.dispose()


async def test_writers_to_different_trips_dont_wait_for_each_other(database_url: str) -> None:
    engine = create_async_engine(database_url)
    trip, other = uuid4(), uuid4()
    try:
        async with AsyncSession(engine) as setup, setup.begin():
            await SQLAlchemyTripChats(setup).start(trip)
            await SQLAlchemyTripChats(setup).start(other)

        async with AsyncSession(engine) as first, AsyncSession(engine) as second:
            await first.begin()
            await SQLAlchemyTripChats(first).add_message(trip, DRIVER, "Holding this trip's lock")

            async with second.begin():
                other_message = await asyncio.wait_for(
                    SQLAlchemyTripChats(second).add_message(other, DRIVER, "Other trip"),
                    timeout=2,
                )

            await first.rollback()

        assert other_message is not None
    finally:
        await engine.dispose()

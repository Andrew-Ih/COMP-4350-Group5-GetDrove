"""PostgreSQL implementation of ``TripChats`` (#61).

Why a lock per trip: an ID is handed out when a row is inserted, but other sessions only see
the row once its transaction commits. Two people posting at the same moment could get IDs
41 and 42 and commit 42 first; a reader polling right then sees 42, asks for messages after
42 next time, and never sees 41. So every write locks its trip's ``trip_chat_state`` row
first (``SELECT … FOR UPDATE``) and keeps the lock until it commits: the next write to the
same trip waits, so IDs appear in order. Different trips don't wait for each other.

Posting also takes the lock before checking who's a member (``SendChatMessage``), and the
event that removes a rider takes it too (it writes "rider left"), so a rider removed at the
same moment can't post after losing access.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from notifications.adapters.persistence.tables import chat_messages, trip_chat_state
from notifications.domain.chat import ChatEvent, ChatMessage, ChatMessageKind, TripChat
from notifications.domain.errors import ChatClosedError


class SQLAlchemyTripChats:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def start(self, trip_id: UUID) -> None:
        await self.session.execute(
            pg_insert(trip_chat_state).values(trip_id=trip_id).on_conflict_do_nothing()
        )

    async def close(self, trip_id: UUID) -> None:
        await self.session.execute(
            update(trip_chat_state)
            .where(
                trip_chat_state.c.trip_id == trip_id,
                trip_chat_state.c.read_only_since.is_(None),
            )
            .values(read_only_since=func.now())
        )

    async def get(self, trip_id: UUID) -> TripChat | None:
        row = (
            (
                await self.session.execute(
                    select(trip_chat_state).where(trip_chat_state.c.trip_id == trip_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _chat(row)

    async def add_message(self, trip_id: UUID, sender_id: UUID, body: str) -> ChatMessage | None:
        chat = await self.lock(trip_id)
        if chat is None:
            return None
        if chat.closed:
            raise ChatClosedError()
        return await self._insert(
            trip_id=trip_id, kind=ChatMessageKind.MESSAGE.value, sender_id=sender_id, body=body
        )

    async def add_event(
        self, trip_id: UUID, event: ChatEvent, subject_id: UUID | None = None
    ) -> ChatMessage | None:
        # Unlike add_message, this doesn't refuse a closed chat, on purpose: the events that
        # close a chat write their own system message just before closing it, and nothing is
        # accepted, declined or cancelled on a trip after it's completed or cancelled.
        if await self.lock(trip_id) is None:
            return None
        return await self._insert(
            trip_id=trip_id,
            kind=ChatMessageKind.SYSTEM.value,
            event=event.value,
            subject_id=subject_id,
        )

    async def messages(self, trip_id: UUID, *, after: int | None, limit: int) -> list[ChatMessage]:
        query = select(chat_messages).where(chat_messages.c.trip_id == trip_id)
        if after is not None:
            query = query.where(chat_messages.c.id > after)
        rows = await self.session.execute(query.order_by(chat_messages.c.id).limit(limit))
        return [_message(row) for row in rows.mappings()]

    async def lock(self, trip_id: UUID) -> TripChat | None:
        """Locks the trip's chat row until this transaction ends (see the module docstring)."""
        row = (
            (
                await self.session.execute(
                    select(trip_chat_state)
                    .where(trip_chat_state.c.trip_id == trip_id)
                    .with_for_update()
                )
            )
            .mappings()
            .one_or_none()
        )
        return None if row is None else _chat(row)

    async def _insert(self, **values: Any) -> ChatMessage:
        row = (
            (
                await self.session.execute(
                    insert(chat_messages).values(**values).returning(chat_messages)
                )
            )
            .mappings()
            .one()
        )
        return _message(row)


def _chat(row: RowMapping) -> TripChat:
    return TripChat(
        trip_id=row["trip_id"],
        started_at=row["started_at"],
        read_only_since=row["read_only_since"],
    )


def _message(row: RowMapping) -> ChatMessage:
    return ChatMessage(
        id=row["id"],
        trip_id=row["trip_id"],
        kind=ChatMessageKind(row["kind"]),
        sent_at=row["sent_at"],
        sender_id=row["sender_id"],
        body=row["body"],
        event=None if row["event"] is None else ChatEvent(row["event"]),
        subject_id=row["subject_id"],
    )

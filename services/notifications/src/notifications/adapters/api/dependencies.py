"""Dependencies for the Notifications API handlers: each request runs its use case in its
own database session."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from notifications.adapters.persistence.notification_store import SQLAlchemyNotificationStore
from notifications.adapters.persistence.trip_chats import SQLAlchemyTripChats
from notifications.adapters.persistence.trip_members import SQLAlchemyTripMembers
from notifications.application.notification_bell import (
    ListNotifications,
    MarkAllNotificationsRead,
    MarkNotificationRead,
)
from notifications.application.ports import ContactDirectory
from notifications.application.trip_chat import (
    ChatLine,
    ChatView,
    ReadTripChat,
    SendChatMessage,
    first_names,
)
from notifications.domain.notifications import NotificationPage


class NotificationBell:
    """The bell's three operations, each in its own transaction."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions

    async def list(self, *, user_id: UUID, limit: int) -> NotificationPage:
        async with self.sessions() as session:
            store = SQLAlchemyNotificationStore(session)
            return await ListNotifications(store).execute(user_id=user_id, limit=limit)

    async def mark_read(self, *, user_id: UUID, notification_id: UUID) -> None:
        async with self.sessions() as session, session.begin():
            store = SQLAlchemyNotificationStore(session)
            await MarkNotificationRead(store).execute(
                user_id=user_id, notification_id=notification_id
            )

    async def mark_all_read(self, *, user_id: UUID) -> None:
        async with self.sessions() as session, session.begin():
            store = SQLAlchemyNotificationStore(session)
            await MarkAllNotificationsRead(store).execute(user_id=user_id)


def get_notification_bell(request: Request) -> NotificationBell:
    return NotificationBell(request.app.state.sessions)


NotificationBellService = Annotated[NotificationBell, Depends(get_notification_bell)]


class TripChat:
    """The trip chat's two operations (#62), each in its own session."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], contacts: ContactDirectory
    ) -> None:
        self.sessions = sessions
        self.contacts = contacts

    async def read(
        self, *, trip_id: UUID, user_id: UUID, after: int | None, limit: int
    ) -> ChatView:
        async with self.sessions() as session:
            return await ReadTripChat(
                SQLAlchemyTripMembers(session), SQLAlchemyTripChats(session), self.contacts
            ).execute(trip_id=trip_id, user_id=user_id, after=after, limit=limit)

    async def send(self, *, trip_id: UUID, user_id: UUID, body: str) -> ChatLine:
        # Ask Accounts for the sender's name first: saving locks the trip's chat until the
        # transaction ends, and nobody else on the trip should wait on Accounts.
        name = (await first_names(self.contacts, [user_id])).get(user_id)
        async with self.sessions() as session, session.begin():
            return await SendChatMessage(
                SQLAlchemyTripMembers(session), SQLAlchemyTripChats(session)
            ).execute(trip_id=trip_id, user_id=user_id, body=body, sender_name=name)


def get_trip_chat(request: Request) -> TripChat:
    return TripChat(request.app.state.sessions, request.app.state.contacts)


TripChatService = Annotated[TripChat, Depends(get_trip_chat)]

"""In-memory fakes of Notifications' ports, for tests only (like ``accounts.testing``)."""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from notifications.application.ports import ContactsUnavailableError
from notifications.domain.chat import ChatEvent, ChatMessage, ChatMessageKind, TripChat
from notifications.domain.errors import ChatClosedError
from notifications.domain.notification_email import Contact
from notifications.domain.notifications import Notification
from notifications.domain.reminders import ReminderStatus, TripReminder
from notifications.domain.trip_members import TripMember, TripRole
from notifications.domain.verification_email import EmailMessage


class FakeEmailSender:
    """Keeps sent emails in ``sent``. Set ``fail_with`` to make the next sends raise, or add
    addresses to ``rejects`` to make only emails to them fail."""

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []
        self.fail_with: Exception | None = None
        self.rejects: set[str] = set()

    async def send(self, message: EmailMessage) -> None:
        if self.fail_with is not None:
            raise self.fail_with
        if message.to in self.rejects:
            raise ConnectionError("The mail server rejected this address")
        self.sent.append(message)


class InMemoryNotificationStore:
    """``NotificationStore`` in a dict, behaving like the PostgreSQL one."""

    def __init__(self, *notifications: Notification) -> None:
        self.notifications = {item.id: item for item in notifications}

    async def add(self, notification: Notification) -> None:
        self.notifications[notification.id] = notification

    async def latest(self, user_id: UUID, limit: int) -> list[Notification]:
        mine = [item for item in self.notifications.values() if item.user_id == user_id]
        mine.sort(key=lambda item: (item.created_at, item.id), reverse=True)
        return mine[:limit]

    async def unread_count(self, user_id: UUID) -> int:
        return sum(
            1
            for item in self.notifications.values()
            if item.user_id == user_id and item.read_at is None
        )

    async def mark_read(self, user_id: UUID, notification_id: UUID, at: datetime) -> bool:
        item = self.notifications.get(notification_id)
        if item is None or item.user_id != user_id:
            return False
        if item.read_at is None:
            self.notifications[notification_id] = replace(item, read_at=at)
        return True

    async def mark_all_read(self, user_id: UUID, at: datetime) -> None:
        for item in list(self.notifications.values()):
            if item.user_id == user_id and item.read_at is None:
                self.notifications[item.id] = replace(item, read_at=at)


class FakeContactDirectory:
    """Contacts from a dict. Set ``unavailable`` to make lookups fail like a down Accounts."""

    def __init__(self, contacts: dict[UUID, Contact] | None = None) -> None:
        self.known = dict(contacts or {})
        self.unavailable = False
        self.asked: list[list[UUID]] = []

    async def contacts(self, user_ids: Sequence[UUID]) -> dict[UUID, Contact]:
        self.asked.append(list(user_ids))
        if self.unavailable:
            raise ContactsUnavailableError("Accounts is down")
        return {user_id: self.known[user_id] for user_id in user_ids if user_id in self.known}


class InMemoryTripMembers:
    """``TripMembers`` in a dict, behaving like the PostgreSQL one."""

    def __init__(self) -> None:
        self.members: dict[tuple[UUID, UUID], TripMember] = {}

    async def add_driver(self, trip_id: UUID, driver_id: UUID) -> None:
        self.members.setdefault(
            (trip_id, driver_id), TripMember(trip_id, driver_id, TripRole.DRIVER)
        )

    async def add_rider(self, trip_id: UUID, rider_id: UUID) -> None:
        self.members[(trip_id, rider_id)] = TripMember(trip_id, rider_id, TripRole.RIDER)

    async def remove_rider(self, trip_id: UUID, rider_id: UUID) -> None:
        member = self.members.get((trip_id, rider_id))
        if member is not None and member.role is TripRole.RIDER:
            self.members[(trip_id, rider_id)] = replace(member, active=False)

    async def active(self, trip_id: UUID) -> list[TripMember]:
        found = [m for m in self.members.values() if m.trip_id == trip_id and m.active]
        return sorted(found, key=lambda m: (m.role is not TripRole.DRIVER, str(m.user_id)))


class InMemoryTripChats:
    """``TripChats`` in dicts, behaving like the PostgreSQL one (one writer at a time)."""

    def __init__(self) -> None:
        self.chats: dict[UUID, TripChat] = {}
        self.saved: list[ChatMessage] = []

    async def start(self, trip_id: UUID) -> None:
        self.chats.setdefault(trip_id, TripChat(trip_id, started_at=datetime.now(UTC)))

    async def close(self, trip_id: UUID) -> None:
        chat = self.chats.get(trip_id)
        if chat is not None and not chat.closed:
            self.chats[trip_id] = replace(chat, read_only_since=datetime.now(UTC))

    async def get(self, trip_id: UUID) -> TripChat | None:
        return self.chats.get(trip_id)

    async def lock(self, trip_id: UUID) -> TripChat | None:
        return self.chats.get(trip_id)  # one task at a time here, so nothing to wait for

    async def add_message(self, trip_id: UUID, sender_id: UUID, body: str) -> ChatMessage | None:
        chat = self.chats.get(trip_id)
        if chat is None:
            return None
        if chat.closed:
            raise ChatClosedError()
        return self._save(trip_id, ChatMessageKind.MESSAGE, sender_id=sender_id, body=body)

    async def add_event(
        self, trip_id: UUID, event: ChatEvent, subject_id: UUID | None = None
    ) -> ChatMessage | None:
        if trip_id not in self.chats:
            return None
        return self._save(trip_id, ChatMessageKind.SYSTEM, event=event, subject_id=subject_id)

    async def messages(self, trip_id: UUID, *, after: int | None, limit: int) -> list[ChatMessage]:
        found = [m for m in self.saved if m.trip_id == trip_id and (after is None or m.id > after)]
        return found[:limit]

    def events(self, trip_id: UUID) -> list[tuple[ChatEvent | None, UUID | None]]:
        """The trip's system messages as (event, who it's about), for short assertions."""
        return [
            (m.event, m.subject_id)
            for m in self.saved
            if m.trip_id == trip_id and m.kind is ChatMessageKind.SYSTEM
        ]

    def _save(self, trip_id: UUID, kind: ChatMessageKind, **fields: Any) -> ChatMessage:
        message = ChatMessage(
            id=len(self.saved) + 1, trip_id=trip_id, kind=kind, sent_at=datetime.now(UTC), **fields
        )
        self.saved.append(message)
        return message


class InMemoryReminderStore:
    """``ReminderStore`` in a dict keyed by request, behaving like the PostgreSQL one (one
    worker, so nothing is ever locked by someone else)."""

    def __init__(self, *reminders: TripReminder) -> None:
        self.reminders: dict[UUID, TripReminder] = {r.request_id: r for r in reminders}
        self.handled_at: dict[UUID, datetime] = {}

    async def add(self, reminder: TripReminder) -> bool:
        if reminder.request_id in self.reminders:
            return False
        self.reminders[reminder.request_id] = reminder
        return True

    async def cancel_for_request(self, request_id: UUID) -> int:
        return self._cancel([r for r in self.reminders.values() if r.request_id == request_id])

    async def cancel_for_trip(self, trip_id: UUID) -> int:
        return self._cancel([r for r in self.reminders.values() if r.trip_id == trip_id])

    async def claim_next_due(
        self, now: datetime, skip: Collection[UUID] = ()
    ) -> TripReminder | None:
        due = [
            r
            for r in self.reminders.values()
            if r.status is ReminderStatus.PENDING and r.send_at <= now and r.id not in skip
        ]
        return min(due, key=lambda r: (r.send_at, str(r.id)), default=None)

    async def mark_sent(self, reminder_id: UUID, at: datetime) -> None:
        self._finish(reminder_id, ReminderStatus.SENT, at)

    async def mark_skipped(self, reminder_id: UUID, at: datetime) -> None:
        self._finish(reminder_id, ReminderStatus.SKIPPED, at)

    def status(self, request_id: UUID) -> ReminderStatus:
        return self.reminders[request_id].status

    def _finish(self, reminder_id: UUID, status: ReminderStatus, at: datetime) -> None:
        for reminder in list(self.reminders.values()):
            if reminder.id == reminder_id and reminder.status is ReminderStatus.PENDING:
                self.reminders[reminder.request_id] = replace(reminder, status=status)
                self.handled_at[reminder_id] = at

    def _cancel(self, reminders: list[TripReminder]) -> int:
        pending = [r for r in reminders if r.status is ReminderStatus.PENDING]
        for reminder in pending:
            self.reminders[reminder.request_id] = replace(reminder, status=ReminderStatus.CANCELLED)
        return len(pending)

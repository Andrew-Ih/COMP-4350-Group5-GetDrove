"""Reading and posting in a trip's chat (#62).

A trip with no accepted rider yet has no chat (``ChatNotFoundError``), checked first, so
the driver gets it too: they aren't in ``trip_members`` until someone requests a seat.
Otherwise only the trip's driver and its active accepted riders can read or post: anyone
else, including a rider who left the trip, gets ``NotAChatMemberError`` (#63). Saying
"no chat yet" first only tells someone who already has the trip's ID that nobody's been
accepted. Posting to a completed or cancelled trip's chat raises ``ChatClosedError``;
reading it still works.

Names come from Accounts, first names only. If Accounts can't be reached the chat still
works, showing "Driver" or "Rider" instead of a name.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from notifications.application.ports import (
    ContactDirectory,
    ContactsUnavailableError,
    TripChats,
    TripMembers,
)
from notifications.domain.chat import ChatMessage, ChatMessageKind, system_sentence
from notifications.domain.errors import ChatNotFoundError, NotAChatMemberError
from notifications.domain.trip_members import TripMember, TripRole

# Shown instead of a name when Accounts can't be reached.
FALLBACK_NAMES = {TripRole.DRIVER: "Driver", TripRole.RIDER: "Rider"}


@dataclass(frozen=True)
class ChatParticipant:
    user_id: UUID
    first_name: str
    role: TripRole


@dataclass(frozen=True)
class ChatLine:
    """One message as the reader sees it: system messages are already in words."""

    id: int
    kind: ChatMessageKind
    sender_id: UUID | None
    sender_name: str | None
    sender_role: TripRole | None
    body: str
    sent_at: datetime
    mine: bool


@dataclass(frozen=True)
class ChatView:
    members: list[ChatParticipant]
    messages: list[ChatLine]
    closed: bool


async def first_names(contacts: ContactDirectory, user_ids: Iterable[UUID]) -> dict[UUID, str]:
    """First names by user ID; empty if Accounts can't be reached (the chat uses fallbacks)."""
    try:
        found = await contacts.contacts(list(dict.fromkeys(user_ids)))
    except ContactsUnavailableError:
        return {}
    return {user_id: contact.first_name for user_id, contact in found.items()}


def _member_or_refuse(members: list[TripMember], user_id: UUID) -> TripMember:
    for member in members:
        if member.user_id == user_id:
            return member
    raise NotAChatMemberError()


def _driver(members: list[TripMember]) -> UUID | None:
    return next((m.user_id for m in members if m.role is TripRole.DRIVER), None)


class ReadTripChat:
    def __init__(self, members: TripMembers, chats: TripChats, contacts: ContactDirectory) -> None:
        self._members = members
        self._chats = chats
        self._contacts = contacts

    async def execute(
        self, *, trip_id: UUID, user_id: UUID, after: int | None, limit: int
    ) -> ChatView:
        chat = await self._chats.get(trip_id)
        if chat is None:
            raise ChatNotFoundError()
        members = await self._members.active(trip_id)
        _member_or_refuse(members, user_id)
        messages = await self._chats.messages(trip_id, after=after, limit=limit)

        driver_id = _driver(members)
        # Everyone named anywhere on the page: members, senders, and riders in system
        # messages (a rider who left is no longer a member but is still named).
        names = await first_names(
            self._contacts,
            [m.user_id for m in members]
            + [m.sender_id for m in messages if m.sender_id]
            + [m.subject_id for m in messages if m.subject_id],
        )

        def name(person: UUID, role: TripRole) -> str:
            return names.get(person, FALLBACK_NAMES[role])

        def role_of(person: UUID) -> TripRole:
            return TripRole.DRIVER if person == driver_id else TripRole.RIDER

        def line(message: ChatMessage) -> ChatLine:
            if message.kind is ChatMessageKind.SYSTEM and message.event is not None:
                body = system_sentence(
                    message.event,
                    reader_id=user_id,
                    driver_id=driver_id,
                    driver_name=name(driver_id, TripRole.DRIVER) if driver_id else "The driver",
                    subject_id=message.subject_id,
                    subject_name=(
                        name(message.subject_id, TripRole.RIDER)
                        if message.subject_id
                        else "A rider"
                    ),
                )
                return ChatLine(
                    id=message.id,
                    kind=message.kind,
                    sender_id=None,
                    sender_name=None,
                    sender_role=None,
                    body=body,
                    sent_at=message.sent_at,
                    mine=False,
                )
            sender, text = message.sender_id, message.body
            if sender is None or text is None:  # the table's check constraint rules this out
                raise ValueError(f"Chat message {message.id} has no sender or text")
            return ChatLine(
                id=message.id,
                kind=message.kind,
                sender_id=sender,
                sender_name=name(sender, role_of(sender)),
                sender_role=role_of(sender),
                body=text,
                sent_at=message.sent_at,
                mine=sender == user_id,
            )

        return ChatView(
            members=[ChatParticipant(m.user_id, name(m.user_id, m.role), m.role) for m in members],
            messages=[line(m) for m in messages],
            closed=chat.closed,
        )


class SendChatMessage:
    """Posts as ``user_id``. The caller looks up the sender's name before the transaction,
    so the trip's chat isn't kept locked while Accounts answers."""

    def __init__(self, members: TripMembers, chats: TripChats) -> None:
        self._members = members
        self._chats = chats

    async def execute(
        self, *, trip_id: UUID, user_id: UUID, body: str, sender_name: str | None
    ) -> ChatLine:
        # Lock the chat before checking membership: an event removing this rider takes the
        # same lock, so either it has committed (and the check below sees it) or it waits
        # until this message is saved. Same order as reading: no chat yet (404) before not a
        # member (403), and both before anything is saved.
        if await self._chats.lock(trip_id) is None:
            raise ChatNotFoundError()
        member = _member_or_refuse(await self._members.active(trip_id), user_id)
        saved = await self._chats.add_message(trip_id, user_id, body)
        if saved is None:  # can't happen while we hold the lock; nothing was saved
            raise ChatNotFoundError()
        return ChatLine(
            id=saved.id,
            kind=saved.kind,
            sender_id=user_id,
            sender_name=sender_name or FALLBACK_NAMES[member.role],
            sender_role=member.role,
            body=body,
            sent_at=saved.sent_at,
            mine=True,
        )

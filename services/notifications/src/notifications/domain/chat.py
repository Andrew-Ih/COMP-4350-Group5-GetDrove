"""The trip group chat (#60, #61): one chat per trip, for its driver and accepted riders.

It starts when the first rider is accepted and becomes read-only when the trip is completed
or cancelled. Besides what people write, it keeps what happened on the trip ("Maya accepted
Noah") as system messages. Those store the event and who it's about, not a sentence, because
the sentence depends on who reads it ("Maya accepted you").
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

# The longest message someone can write, in characters (#62).
MAX_MESSAGE_LENGTH = 500


class ChatMessageKind(StrEnum):
    MESSAGE = "message"  # written by the driver or a rider
    SYSTEM = "system"  # written by GetDrove about something that happened


class ChatEvent(StrEnum):
    """What a system message is about."""

    RIDER_JOINED = "rider_joined"  # the driver accepted a rider (or auto-accept did)
    RIDER_LEFT = "rider_left"  # an accepted rider cancelled, was removed, or their card failed
    TRIP_COMPLETED = "trip_completed"
    TRIP_CANCELLED = "trip_cancelled"


@dataclass(frozen=True)
class TripChat:
    trip_id: UUID
    started_at: datetime
    read_only_since: datetime | None = None

    @property
    def closed(self) -> bool:
        """The trip was completed or cancelled: it can be read, not written to."""
        return self.read_only_since is not None


@dataclass(frozen=True)
class ChatMessage:
    """One message. ``id`` only grows within a trip, so a client that has seen up to some ID
    asks for the ones after it. A ``MESSAGE`` has a sender and a body; a ``SYSTEM`` message
    has an event and, for riders joining or leaving, who it's about."""

    id: int
    trip_id: UUID
    kind: ChatMessageKind
    sent_at: datetime
    sender_id: UUID | None = None
    body: str | None = None
    event: ChatEvent | None = None
    subject_id: UUID | None = None


def system_sentence(
    event: ChatEvent,
    *,
    reader_id: UUID,
    driver_id: UUID | None,
    driver_name: str,
    subject_id: UUID | None = None,
    subject_name: str = "A rider",
) -> str:
    """A system message in words, for the person reading it (#62): "Maya accepted Noah",
    "Maya accepted you", or "You accepted Noah" for Maya herself. Why a rider left stays
    private (cancelled, removed, or a failed card all read the same)."""
    you_drive = reader_id == driver_id
    match event:
        case ChatEvent.RIDER_JOINED:
            if reader_id == subject_id:
                return f"{driver_name} accepted you"
            if you_drive:
                return f"You accepted {subject_name}"
            return f"{driver_name} accepted {subject_name}"
        case ChatEvent.RIDER_LEFT:
            return f"{subject_name} is no longer on this trip"
        case ChatEvent.TRIP_COMPLETED:
            return "The trip is complete, so this chat is now read-only"
        case ChatEvent.TRIP_CANCELLED:
            return "You cancelled the trip" if you_drive else f"{driver_name} cancelled the trip"

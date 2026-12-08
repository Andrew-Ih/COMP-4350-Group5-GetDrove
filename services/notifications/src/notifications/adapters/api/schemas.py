"""Request and response models for the Notifications API (Sprint 2 contract, #262).

JSON fields are camelCase; times are ISO 8601 with a timezone.
"""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from notifications.domain.notifications import NotificationType

__all__ = ["Notification", "NotificationList", "NotificationType", "Problem"]


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, validate_by_alias=True
    )


class Notification(ApiModel):
    id: UUID
    type: NotificationType
    title: str = Field(examples=["Request accepted"])
    body: str = Field(examples=["Maya accepted your request for Monday at 7:45 AM."])
    trip_id: UUID | None = Field(description="The trip it's about, to link to it.")
    request_id: UUID | None = Field(description="The seat request it's about, if any.")
    created_at: AwareDatetime
    read_at: AwareDatetime | None


class NotificationList(ApiModel):
    items: list[Notification] = Field(description="Newest first.")
    unread_count: int = Field(ge=0, description="All unread notifications, not just these.")


# ---------------------------------------------------------------- errors (documentation)


class InvalidFieldOut(ApiModel):
    field: str = Field(examples=["limit"])
    message: str = Field(examples=["Input should be less than or equal to 100"])


class Problem(ApiModel):
    """Every error response (RFC 9457 Problem Details, `application/problem+json`)."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    code: str = Field(description="Stable error name for the frontend to check.")
    request_id: str | None = None
    errors: list[InvalidFieldOut] | None = Field(
        default=None, description="Only on 422: the fields that were invalid."
    )


# ---------------------------------------------------------------- trip chat (#62)


class ChatMember(ApiModel):
    user_id: UUID
    first_name: str = Field(examples=["Andrew"])
    role: Literal["driver", "rider"]


class ChatMessage(ApiModel):
    id: int = Field(ge=1, description="Increasing within a trip: pass the last one as `after`.")
    kind: Literal["message", "system"] = Field(
        description='`system` messages are written by GetDrove ("Andrew accepted Noor and '
        'you"); they have no sender.'
    )
    sender_id: UUID | None
    sender_name: str | None = Field(examples=["Andrew"])
    sender_role: Literal["driver", "rider"] | None
    body: str = Field(examples=["Leaving now. River Ave is icy so I'm taking it slow."])
    sent_at: AwareDatetime
    mine: bool = Field(description="Sent by the logged-in user.")


class ChatPage(ApiModel):
    members: list[ChatMember] = Field(description="The driver and the accepted riders.")
    messages: list[ChatMessage] = Field(
        description="Oldest first. With `after`, only messages newer than it."
    )
    closed: bool = Field(description="The trip completed or was cancelled: read-only.")


ChatText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class PostChatMessage(ApiModel):
    body: ChatText = Field(description="1-500 characters after trimming.")

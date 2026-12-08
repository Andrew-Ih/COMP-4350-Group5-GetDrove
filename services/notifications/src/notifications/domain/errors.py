"""Errors the Notifications API turns into HTTP responses."""

from common_web.errors import ConflictError, ForbiddenError, NotFoundError


class NotAChatMemberError(ForbiddenError):
    """Only the trip's driver and its accepted riders can read or post in its chat (#62); a
    rider who left the trip is no longer one (#63)."""

    code = "not_a_member"
    title = "Not a member of this chat"

    def __init__(self) -> None:
        super().__init__("Only the trip's driver and its accepted riders can use its chat")


class ChatNotFoundError(NotFoundError):
    """The trip has no chat yet: it starts when the first rider is accepted (#61, #62)."""

    code = "chat_not_found"
    title = "Chat not found"

    def __init__(self) -> None:
        super().__init__("No chat for this trip (no rider has been accepted yet)")


class ChatClosedError(ConflictError):
    """The trip was completed or cancelled, so its chat is read-only (#61, #62)."""

    code = "chat_closed"
    title = "Chat closed"

    def __init__(self) -> None:
        super().__init__("The trip completed or was cancelled; the chat is read-only")


class NotificationNotFoundError(NotFoundError):
    """No notification with this ID belongs to the user. Someone else's notification gets
    the same answer as a missing one, so IDs can't be probed."""

    code = "notification_not_found"
    title = "Notification not found"

    def __init__(self) -> None:
        super().__init__("No notification with this ID for you")

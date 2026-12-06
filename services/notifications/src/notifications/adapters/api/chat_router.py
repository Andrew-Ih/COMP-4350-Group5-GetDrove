"""Notifications API, Sprint 3: the trip chat (contract #484, implemented in #62). Polling,
not WebSockets (ADR 0018): the frontend asks every few seconds with `after` set to the last
message it has."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query

from common_security.dependencies import AuthenticatedUser
from notifications.adapters.api.dependencies import TripChatService
from notifications.adapters.api.schemas import (
    ChatMember,
    ChatMessage,
    ChatPage,
    PostChatMessage,
    Problem,
)
from notifications.application.trip_chat import ChatLine

chat_router = APIRouter(prefix="/trips/{trip_id}/messages", tags=["chat"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


ERRORS: dict[int | str, dict[str, Any]] = {
    401: _problem("Missing or invalid access token", "unauthorized"),
    403: _problem(
        "Only the trip's driver and its accepted riders can use its chat", "not_a_member"
    ),
    404: _problem("No chat for this trip (no rider has been accepted yet)", "chat_not_found"),
    422: _problem("Invalid input; `errors` lists the fields", "invalid_input"),
}


@chat_router.get(
    "",
    summary="Trip chat messages",
    description="The trip's members and its messages, oldest first. Poll with `after` set to "
    "the last message's `id` to get only newer ones. Phone numbers and addresses are never "
    "part of it.",
    responses=ERRORS,
)
async def list_messages(
    trip_id: UUID,
    user: AuthenticatedUser,
    after: Annotated[int | None, Query(ge=1, description="Only messages newer than this.")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    *,
    chat: TripChatService,
) -> ChatPage:
    view = await chat.read(trip_id=trip_id, user_id=user.id, after=after, limit=limit)
    return ChatPage(
        members=[
            ChatMember(user_id=m.user_id, first_name=m.first_name, role=m.role.value)
            for m in view.members
        ],
        messages=[_message(line) for line in view.messages],
        closed=view.closed,
    )


@chat_router.post(
    "",
    status_code=201,
    summary="Send a chat message",
    description="Posts to the trip's chat as the logged-in user.",
    responses={
        **ERRORS,
        409: _problem("The trip completed or was cancelled; the chat is read-only", "chat_closed"),
    },
)
async def post_message(
    trip_id: UUID, body: PostChatMessage, user: AuthenticatedUser, chat: TripChatService
) -> ChatMessage:
    return _message(await chat.send(trip_id=trip_id, user_id=user.id, body=body.body))


def _message(line: ChatLine) -> ChatMessage:
    return ChatMessage(
        id=line.id,
        kind=line.kind.value,
        sender_id=line.sender_id,
        sender_name=line.sender_name,
        sender_role=line.sender_role.value if line.sender_role else None,
        body=line.body,
        sent_at=line.sent_at,
        mine=line.mine,
    )

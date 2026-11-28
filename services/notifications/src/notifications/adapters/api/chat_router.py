"""Notifications API, Sprint 3 contract: the trip chat (#62). Polling, not WebSockets
(ADR 0018). These return 501 until #62 implements them."""

from typing import Annotated, Any, NoReturn
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from common_security.dependencies import AuthenticatedUser
from notifications.adapters.api.schemas import ChatMessage, ChatPage, PostChatMessage, Problem

chat_router = APIRouter(prefix="/trips/{trip_id}/messages", tags=["chat"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


def _not_implemented() -> NoReturn:
    raise HTTPException(status_code=501, detail="Not implemented yet: this is a contract (#62).")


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
) -> ChatPage:
    _not_implemented()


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
    trip_id: UUID, body: PostChatMessage, user: AuthenticatedUser
) -> ChatMessage:
    _not_implemented()

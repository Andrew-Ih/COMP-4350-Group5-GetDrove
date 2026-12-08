"""Handlers that keep each trip's chat in step with Trips' and Payments' events (#61).

| Event | Stream | What the chat does |
|---|---|---|
| ``RequestAccepted`` | trips | starts (the first time); "rider joined" |
| ``RequestDeclined`` / ``RequestCancelled`` of an accepted rider | trips | "rider left" |
| ``PaymentFailed`` | payments | "rider left" (a hold is only placed once a rider is accepted) |
| ``TripCompleted`` | trips | "trip completed"; read-only |
| ``TripCancelled`` | trips | "trip cancelled"; read-only |

Registered alongside the notifications and reminders (``registration``), so each event's
changes commit together with its ``processed_events`` row and a repeated event changes
nothing.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from events import EventEnvelope
from events.catalog import (
    PaymentFailed,
    RequestAccepted,
    RequestCancelled,
    RequestDeclined,
    TripCancelled,
    TripCompleted,
)
from notifications.adapters.events.registration import HandlerMap
from notifications.adapters.persistence.trip_chats import SQLAlchemyTripChats
from notifications.application.trip_chat_events import TripChatEvents


def _chat(session: AsyncSession) -> TripChatEvents:
    return TripChatEvents(SQLAlchemyTripChats(session))


async def on_request_accepted(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(RequestAccepted)
    await _chat(session).rider_accepted(trip_id=data.trip_id, rider_id=data.rider_id)


async def on_request_declined(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(RequestDeclined)
    if data.was_accepted:  # a pending request was never in the chat
        await _chat(session).rider_left(trip_id=data.trip_id, rider_id=data.rider_id)


async def on_request_cancelled(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(RequestCancelled)
    if data.was_accepted:
        await _chat(session).rider_left(trip_id=data.trip_id, rider_id=data.rider_id)


async def on_payment_failed(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(PaymentFailed)
    await _chat(session).rider_left(trip_id=data.trip_id, rider_id=data.rider_id)


async def on_trip_completed(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(TripCompleted)
    await _chat(session).trip_completed(trip_id=data.trip_id)


async def on_trip_cancelled(event: EventEnvelope, session: AsyncSession) -> None:
    data = event.payload_as(TripCancelled)
    await _chat(session).trip_cancelled(trip_id=data.trip_id)


def chat_handlers() -> HandlerMap:
    """The trip chat's handlers, by event."""
    return {
        RequestAccepted: on_request_accepted,
        RequestDeclined: on_request_declined,
        RequestCancelled: on_request_cancelled,
        PaymentFailed: on_payment_failed,
        TripCompleted: on_trip_completed,
        TripCancelled: on_trip_cancelled,
    }

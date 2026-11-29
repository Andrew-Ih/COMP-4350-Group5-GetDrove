"""What the trip chat does with Trips' and Payments' events (#61).

- A rider is accepted: the trip's chat starts (the first time) and says they joined.
- An accepted rider leaves (cancels, is removed, or their card fails): the chat says so.
  Losing access is ``trip_members``' job (#63), done by ``TripEventNotifications``.
- The trip is completed or cancelled: the chat says so and becomes read-only. Its members
  stay members, so they can still read it.
"""

from uuid import UUID

from notifications.application.ports import TripChats
from notifications.domain.chat import ChatEvent


class TripChatEvents:
    def __init__(self, chats: TripChats) -> None:
        self._chats = chats

    async def rider_accepted(self, *, trip_id: UUID, rider_id: UUID) -> None:
        await self._chats.start(trip_id)
        await self._chats.add_event(trip_id, ChatEvent.RIDER_JOINED, rider_id)

    async def rider_left(self, *, trip_id: UUID, rider_id: UUID) -> None:
        # No chat yet means no rider was ever accepted: nothing to say.
        await self._chats.add_event(trip_id, ChatEvent.RIDER_LEFT, rider_id)

    async def trip_completed(self, *, trip_id: UUID) -> None:
        await self._end(trip_id, ChatEvent.TRIP_COMPLETED)

    async def trip_cancelled(self, *, trip_id: UUID) -> None:
        await self._end(trip_id, ChatEvent.TRIP_CANCELLED)

    async def _end(self, trip_id: UUID, event: ChatEvent) -> None:
        # The last message says why the chat closed. A trip with no chat stays without one.
        await self._chats.add_event(trip_id, event)
        await self._chats.close(trip_id)

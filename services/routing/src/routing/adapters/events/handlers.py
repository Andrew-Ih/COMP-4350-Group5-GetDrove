"""Handlers for the Trips events that change a trip's accepted pickups (#37, #160, #161).

Each event frees the trip's cached detour plans early (they're keyed by their exact points,
so that only saves memory) and then keeps the trip's pickup plan current: accepted riders
are added, riders who leave are removed, and the plan is frozen when the trip starts and
dropped when it is cancelled or completed.

The consumer records every event it handles in the same transaction, so an event arriving
twice is skipped. Handlers must not commit. One handler per event: the consumer refuses a
second one.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from events import EventEnvelope
from events.catalog import PaymentFailed
from events.catalog.trips import (
    RequestAccepted,
    RequestCancelled,
    RequestDeclined,
    TripCancelled,
    TripCompleted,
    TripStarted,
)
from events.consumer import StreamConsumer
from routing.adapters.persistence.locks import SQLAlchemyTripLock
from routing.adapters.persistence.repository import SQLAlchemyRouteRepository
from routing.adapters.persistence.stops import (
    SQLAlchemyAcceptedStopRepository,
    SQLAlchemyRemovedRequestRepository,
    SQLAlchemyStopPlanRepository,
    SQLAlchemyTripLifecycleRepository,
)
from routing.application.ports import AcceptedStop, DetourPlanCache, DrivingMatrix
from routing.application.stop_plans import StopPlans
from routing.domain.values import LatLng


def register_handlers(
    consumer: StreamConsumer, plans: DetourPlanCache, driving: DrivingMatrix
) -> None:
    def stop_plans(session: AsyncSession) -> StopPlans:
        return StopPlans(
            SQLAlchemyAcceptedStopRepository(session),
            SQLAlchemyStopPlanRepository(session),
            SQLAlchemyTripLifecycleRepository(session),
            SQLAlchemyRemovedRequestRepository(session),
            SQLAlchemyTripLock(session),
            SQLAlchemyRouteRepository(session),
            driving,
        )

    @consumer.on(RequestAccepted)
    async def request_accepted(event: EventEnvelope, session: AsyncSession) -> None:
        payload = event.payload_as(RequestAccepted)
        await plans.forget(payload.trip_id)
        if payload.pickup_lat is None or payload.pickup_lng is None:
            return  # published before coordinates were added: nothing to plan with
        await stop_plans(session).accepted(
            AcceptedStop(
                request_id=payload.request_id,
                trip_id=payload.trip_id,
                rider_id=payload.rider_id,
                point=LatLng(lat=payload.pickup_lat, lng=payload.pickup_lng),
                departure_at=payload.departure_at,
                direction=payload.direction,
            )
        )

    @consumer.on(RequestCancelled)
    async def request_cancelled(event: EventEnvelope, session: AsyncSession) -> None:
        payload = event.payload_as(RequestCancelled)
        await plans.forget(payload.trip_id)
        await stop_plans(session).left(payload.trip_id, payload.request_id)

    @consumer.on(RequestDeclined)
    async def request_declined(event: EventEnvelope, session: AsyncSession) -> None:
        payload = event.payload_as(RequestDeclined)
        await plans.forget(payload.trip_id)
        await stop_plans(session).left(payload.trip_id, payload.request_id)

    @consumer.on(TripStarted)
    async def trip_started(event: EventEnvelope, session: AsyncSession) -> None:
        await stop_plans(session).started(event.payload_as(TripStarted).trip_id)

    @consumer.on(TripCancelled)
    async def trip_cancelled(event: EventEnvelope, session: AsyncSession) -> None:
        payload = event.payload_as(TripCancelled)
        await plans.forget(payload.trip_id)
        await stop_plans(session).ended(payload.trip_id)

    @consumer.on(TripCompleted)
    async def trip_completed(event: EventEnvelope, session: AsyncSession) -> None:
        payload = event.payload_as(TripCompleted)
        await plans.forget(payload.trip_id)
        await stop_plans(session).ended(payload.trip_id)

    @consumer.on(PaymentFailed)
    async def payment_failed(event: EventEnvelope, session: AsyncSession) -> None:
        payload = event.payload_as(PaymentFailed)
        await plans.forget(payload.trip_id)
        await stop_plans(session).left(payload.trip_id, payload.request_id)

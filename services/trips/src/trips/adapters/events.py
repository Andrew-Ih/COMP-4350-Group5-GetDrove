"""Trip events persisted with the Trip transaction."""

from datetime import datetime
from uuid import UUID

from events.catalog import (
    DriverLateCancellation,
    PassengerOutcome,
    RequestAccepted,
    RequestCancelled,
    RequestDeclined,
    RequestExpired,
    RiderNoShow,
    RiderPickedUp,
    SeatRequested,
    TripCancelled,
    TripCompleted,
    TripPosted,
    TripStarted,
)
from events.outbox import OutboxPublisher
from trips.domain.entities import Trip
from trips.domain.seat_request import SeatRequest
from trips.domain.trip_execution import PassengerStatus, TripPassenger


class OutboxTripEvents:
    def __init__(self, publisher: OutboxPublisher) -> None:
        self.publisher = publisher

    async def trip_started(self, trip: Trip, passengers: list[TripPassenger]) -> None:
        if trip.started_at is None:
            raise ValueError("A started trip needs its start time")
        await self.publisher.publish(
            TripStarted(
                trip_id=trip.id,
                driver_id=trip.driver_id,
                started_at=trip.started_at,
                rider_ids=[p.rider_id for p in passengers],
            )
        )

    async def passenger_marked(self, trip: Trip, passenger: TripPassenger) -> None:
        if passenger.marked_at is None:
            raise ValueError("A marked passenger needs its marking time")
        if passenger.status is PassengerStatus.PICKED_UP:
            await self.publisher.publish(
                RiderPickedUp(
                    trip_id=trip.id,
                    driver_id=trip.driver_id,
                    request_id=passenger.request_id,
                    rider_id=passenger.rider_id,
                    picked_up_at=passenger.marked_at,
                )
            )
        else:
            await self.publisher.publish(
                RiderNoShow(
                    trip_id=trip.id,
                    driver_id=trip.driver_id,
                    request_id=passenger.request_id,
                    rider_id=passenger.rider_id,
                    departure_at=trip.departure_at,
                    marked_at=passenger.marked_at,
                )
            )

    async def request_expired(
        self, trip: Trip, request_id: UUID, rider_id: UUID, now: datetime
    ) -> None:
        await self.publisher.publish(
            RequestExpired(
                request_id=request_id,
                trip_id=trip.id,
                rider_id=rider_id,
                driver_id=trip.driver_id,
                reason="trip_started",
                expired_at=now,
            )
        )

    async def trip_completed(self, trip: Trip, passengers: list[TripPassenger]) -> None:
        if trip.completed_at is None:
            raise ValueError("A completed trip needs its completion time")
        await self.publisher.publish(
            TripCompleted(
                trip_id=trip.id,
                driver_id=trip.driver_id,
                departure_at=trip.departure_at,
                completed_at=trip.completed_at,
                direction=trip.direction.value,
                passengers=[
                    PassengerOutcome(
                        request_id=p.request_id,
                        rider_id=p.rider_id,
                        status="picked_up" if p.status is PassengerStatus.PICKED_UP else "no_show",
                    )
                    for p in passengers
                ],
            )
        )

    async def trip_posted(self, trip_id: UUID) -> None:
        await self.publisher.publish(TripPosted(trip_id=trip_id))

    async def trip_cancelled(self, trip: Trip, rider_ids: list[UUID]) -> None:
        await self.publisher.publish(
            TripCancelled(
                trip_id=trip.id,
                driver_id=trip.driver_id,
                series_id=trip.series_id,
                departure_at=trip.departure_at,
                rider_ids=rider_ids,
            )
        )

    async def driver_late_cancellation(self, trip: Trip, cancelled_at: datetime) -> None:
        await self.publisher.publish(
            DriverLateCancellation(
                trip_id=trip.id,
                driver_id=trip.driver_id,
                departure_at=trip.departure_at,
                cancelled_at=cancelled_at,
            )
        )

    async def seat_requested(self, request: SeatRequest, trip: Trip) -> None:
        await self.publisher.publish(
            SeatRequested(
                request_id=request.id,
                trip_id=request.trip_id,
                rider_id=request.rider_id,
                driver_id=trip.driver_id,
                departure_at=trip.departure_at,
            )
        )

    async def request_accepted(self, request: SeatRequest, trip: Trip) -> None:
        await self.publisher.publish(
            RequestAccepted(
                request_id=request.id,
                trip_id=request.trip_id,
                rider_id=request.rider_id,
                driver_id=trip.driver_id,
                departure_at=trip.departure_at,
                pickup_label=request.pickup.label,
                # So consumers know whether the label is the pickup (to campus) or the
                # drop-off (leaving campus, picked up on campus) (#352, #354).
                direction=trip.direction.value,
                pickup_lat=request.pickup.lat,
                pickup_lng=request.pickup.lng,
                amount_cents=request.cost.amount_cents,
                currency=request.cost.currency,
                auto_accepted=request.auto_accepted,
            )
        )

    async def request_declined(
        self, request: SeatRequest, trip: Trip, *, was_accepted: bool
    ) -> None:
        await self.publisher.publish(
            RequestDeclined(
                request_id=request.id,
                trip_id=request.trip_id,
                rider_id=request.rider_id,
                driver_id=trip.driver_id,
                was_accepted=was_accepted,
            )
        )

    async def request_cancelled(
        self, request: SeatRequest, trip: Trip, *, was_accepted: bool
    ) -> None:
        await self.publisher.publish(
            RequestCancelled(
                request_id=request.id,
                trip_id=request.trip_id,
                rider_id=request.rider_id,
                driver_id=trip.driver_id,
                was_accepted=was_accepted,
            )
        )

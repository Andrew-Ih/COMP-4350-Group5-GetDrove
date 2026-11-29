"""Trip execution persistence; roster writes require the trip row lock."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from trips.adapters.persistence.tables import seat_requests, trip_passengers, trips
from trips.domain.entities import Trip
from trips.domain.trip_execution import PassengerStatus, TripPassenger


class SQLAlchemyTripExecutionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def accepted(self, trip_id: UUID) -> list[TripPassenger]:
        rows = await self.session.execute(
            select(seat_requests)
            .where(seat_requests.c.trip_id == trip_id, seat_requests.c.status == "accepted")
            .order_by(seat_requests.c.pickup_order.nulls_last(), seat_requests.c.id)
        )
        return [
            TripPassenger(
                trip_id=trip_id,
                request_id=r.id,
                rider_id=r.rider_id,
                pickup_label=r.pickup_label,
                pickup_order=r.pickup_order,
            )
            for r in rows
        ]

    async def passengers(self, trip_id: UUID) -> list[TripPassenger]:
        rows = await self.session.execute(
            select(trip_passengers)
            .where(trip_passengers.c.trip_id == trip_id)
            .order_by(trip_passengers.c.pickup_order.nulls_last(), trip_passengers.c.request_id)
        )
        return [
            TripPassenger(
                trip_id=trip_id,
                request_id=r.request_id,
                rider_id=r.rider_id,
                pickup_label=r.pickup_label,
                pickup_order=r.pickup_order,
                status=PassengerStatus(r.status),
                marked_at=r.marked_at,
            )
            for r in rows
        ]

    async def save_trip(self, trip: Trip) -> None:
        await self.session.execute(
            update(trips)
            .where(trips.c.id == trip.id)
            .values(
                status=trip.status.value,
                started_at=trip.started_at,
                completed_at=trip.completed_at,
            )
        )

    async def add_passengers(self, passengers: list[TripPassenger]) -> None:
        if passengers:
            await self.session.execute(
                insert(trip_passengers),
                [
                    dict(
                        trip_id=p.trip_id,
                        request_id=p.request_id,
                        rider_id=p.rider_id,
                        pickup_label=p.pickup_label,
                        pickup_order=p.pickup_order,
                        status=p.status.value,
                        marked_at=p.marked_at,
                    )
                    for p in passengers
                ],
            )

    async def save_passenger(self, passenger: TripPassenger) -> None:
        await self.session.execute(
            update(trip_passengers)
            .where(
                trip_passengers.c.request_id == passenger.request_id,
                trip_passengers.c.trip_id == passenger.trip_id,
            )
            .values(status=passenger.status.value, marked_at=passenger.marked_at)
        )

    async def expire_pending(self, trip_id: UUID, now: datetime) -> list[tuple[UUID, UUID]]:
        result = await self.session.execute(
            update(seat_requests)
            .where(
                seat_requests.c.trip_id == trip_id,
                seat_requests.c.status == "pending",
            )
            .values(
                status="expired",
                pickup_order=None,
                decided_at=now,
            )
            .returning(seat_requests.c.id, seat_requests.c.rider_id)
        )
        return [(row.id, row.rider_id) for row in result]

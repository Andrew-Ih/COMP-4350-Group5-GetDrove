"""SQLAlchemy repositories for the accepted stops and the pickup plan (#160, #161)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from routing.adapters.persistence.tables import (
    accepted_stops,
    removed_requests,
    stop_sequences,
    trip_lifecycles,
)
from routing.application.ports import AcceptedStop, PlannedStop, StoredPlan, TripState
from routing.domain.values import LatLng


class SQLAlchemyAcceptedStopRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, stop: AcceptedStop) -> None:
        await self.session.execute(
            insert(accepted_stops)
            .values(
                request_id=stop.request_id,
                trip_id=stop.trip_id,
                rider_id=stop.rider_id,
                lat=stop.point.lat,
                lng=stop.point.lng,
                departure_at=stop.departure_at,
                direction=stop.direction,
            )
            .on_conflict_do_nothing(index_elements=[accepted_stops.c.request_id])
        )

    async def remove(self, request_id: UUID) -> None:
        await self.session.execute(
            delete(accepted_stops).where(accepted_stops.c.request_id == request_id)
        )

    async def list_for_trip(self, trip_id: UUID) -> list[AcceptedStop]:
        result = await self.session.execute(
            select(accepted_stops)
            .where(accepted_stops.c.trip_id == trip_id)
            .order_by(accepted_stops.c.created_at, accepted_stops.c.request_id)
        )
        return [
            AcceptedStop(
                request_id=row["request_id"],
                trip_id=row["trip_id"],
                rider_id=row["rider_id"],
                point=LatLng(lat=row["lat"], lng=row["lng"]),
                departure_at=row["departure_at"],
                direction=row["direction"],
            )
            for row in result.mappings()
        ]

    async def delete_for_trip(self, trip_id: UUID) -> None:
        await self.session.execute(
            delete(accepted_stops).where(accepted_stops.c.trip_id == trip_id)
        )


class SQLAlchemyStopPlanRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, trip_id: UUID) -> StoredPlan | None:
        result = await self.session.execute(
            select(stop_sequences).where(stop_sequences.c.trip_id == trip_id)
        )
        row = result.mappings().one_or_none()
        if row is None:
            return None
        return StoredPlan(
            trip_id=row["trip_id"],
            version=row["version"],
            stops=tuple(
                PlannedStop(
                    request_id=UUID(item["requestId"]),
                    rider_id=UUID(item["riderId"]),
                    lat=item["lat"],
                    lng=item["lng"],
                    pickup_at=datetime.fromisoformat(item["pickupAt"]),
                )
                for item in row["stops"]
            ),
            duration_seconds=row["duration_s"],
            departure_at=row["departure_at"],
            arrival_at=row["arrival_at"],
            computed_at=row["updated_at"],
            frozen=row["frozen"],
        )

    async def save(self, plan: StoredPlan) -> None:
        values = {
            "version": plan.version,
            "stops": [
                {
                    "requestId": str(stop.request_id),
                    "riderId": str(stop.rider_id),
                    "lat": stop.lat,
                    "lng": stop.lng,
                    "pickupAt": stop.pickup_at.isoformat(),
                }
                for stop in plan.stops
            ],
            "duration_s": plan.duration_seconds,
            "departure_at": plan.departure_at,
            "arrival_at": plan.arrival_at,
            "updated_at": plan.computed_at,
        }
        statement = insert(stop_sequences).values(trip_id=plan.trip_id, **values)
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[stop_sequences.c.trip_id],
                set_=values,
                where=stop_sequences.c.frozen.is_(False),  # a frozen plan never changes
            )
        )

    async def freeze(self, trip_id: UUID) -> None:
        await self.session.execute(
            update(stop_sequences).where(stop_sequences.c.trip_id == trip_id).values(frozen=True)
        )

    async def delete(self, trip_id: UUID) -> None:
        await self.session.execute(
            delete(stop_sequences).where(stop_sequences.c.trip_id == trip_id)
        )


class SQLAlchemyTripLifecycleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, trip_id: UUID) -> TripState | None:
        state = await self.session.scalar(
            select(trip_lifecycles.c.state).where(trip_lifecycles.c.trip_id == trip_id)
        )
        if state is None:
            return None
        return "ended" if state == "ended" else "started"

    async def mark(self, trip_id: UUID, state: TripState) -> None:
        statement = insert(trip_lifecycles).values(trip_id=trip_id, state=state)
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[trip_lifecycles.c.trip_id],
                set_={
                    # An ended trip stays ended.
                    "state": case(
                        (trip_lifecycles.c.state == "ended", "ended"),
                        else_=statement.excluded.state,
                    ),
                    "updated_at": func.now(),
                },
            )
        )


class SQLAlchemyRemovedRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, request_id: UUID, trip_id: UUID) -> None:
        await self.session.execute(
            insert(removed_requests)
            .values(request_id=request_id, trip_id=trip_id)
            .on_conflict_do_nothing(index_elements=[removed_requests.c.request_id])
        )

    async def contains(self, request_id: UUID) -> bool:
        found = await self.session.scalar(
            select(removed_requests.c.request_id).where(removed_requests.c.request_id == request_id)
        )
        return found is not None

    async def delete_for_trip(self, trip_id: UUID) -> None:
        await self.session.execute(
            delete(removed_requests).where(removed_requests.c.trip_id == trip_id)
        )

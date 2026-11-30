"""Keep a trip's pickup plan current until it starts, then freeze it (#160, #161).

The plan is always worked out again from every accepted stop, never patched, so the same
events in a different order end in the same plan.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from routing.application.ports import (
    AcceptedStop,
    AcceptedStopRepository,
    DrivingMatrix,
    PlannedStop,
    RouteRepository,
    StopPlanRepository,
    StoredPlan,
)
from routing.domain.stop_plan import plan_stops


def _now() -> datetime:
    return datetime.now(UTC)


class StopPlans:
    def __init__(
        self,
        stops: AcceptedStopRepository,
        plans: StopPlanRepository,
        routes: RouteRepository,
        driving: DrivingMatrix,
        clock: Callable[[], datetime] = _now,
    ) -> None:
        self.stops = stops
        self.plans = plans
        self.routes = routes
        self.driving = driving
        self.clock = clock

    async def accepted(self, stop: AcceptedStop) -> None:
        """A rider was accepted: add their pickup and plan again."""
        if await self._frozen(stop.trip_id):
            return
        await self.stops.add(stop)
        await self.recompute(stop.trip_id)

    async def left(self, trip_id: UUID, request_id: UUID) -> None:
        """A rider cancelled, was declined or failed to pay: take their pickup out."""
        if await self._frozen(trip_id):
            return
        await self.stops.remove(request_id)
        await self.recompute(trip_id)

    async def started(self, trip_id: UUID) -> None:
        await self.plans.freeze(trip_id)

    async def ended(self, trip_id: UUID) -> None:
        """The trip was cancelled or completed: forget its stops and plan."""
        await self.stops.delete_for_trip(trip_id)
        await self.plans.delete(trip_id)

    async def recompute(self, trip_id: UUID) -> None:
        current = await self.plans.get(trip_id)
        if current is not None and current.frozen:
            return

        stops = await self.stops.list_for_trip(trip_id)
        if not stops:
            await self.plans.delete(trip_id)
            return

        ends = await self.routes.route_ends(trip_id)
        if ends is None:
            return  # no route stored for this trip, so nothing to plan on
        start, end = ends

        # Raises RoutingEngineUnavailableError if OSRM is down: the event is retried.
        durations = await self.driving.durations([start, *(s.point for s in stops), end])
        plan = plan_stops(durations, len(stops))

        departure = stops[0].departure_at
        planned = tuple(
            PlannedStop(
                request_id=stops[index].request_id,
                rider_id=stops[index].rider_id,
                lat=stops[index].point.lat,
                lng=stops[index].point.lng,
                pickup_at=departure + timedelta(seconds=offset),
            )
            for index, offset in zip(plan.order, plan.offsets_seconds, strict=True)
        )
        # Going to campus the trip ends at campus; leaving it, the last drop-off is the end
        # as far as riders are concerned (the route goes on to the driver's home).
        if stops[0].direction == "from_campus":
            arrival = planned[-1].pickup_at
        else:
            arrival = departure + timedelta(seconds=plan.total_seconds)

        await self.plans.save(
            StoredPlan(
                trip_id=trip_id,
                version=(current.version if current else 0) + 1,
                stops=planned,
                duration_seconds=plan.total_seconds,
                departure_at=departure,
                arrival_at=arrival,
                computed_at=self.clock(),
                frozen=False,
            )
        )

    async def _frozen(self, trip_id: UUID) -> bool:
        current = await self.plans.get(trip_id)
        return current is not None and current.frozen

"""Keep a trip's pickup plan current until it starts, then freeze it (#160, #161).

The plan is always worked out again from every accepted stop, never patched, so the same
events in a different order end in the same plan. Whether the trip has started or ended is
kept apart from the plan: a delayed or repeated event can arrive before the plan exists, or
after the trip is over, and must not change anything then. Requests that left are remembered
too, so a late or retried accept can't bring the rider back.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

from routing.application.ports import (
    AcceptedStop,
    AcceptedStopRepository,
    DrivingMatrix,
    PlannedStop,
    RemovedRequestRepository,
    RouteRepository,
    StopPlanRepository,
    StoredPlan,
    TripLifecycleRepository,
    TripLock,
)
from routing.domain.stop_plan import plan_stops


def _now() -> datetime:
    return datetime.now(UTC)


class StopPlans:
    def __init__(
        self,
        stops: AcceptedStopRepository,
        plans: StopPlanRepository,
        lifecycle: TripLifecycleRepository,
        removed: RemovedRequestRepository,
        lock: TripLock,
        routes: RouteRepository,
        driving: DrivingMatrix,
        clock: Callable[[], datetime] = _now,
    ) -> None:
        self.stops = stops
        self.plans = plans
        self.lifecycle = lifecycle
        self.removed = removed
        self.lock = lock
        self.routes = routes
        self.driving = driving
        self.clock = clock

    async def accepted(self, stop: AcceptedStop) -> None:
        """A rider was accepted: add their pickup and plan again."""
        await self.lock.acquire(stop.trip_id)
        if await self._closed(stop.trip_id) or await self.removed.contains(stop.request_id):
            return  # the trip is over, or this rider already left: a late accept is stale
        await self.stops.add(stop)
        await self.recompute(stop.trip_id)

    async def left(self, trip_id: UUID, request_id: UUID) -> None:
        """A rider cancelled, was declined or failed to pay: take their pickup out."""
        await self.lock.acquire(trip_id)
        if await self._closed(trip_id):
            return
        # Remembered even if the accept hasn't been seen, so it can't add them afterwards.
        await self.removed.add(request_id, trip_id)
        await self.stops.remove(request_id)
        await self.recompute(trip_id)

    async def started(self, trip_id: UUID) -> None:
        """Fix the plan. Remembered even if there is no plan yet."""
        await self.lock.acquire(trip_id)
        await self.lifecycle.mark(trip_id, "started")
        await self.plans.freeze(trip_id)

    async def ended(self, trip_id: UUID) -> None:
        """The trip was cancelled or completed: forget its stops and plan."""
        await self.lock.acquire(trip_id)
        await self.lifecycle.mark(trip_id, "ended")
        await self.stops.delete_for_trip(trip_id)
        await self.removed.delete_for_trip(trip_id)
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

    async def _closed(self, trip_id: UUID) -> bool:
        """Started or ended: the roster no longer changes."""
        return await self.lifecycle.get(trip_id) is not None

"""Interfaces used by Routing application use cases."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from routing.domain.entities import Route
from routing.domain.places import Area, Place
from routing.domain.values import Corridor, CorridorHit, LatLng, RouteSample, Walk


@dataclass(frozen=True)
class DrivingRoute:
    """What the routing engine returns for a drive between two points."""

    path: tuple[LatLng, ...]
    distance_meters: int
    duration_seconds: int


class RoutingEngine(Protocol):
    async def driving_route(self, origin: LatLng, destination: LatLng) -> DrivingRoute:
        """Raise NoRouteError if there's no road route, RoutingEngineUnavailableError if the
        engine is down or too slow."""
        ...

    async def road_name(self, point: LatLng) -> str | None:
        """The name of the drivable road nearest the point, for pickup labels. None if it
        has no name or the engine can't say: a label is never worth failing a request."""
        ...


class DrivingMatrix(Protocol):
    async def durations(self, points: Sequence[LatLng]) -> list[list[float]]:
        """Drive time in seconds from every point to every other, as a square matrix in
        the same order as ``points``: ``result[i][j]`` is point i to point j. Raise
        RoutingEngineUnavailableError if the engine is down or too slow, or if any pair
        has no route: a detour computed from a guess would be a wrong number."""
        ...

    async def durations_around(
        self, point: LatLng, others: Sequence[LatLng]
    ) -> tuple[list[float], list[float]]:
        """Drive time from ``point`` to each of ``others``, then from each of ``others`` to
        ``point``. Raise RoutingEngineUnavailableError as ``durations`` does."""
        ...


class DetourPlanCache(Protocol):
    """The duration matrix of a trip's start, accepted pickups and end (#37), by the exact
    points it was worked out for. A cache never fails a quote: errors are a miss."""

    async def get(self, trip_id: UUID, key: str) -> list[list[float]] | None: ...

    async def put(self, trip_id: UUID, key: str, matrix: list[list[float]]) -> None: ...

    async def forget(self, trip_id: UUID) -> None:
        """Drop every plan of the trip."""
        ...


class WalkingEngine(Protocol):
    async def walks(self, origin: LatLng, destinations: Sequence[LatLng]) -> list[Walk | None]:
        """The walk from ``origin`` to each destination, in the same order; None where
        there's no walking route. Raise RoutingEngineUnavailableError if the engine is down
        or too slow."""
        ...


@dataclass(frozen=True)
class WalkingRoute:
    """What the routing engine returns for a walk between two points (#471)."""

    path: tuple[LatLng, ...]
    distance_meters: int
    duration_seconds: int


class WalkingRouter(Protocol):
    async def walking_route(self, origin: LatLng, destination: LatLng) -> WalkingRoute:
        """The walk along streets and paths. Raise NoWalkingRouteError if there's none,
        RoutingEngineUnavailableError if the engine is down or too slow."""
        ...


class RouteRepository(Protocol):
    async def save(self, route: Route, samples: Sequence[RouteSample]) -> None:
        """Store the route and its samples, replacing the trip's existing ones if it has
        any."""
        ...

    async def get(self, trip_id: UUID) -> Route | None:
        """The trip's route, or None if it has none."""
        ...

    async def has_route(self, trip_id: UUID) -> bool:
        """Whether the trip has a stored route (cheaper than ``get``)."""
        ...

    async def samples_in_corridor(
        self, rider: LatLng, trip_ids: Sequence[UUID], corridor: Corridor
    ) -> list[CorridorHit]:
        """Samples of these trips' routes within the corridor's radius of the rider, in a
        straight line: a quick first pass before checking walking times (#26). Ordered by
        trip, then nearest first. Trips with no sample in the corridor are left out."""
        ...

    async def route_ends(self, trip_id: UUID) -> tuple[LatLng, LatLng] | None:
        """The first and last points of the trip's route, or None if it has none. Cheaper
        than ``get``: the rest of the path isn't read."""
        ...


class PlaceFinder(Protocol):
    """Looks up what someone typed (#257, ADR 0027)."""

    async def find(self, query: str, area: Area, limit: int) -> list[Place]:
        """Best matches inside ``area`` first, at most ``limit``; an empty list when nothing
        matches. Raise GeocodingUnavailableError if the lookup is down, slow or busy."""
        ...


@dataclass(frozen=True)
class AcceptedStop:
    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    point: LatLng
    departure_at: datetime
    direction: str | None = None  # "to_campus" or "from_campus"; None for older events


@dataclass(frozen=True)
class PlannedStop:
    request_id: UUID
    rider_id: UUID
    lat: float
    lng: float
    pickup_at: datetime


@dataclass(frozen=True)
class StoredPlan:
    trip_id: UUID
    version: int
    stops: tuple[PlannedStop, ...]
    duration_seconds: int
    departure_at: datetime
    arrival_at: datetime
    computed_at: datetime
    frozen: bool


class AcceptedStopRepository(Protocol):
    async def add(self, stop: AcceptedStop) -> None:
        """Store the stop. Doing it again for the same request changes nothing."""
        ...

    async def remove(self, request_id: UUID) -> None:
        """Forget the request's stop. Safe to repeat."""
        ...

    async def list_for_trip(self, trip_id: UUID) -> list[AcceptedStop]:
        """The trip's stops, oldest first."""
        ...

    async def delete_for_trip(self, trip_id: UUID) -> None: ...


class StopPlanRepository(Protocol):
    async def get(self, trip_id: UUID) -> StoredPlan | None: ...

    async def save(self, plan: StoredPlan) -> None:
        """Insert the plan, or replace the trip's plan unless it is frozen."""
        ...

    async def freeze(self, trip_id: UUID) -> None:
        """Mark the plan frozen. Safe to repeat, and fine if there's no plan."""
        ...

    async def delete(self, trip_id: UUID) -> None: ...


type TripState = Literal["started", "ended"]


class TripLifecycleRepository(Protocol):
    async def get(self, trip_id: UUID) -> TripState | None:
        """The trip's state, or None if no trip event has been seen for it."""
        ...

    async def mark(self, trip_id: UUID, state: TripState) -> None:
        """Record the state. ``ended`` is final: a trip that has ended never goes back to
        ``started``. Safe to repeat."""
        ...


class TripLock(Protocol):
    async def acquire(self, trip_id: UUID) -> None:
        """Wait until no other transaction is changing this trip's pickup plan, then hold the
        lock until the current transaction ends. Safe to ask for twice in one transaction."""
        ...


class RemovedRequestRepository(Protocol):
    async def add(self, request_id: UUID, trip_id: UUID) -> None:
        """Remember that the request left the trip. Safe to repeat."""
        ...

    async def contains(self, request_id: UUID) -> bool: ...

    async def delete_for_trip(self, trip_id: UUID) -> None: ...

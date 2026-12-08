"""HTTP adapters for OSRM, the routing engine (ADR 0008, infra/osrm/README.md).

Two instances: car (driving routes, road names) and foot (walking times and routes).
OSRM's API: https://project-osrm.org/docs/v5.24.0/api/
"""

import asyncio
from collections import OrderedDict
from collections.abc import Sequence
from itertools import batched
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from routing.application.ports import DrivingRoute, WalkingRoute
from routing.domain.errors import NoRouteError, NoWalkingRouteError, RoutingEngineUnavailableError
from routing.domain.values import LatLng, Walk

# OSRM answers these (with HTTP 400) when the points are valid but can't be driven between:
# NoRoute when nothing connects them, NoSegment when a point can't be matched to a road.
NO_ROUTE_CODES = {"NoRoute", "NoSegment"}

# How far OSRM may move a point to reach a road. Without a limit it moves any point to the
# nearest road on the map, however far: a place in Toronto became the edge of Winnipeg.
# Beyond this, OSRM answers NoSegment.
MAX_SNAP_METERS = 500

# Routes are stored in PostgreSQL INTEGER columns.
MAX_INT = 2**31 - 1

# osrm-routed accepts at most 100 coordinates in a table request by default (--max-table-size),
# and one of them is the rider.
MAX_TABLE_DESTINATIONS = 99

# Candidate roads for a pickup label: the nearest are often unnamed service roads or parking
# lot aisles, so look a little further, but not so far that the name misleads the rider.
ROAD_NAME_CANDIDATES = 20
MAX_ROAD_NAME_METERS = 150


class RoadNameCache:
    """Road names OSRM already gave, by point (#192).

    Search names the pickup on every matching trip, and those points are a trip's fixed
    route samples, so the same points are asked about over and over. The map only changes
    when OSRM is rebuilt, which restarts this service too. Only real answers are kept
    (including "no named road nearby"), never failures, so a point is asked again once OSRM
    is back. When full, the least recently used point is dropped.
    """

    def __init__(self, max_points: int) -> None:
        self.max_points = max_points
        self._names: OrderedDict[LatLng, str | None] = OrderedDict()

    def get(self, point: LatLng) -> tuple[bool, str | None]:
        """Whether this point is known, and its road name if so."""
        if point not in self._names:
            return False, None
        self._names.move_to_end(point)
        return True, self._names[point]

    def put(self, point: LatLng, name: str | None) -> None:
        self._names[point] = name
        self._names.move_to_end(point)
        if len(self._names) > self.max_points:
            self._names.popitem(last=False)


def _coordinate(point: LatLng) -> str:
    # OSRM takes coordinates as longitude,latitude.
    return f"{point.lng},{point.lat}"


async def _route(
    client: httpx.AsyncClient, profile: str, origin: LatLng, destination: LatLng
) -> "_Route | None":
    """OSRM's best route between two points, or None if there's none. Raise
    RoutingEngineUnavailableError if OSRM is down, too slow or answers nonsense."""
    coordinates = f"{_coordinate(origin)};{_coordinate(destination)}"
    try:
        response = await client.get(
            f"/route/v1/{profile}/{coordinates}",
            params={
                "overview": "full",
                "geometries": "geojson",
                "radiuses": f"{MAX_SNAP_METERS};{MAX_SNAP_METERS}",
            },
        )
        # OSRM's error responses are JSON too, with the reason in `code`.
        data = _RouteResponse.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        raise RoutingEngineUnavailableError() from exc

    if data.code in NO_ROUTE_CODES:
        return None

    if response.status_code != 200 or data.code != "Ok" or not data.routes:
        raise RoutingEngineUnavailableError()

    return data.routes[0]


def _path(route: "_Route") -> tuple[LatLng, ...]:
    return tuple(LatLng(lat=lat, lng=lng) for lng, lat in route.geometry.coordinates)


class _Geometry(BaseModel):
    type: Literal["LineString"]
    coordinates: list[tuple[float, float]] = Field(min_length=2)  # [lng, lat] pairs


class _Route(BaseModel):
    distance: float = Field(ge=0, le=MAX_INT)  # meters
    duration: float = Field(ge=0, le=MAX_INT)  # seconds
    geometry: _Geometry


class _RouteResponse(BaseModel):
    code: str
    routes: list[_Route] = []


class _Waypoint(BaseModel):
    name: str = ""
    distance: float = 0  # meters from the point asked about


class _NearestResponse(BaseModel):
    code: str
    waypoints: list[_Waypoint] = []


class _TableResponse(BaseModel):
    code: str
    # One row per source (just the rider); None where there's no route.
    durations: list[list[float | None]] = []
    distances: list[list[float | None]] = []


class OSRMRoutingEngine:
    """The car profile.

    ``detour_timeout_seconds`` is how long ``durations`` waits for OSRM (#36). Detours fail
    fast, so it is shorter than the client's own timeout; without it the client's is used.
    ``road_names``, if given, remembers road names between requests (#192).
    """

    def __init__(
        self,
        client: httpx.AsyncClient,
        detour_timeout_seconds: float | None = None,
        road_names: RoadNameCache | None = None,
    ) -> None:
        self.client = client
        self.detour_timeout_seconds = detour_timeout_seconds
        self.road_names = road_names

    async def road_name(self, point: LatLng) -> str | None:
        if self.road_names is not None:
            known, name = self.road_names.get(point)
            if known:
                return name
        try:
            response = await self.client.get(
                f"/nearest/v1/driving/{_coordinate(point)}",
                params={"number": ROAD_NAME_CANDIDATES},
            )
            data = _NearestResponse.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError):
            return None

        if response.status_code != 200 or data.code != "Ok":
            return None
        # Nearest first: the closest road that has a name, if it's close enough.
        name = next(
            (
                waypoint.name
                for waypoint in data.waypoints
                if waypoint.name and waypoint.distance <= MAX_ROAD_NAME_METERS
            ),
            None,
        )
        if self.road_names is not None:
            self.road_names.put(point, name)
        return name

    async def driving_route(self, origin: LatLng, destination: LatLng) -> DrivingRoute:
        route = await _route(self.client, "driving", origin, destination)
        if route is None:
            raise NoRouteError()
        return DrivingRoute(
            path=_path(route),
            distance_meters=round(route.distance),
            duration_seconds=round(route.duration),
        )

    async def durations(self, points: Sequence[LatLng]) -> list[list[float]]:
        if not points:
            return []
        return await self._table(points, {}, rows=len(points), columns=len(points))

    async def durations_around(
        self, point: LatLng, others: Sequence[LatLng]
    ) -> tuple[list[float], list[float]]:
        if not others:
            return [], []
        points = [point, *others]
        indexes = ";".join(str(i) for i in range(1, len(points)))
        # Two small requests, sent together: the point's row, then its column.
        row, column = await asyncio.gather(
            self._table(
                points, {"sources": "0", "destinations": indexes}, rows=1, columns=len(others)
            ),
            self._table(
                points, {"sources": indexes, "destinations": "0"}, rows=len(others), columns=1
            ),
        )
        return row[0], [seconds for [seconds] in column]

    async def _table(
        self, points: Sequence[LatLng], selection: dict[str, str], *, rows: int, columns: int
    ) -> list[list[float]]:
        coordinates = ";".join(_coordinate(point) for point in points)
        try:
            response = await self.client.get(
                f"/table/v1/driving/{coordinates}",
                params={
                    "annotations": "duration",
                    "radiuses": ";".join([str(MAX_SNAP_METERS)] * len(points)),
                    **selection,
                },
                # None would mean no timeout at all in httpx, so fall back to the client's.
                timeout=(
                    httpx.USE_CLIENT_DEFAULT
                    if self.detour_timeout_seconds is None
                    else self.detour_timeout_seconds
                ),
            )
            data = _TableResponse.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as exc:
            raise RoutingEngineUnavailableError() from exc

        if (
            response.status_code != 200
            or data.code != "Ok"
            or len(data.durations) != rows
            or any(len(row) != columns for row in data.durations)
        ):
            raise RoutingEngineUnavailableError()

        # A pair with no route comes back as null. A detour worked out from a guess would be
        # a wrong number, so fail instead (the contract's 503).
        if any(seconds is None for row in data.durations for seconds in row):
            raise RoutingEngineUnavailableError()

        return [[seconds for seconds in row if seconds is not None] for row in data.durations]


class OSRMWalkingEngine:
    """The foot profile: walking times from a rider to many points, with OSRM's table service
    (https://project-osrm.org/docs/v5.24.0/api/#table-service), and the walk itself for the
    map (#471)."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def walking_route(self, origin: LatLng, destination: LatLng) -> WalkingRoute:
        # OSRM serves every profile under the same name in the URL; the instance decides.
        route = await _route(self.client, "foot", origin, destination)
        if route is None:
            raise NoWalkingRouteError()
        return WalkingRoute(
            path=_path(route),
            distance_meters=round(route.distance),
            duration_seconds=round(route.duration),
        )

    async def walks(self, origin: LatLng, destinations: Sequence[LatLng]) -> list[Walk | None]:
        # The chunks are independent, so ask for them all at once: search time stays about
        # one request however many trips match. gather keeps them in order. The last chunk
        # is shorter, so not strict.
        chunks = batched(destinations, MAX_TABLE_DESTINATIONS, strict=False)
        results = await asyncio.gather(*(self._walks(origin, chunk) for chunk in chunks))
        return [walk for chunk in results for walk in chunk]

    async def _walks(self, origin: LatLng, destinations: Sequence[LatLng]) -> list[Walk | None]:
        coordinates = ";".join(_coordinate(point) for point in (origin, *destinations))
        try:
            response = await self.client.get(
                f"/table/v1/foot/{coordinates}",
                params={"sources": "0", "annotations": "duration,distance"},
            )
            data = _TableResponse.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError) as exc:
            raise RoutingEngineUnavailableError() from exc

        # The rider's row: the rider to itself, then each destination in order.
        expected = len(destinations) + 1
        if (
            response.status_code != 200
            or data.code != "Ok"
            or len(data.durations) != 1
            or len(data.distances) != 1
            or len(data.durations[0]) != expected
            or len(data.distances[0]) != expected
        ):
            raise RoutingEngineUnavailableError()

        return [
            Walk(seconds=round(seconds), meters=round(meters))
            if seconds is not None and meters is not None
            else None
            for seconds, meters in zip(data.durations[0][1:], data.distances[0][1:], strict=True)
        ]

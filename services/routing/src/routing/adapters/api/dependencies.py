"""Dependencies for Routing API handlers."""

from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from routing.adapters.osrm import OSRMRoutingEngine, OSRMWalkingEngine
from routing.adapters.persistence.repository import SQLAlchemyRouteRepository
from routing.adapters.persistence.stops import SQLAlchemyStopPlanRepository
from routing.application.compute_route import ComputeRoute
from routing.application.detour import Detour, DetourCost
from routing.application.find_places import FindPlaces
from routing.application.get_pickup_plan import GetPickupPlan
from routing.application.get_route import GetRoute
from routing.application.get_walk import GetWalk
from routing.application.match_rider import MatchRider
from routing.application.ports import DetourPlanCache, StoredPlan
from routing.application.suggest_pickups import SuggestPickups
from routing.domain.entities import Route
from routing.domain.values import Corridor, Direction, LatLng, PickupCandidate, RiderMatch


class ComputeRouteCommand:
    """Runs route computation within a database transaction."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        engine: OSRMRoutingEngine,
    ) -> None:
        self.session_factory = session_factory
        self.engine = engine

    async def execute(
        self,
        *,
        trip_id: UUID,
        origin: LatLng,
        destination: LatLng,
        driver_id: UUID | None,
        direction: Direction | None,
    ) -> Route:
        async with self.session_factory() as session:
            use_case = ComputeRoute(self.engine, SQLAlchemyRouteRepository(session))

            async with session.begin():
                return await use_case.execute(
                    trip_id=trip_id,
                    origin=origin,
                    destination=destination,
                    driver_id=driver_id,
                    direction=direction,
                )


def get_compute_route(request: Request) -> ComputeRouteCommand:
    return ComputeRouteCommand(
        session_factory=request.app.state.session_factory,
        engine=OSRMRoutingEngine(request.app.state.osrm_car_client),
    )


ComputeRouteService = Annotated[ComputeRouteCommand, Depends(get_compute_route)]


class GetRouteQuery:
    """Reads a trip's route in its own database session."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def execute(self, trip_id: UUID, viewer_id: UUID) -> Route:
        async with self.session_factory() as session:
            return await GetRoute(SQLAlchemyRouteRepository(session)).execute(trip_id, viewer_id)


def get_get_route(request: Request) -> GetRouteQuery:
    return GetRouteQuery(session_factory=request.app.state.session_factory)


GetRouteService = Annotated[GetRouteQuery, Depends(get_get_route)]


class MatchRiderQuery:
    """Finds the trips a rider can walk to, reading routes in its own database session."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        walking: OSRMWalkingEngine,
        driving: OSRMRoutingEngine,
        corridor: Corridor,
        max_walk_seconds: int,
    ) -> None:
        self.session_factory = session_factory
        self.walking = walking
        self.driving = driving
        self.corridor = corridor
        self.max_walk_seconds = max_walk_seconds

    async def execute(self, rider: LatLng, trip_ids: Sequence[UUID]) -> list[RiderMatch]:
        async with self.session_factory() as session:
            use_case = MatchRider(
                SQLAlchemyRouteRepository(session),
                self.walking,
                self.driving,
                self.corridor,
                self.max_walk_seconds,
            )
            return await use_case.execute(rider, trip_ids)


def get_match_rider(request: Request) -> MatchRiderQuery:
    state = request.app.state
    return MatchRiderQuery(
        session_factory=state.session_factory,
        walking=OSRMWalkingEngine(state.osrm_foot_client),
        driving=OSRMRoutingEngine(state.osrm_car_client, road_names=state.road_names),
        corridor=state.corridor,
        max_walk_seconds=state.max_walk_seconds,
    )


MatchRiderService = Annotated[MatchRiderQuery, Depends(get_match_rider)]


class SuggestPickupsQuery:
    """Finds a rider's pickup points on one trip, reading its route in its own session."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        walking: OSRMWalkingEngine,
        driving: OSRMRoutingEngine,
        corridor: Corridor,
        max_walk_seconds: int,
    ) -> None:
        self.session_factory = session_factory
        self.walking = walking
        self.driving = driving
        self.corridor = corridor
        self.max_walk_seconds = max_walk_seconds

    async def execute(
        self, *, trip_id: UUID, rider: LatLng, limit: int, exclude: Sequence[str]
    ) -> list[PickupCandidate]:
        async with self.session_factory() as session:
            use_case = SuggestPickups(
                SQLAlchemyRouteRepository(session),
                self.walking,
                self.driving,
                self.corridor,
                self.max_walk_seconds,
            )
            return await use_case.execute(trip_id, rider, limit, exclude)


def get_suggest_pickups(request: Request) -> SuggestPickupsQuery:
    state = request.app.state
    return SuggestPickupsQuery(
        session_factory=state.session_factory,
        walking=OSRMWalkingEngine(state.osrm_foot_client),
        driving=OSRMRoutingEngine(state.osrm_car_client, road_names=state.road_names),
        corridor=state.corridor,
        max_walk_seconds=state.max_walk_seconds,
    )


SuggestPickupsService = Annotated[SuggestPickupsQuery, Depends(get_suggest_pickups)]


class DetourQuery:
    """Works out a new pickup's detour, reading the route in its own database session."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        driving: OSRMRoutingEngine,
        plans: DetourPlanCache,
    ) -> None:
        self.session_factory = session_factory
        self.driving = driving
        self.plans = plans

    async def execute(
        self, *, trip_id: UUID, accepted_pickups: Sequence[LatLng], new_pickup: LatLng
    ) -> Detour:
        async with self.session_factory() as session:
            use_case = DetourCost(SQLAlchemyRouteRepository(session), self.driving, self.plans)
            return await use_case.execute(trip_id, accepted_pickups, new_pickup)


def get_detour(request: Request) -> DetourQuery:
    state = request.app.state
    return DetourQuery(
        session_factory=state.session_factory,
        driving=OSRMRoutingEngine(
            state.osrm_car_client, detour_timeout_seconds=state.detour_timeout_seconds
        ),
        plans=state.detour_plans,
    )


DetourService = Annotated[DetourQuery, Depends(get_detour)]


def get_find_places(request: Request) -> FindPlaces:
    return FindPlaces(request.app.state.place_finder)


FindPlacesService = Annotated[FindPlaces, Depends(get_find_places)]


def get_walk(request: Request) -> GetWalk:
    return GetWalk(OSRMWalkingEngine(request.app.state.osrm_foot_client))


WalkService = Annotated[GetWalk, Depends(get_walk)]


class PickupPlanQuery:
    """Reads a trip's pickup plan in its own database session."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def execute(self, trip_id: UUID) -> StoredPlan:
        async with self.session_factory() as session:
            return await GetPickupPlan(SQLAlchemyStopPlanRepository(session)).execute(trip_id)


def get_pickup_plan(request: Request) -> PickupPlanQuery:
    return PickupPlanQuery(session_factory=request.app.state.session_factory)


PickupPlanService = Annotated[PickupPlanQuery, Depends(get_pickup_plan)]

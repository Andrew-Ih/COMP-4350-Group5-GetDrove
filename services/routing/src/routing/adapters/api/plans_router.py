"""Routing API, Sprint 3: the pickup plan (#160) and the walking route (#471)."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter

from common_security.dependencies import AuthenticatedUser
from routing.adapters.api.dependencies import PickupPlanService, WalkService
from routing.adapters.api.schemas import (
    LineString,
    PickupPlan,
    PlannedStop,
    Problem,
    WalkRequest,
    WalkResponse,
)
from routing.domain.values import LatLng

plans_router = APIRouter(prefix="/internal", tags=["internal"])
walk_router = APIRouter(tags=["places"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


@plans_router.get(
    "/trips/{trip_id}/pickup-plan",
    summary="A trip's pickup plan",
    description="Called by Trips for the trip day (#156): the accepted riders in order, with "
    "planned times from OSRM durations. Routing keeps it up to date from Trips' events and "
    "fixes it on `TripStarted` (#161). Trips shows null times if this fails.",
    responses={
        404: _problem("No route or plan for this trip", "trip_not_found"),
        503: _problem("The plan can't be worked out right now", "routing_engine_unavailable"),
    },
)
async def pickup_plan(trip_id: UUID, service: PickupPlanService) -> PickupPlan:
    plan = await service.execute(trip_id)
    return PickupPlan(
        trip_id=plan.trip_id,
        stops=[
            PlannedStop(request_id=stop.request_id, order=order, planned_at=stop.pickup_at)
            for order, stop in enumerate(plan.stops, start=1)
        ],
        planned_arrival_at=plan.arrival_at,
        fixed=plan.frozen,
        computed_at=plan.computed_at,
    )


@walk_router.post(
    "/walk",
    summary="The walking route to a pickup point",
    description="For drawing the walk from the rider to their pickup along streets and paths "
    "(#471), instead of a straight line. A POST so the rider's location is never in a URL; "
    "it isn't stored or logged. The frontend falls back to a straight line on an error.",
    responses={
        401: _problem("Missing or invalid access token", "unauthorized"),
        422: _problem("Invalid input, or the points are more than 3 km apart", "invalid_input"),
        503: _problem(
            "The walking route can't be worked out right now", "routing_engine_unavailable"
        ),
    },
)
async def walk(body: WalkRequest, user: AuthenticatedUser, service: WalkService) -> WalkResponse:
    route = await service.execute(
        LatLng(lat=body.origin.lat, lng=body.origin.lng),
        LatLng(lat=body.destination.lat, lng=body.destination.lng),
    )
    return WalkResponse(
        geometry=LineString(coordinates=[(point.lng, point.lat) for point in route.path]),
        distance_meters=route.distance_meters,
        duration_seconds=route.duration_seconds,
    )

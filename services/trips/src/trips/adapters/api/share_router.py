"""Trips API, Sprint 3: sharing a trip with someone outside the app (#79, #80, #81)."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Path

from common_security.dependencies import AuthenticatedUser
from trips.adapters.api.dependencies import ShareService
from trips.adapters.api.schemas import Problem, SharedTrip, SharedTripVehicle, ShareLink
from trips.application.share_trip import SharedTripResult
from trips.domain.sharing import ShareLinkExpiredError
from trips.domain.values import Direction, TripStatus

share_router = APIRouter(tags=["sharing"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


@share_router.post(
    "/{trip_id}/share",
    status_code=201,
    summary="Share my trip",
    description="An accepted rider gets a link to send to someone outside the app, showing "
    "the driver's first name, the car, their pickup point, planned times and the trip's "
    "status. Asking again returns a new link; older ones keep working until they expire.",
    responses={
        401: _problem("Missing or invalid access token", "unauthorized"),
        403: _problem("Only riders accepted on this trip can share it", "not_accepted_rider"),
        404: _problem("No trip with this ID", "trip_not_found"),
        409: _problem("The trip is completed or cancelled", "trip_not_shareable"),
    },
)
async def share_trip(trip_id: UUID, user: AuthenticatedUser, service: ShareService) -> ShareLink:
    link = await service.create(trip_id, user.id)
    return ShareLink(url=link.url, token=link.token, expires_at=link.expires_at)


@share_router.get(
    "/shared/{token}",
    summary="A shared trip",
    description="No login: this is what the share link opens (#80). Poll it for the status. "
    "Once the trip is completed or cancelled, or the link expires, it's 410 and the page "
    "says the trip has ended (#81).",
    responses={
        404: _problem("Not a valid share link", "share_link_not_found"),
        410: _problem("The trip has ended or the link expired", "share_link_expired"),
    },
)
async def shared_trip(
    token: Annotated[str, Path(min_length=10, max_length=512)], service: ShareService
) -> SharedTrip:
    return _shared_trip_response(await service.view(token))


def _active_status(status: TripStatus) -> Literal["scheduled", "in_progress"]:
    """A shared link only shows a trip that hasn't ended; anything else is a 410 (D9)."""
    if status is TripStatus.SCHEDULED:
        return "scheduled"
    if status is TripStatus.IN_PROGRESS:
        return "in_progress"
    raise ShareLinkExpiredError()


def _shared_trip_response(result: SharedTripResult) -> SharedTrip:
    trip = result.loaded.trip
    campus = trip.destination if trip.direction is Direction.TO_CAMPUS else trip.origin
    vehicle = result.vehicle
    return SharedTrip(
        status=_active_status(trip.status),
        direction=trip.direction,
        departure_at=trip.departure_at,
        driver_first_name=result.driver.first_name,
        vehicle=None
        if vehicle is None
        else SharedTripVehicle(
            make=vehicle.make, model=vehicle.model, colour=vehicle.colour, plate=vehicle.plate
        ),
        rider_first_name=result.rider.first_name,
        pickup_label=result.loaded.request.pickup.label,
        planned_pickup_at=None if result.stop is None else result.stop.planned_at,
        planned_arrival_at=None if result.plan is None else result.plan.planned_arrival_at,
        campus_label=campus.label,
    )

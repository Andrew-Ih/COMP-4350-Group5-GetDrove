"""Trips API, Sprint 3 contract: sharing a trip with someone outside the app (#79, #80, #81).
These return 501 until those tasks implement them."""

from typing import Annotated, Any, NoReturn
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path

from common_security.dependencies import AuthenticatedUser
from trips.adapters.api.schemas import Problem, SharedTrip, ShareLink

share_router = APIRouter(tags=["sharing"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


def _not_implemented(issue: str) -> NoReturn:
    raise HTTPException(status_code=501, detail=f"Not implemented yet: a contract ({issue}).")


@share_router.post(
    "/{trip_id}/share",
    status_code=201,
    summary="Share my trip",
    description="An accepted rider who has not been marked no-show gets a link to send "
    "to someone outside the app, showing "
    "the driver's first name, the car, their pickup point, planned times and the trip's "
    "status. Asking again returns a new link; older ones share the same expiry and "
    "revocation rules. Cancellation, removal or no-show invalidates the rider's links.",
    responses={
        401: _problem("Missing or invalid access token", "unauthorized"),
        403: _problem(
            "Only riders accepted on this trip and not marked no-show can share it",
            "not_accepted_rider",
        ),
        404: _problem("No trip with this ID", "trip_not_found"),
        409: _problem("The trip is completed or cancelled", "trip_not_shareable"),
    },
)
async def share_trip(trip_id: UUID, user: AuthenticatedUser) -> ShareLink:
    _not_implemented("#79")


@share_router.get(
    "/shared/{token}",
    summary="A shared trip",
    description="No login: this is what the share link opens (#80). Poll it for the status. "
    "Rider cancellation, removal or no-show, trip completion/cancellation, or token expiry "
    "returns 410 share_link_expired (#81). A 200 response has only scheduled or in_progress "
    "status. It contains no contact details, home addresses, coordinates or other riders.",
    responses={
        404: _problem("Not a valid share link", "share_link_not_found"),
        410: _problem(
            "The rider cancelled, was removed or marked no-show, the trip ended, "
            "or the link expired",
            "share_link_expired",
        ),
        503: _problem("Accounts cannot supply the public trip details", "accounts_unavailable"),
    },
)
async def shared_trip(token: Annotated[str, Path(min_length=10, max_length=512)]) -> SharedTrip:
    _not_implemented("#80")

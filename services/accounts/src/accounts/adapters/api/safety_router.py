"""Accounts API, Sprint 3 contract: ratings (#167), blocks and reports (#173), and the
internal block lookup for Trips (#174). These return 501 until those tasks implement them."""

from typing import Annotated, Any, NoReturn
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from accounts.adapters.api.schemas import (
    BlockedUsers,
    InternalBlocks,
    PendingRatings,
    Problem,
    RateRequest,
    Rating,
    ReportReceipt,
    ReportRequest,
)
from common_security.dependencies import AuthenticatedUser

ratings_router = APIRouter(prefix="/ratings", tags=["ratings"])
blocks_router = APIRouter(prefix="/blocks", tags=["safety"])
reports_router = APIRouter(prefix="/reports", tags=["safety"])
internal_blocks_router = APIRouter(prefix="/internal", tags=["internal"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


def _not_implemented(issue: str) -> NoReturn:
    raise HTTPException(status_code=501, detail=f"Not implemented yet: a contract ({issue}).")


Responses = dict[int | str, dict[str, Any]]

UNAUTHORIZED: Responses = {401: _problem("Missing or invalid access token", "unauthorized")}
USER_NOT_FOUND: Responses = {404: _problem("No user with this ID", "user_not_found")}


@ratings_router.post(
    "",
    status_code=201,
    summary="Rate someone after a trip",
    description="1-5 stars and an optional comment for the driver (as a rider) or a rider "
    "(as the driver) of a completed trip you were on. One rating per person per trip, "
    "within 7 days. Double-blind: the other person sees it only once they've rated you too, "
    "or 72 hours after the trip (`visibleFrom`).",
    responses={
        **UNAUTHORIZED,
        403: _problem("You weren't on this trip with them", "not_on_trip"),
        409: _problem(
            "Already rated, the trip isn't completed, or the 7 days have passed",
            "already_rated / trip_not_completed / rating_closed",
        ),
        422: _problem("Invalid input, or rating yourself", "invalid_input / cannot_rate_self"),
    },
)
async def rate(body: RateRequest, user: AuthenticatedUser) -> Rating:
    _not_implemented("#167")


@ratings_router.get(
    "/pending",
    summary="People I can still rate",
    description="One entry per person on your recently completed trips that you haven't "
    'rated yet, for the "Rate your trip" prompt (#169).',
    responses=UNAUTHORIZED,
)
async def pending_ratings(user: AuthenticatedUser) -> PendingRatings:
    _not_implemented("#167")


@blocks_router.get(
    "",
    summary="People I've blocked",
    responses=UNAUTHORIZED,
)
async def my_blocks(user: AuthenticatedUser) -> BlockedUsers:
    _not_implemented("#173")


@blocks_router.put(
    "/{user_id}",
    status_code=204,
    summary="Block someone",
    description="From then on, neither of you sees the other's trips in search, and neither "
    "can request a seat on the other's trips (#174). Blocking someone already blocked does "
    "nothing. They aren't told. Publishes `UserBlocked`.",
    responses={
        **UNAUTHORIZED,
        **USER_NOT_FOUND,
        422: _problem("You can't block yourself", "cannot_block_self"),
    },
)
async def block(user_id: UUID, user: AuthenticatedUser) -> None:
    _not_implemented("#173")


@blocks_router.delete(
    "/{user_id}",
    status_code=204,
    summary="Unblock someone",
    description="Unblocking someone who isn't blocked does nothing.",
    responses={**UNAUTHORIZED, **USER_NOT_FOUND},
)
async def unblock(user_id: UUID, user: AuthenticatedUser) -> None:
    _not_implemented("#173")


@reports_router.post(
    "",
    status_code=201,
    summary="Report someone",
    description="Stored for the team to review. The reported user is never told and can't see it.",
    responses={
        **UNAUTHORIZED,
        **USER_NOT_FOUND,
        422: _problem("Invalid input, or reporting yourself", "invalid_input / cannot_report_self"),
    },
)
async def report(body: ReportRequest, user: AuthenticatedUser) -> ReportReceipt:
    _not_implemented("#173")


@internal_blocks_router.get(
    "/blocks",
    summary="Who a user blocked or was blocked by",
    description="Called by Trips to leave blocked users out of search and refuse their "
    "requests (#174).",
)
async def internal_blocks(user_id: Annotated[UUID, Query(alias="userId")]) -> InternalBlocks:
    _not_implemented("#173")

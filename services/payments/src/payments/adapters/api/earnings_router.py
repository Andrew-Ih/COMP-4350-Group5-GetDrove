"""Payments API, Sprint 3 contract: driver earnings (#164) and removing a card (#464).
Removing a card returns 501 until #464 implements it."""

from typing import Annotated, Any, Literal, NoReturn

from fastapi import APIRouter, HTTPException, Path, Query

from common_security.dependencies import AuthenticatedUser
from payments.adapters.api.earnings import EarningsService
from payments.adapters.api.schemas import (
    Earnings,
    EarningsPeriod,
    EarningsTrip,
    EarningsTrips,
    EarningsWeek,
    Problem,
)

earnings_router = APIRouter(prefix="/earnings", tags=["earnings"])
cards_contract_router = APIRouter(tags=["cards"])


def _problem(description: str, code: str) -> dict[str, Any]:
    return {"model": Problem, "description": f"{description} (code `{code}`)"}


def _not_implemented(issue: str) -> NoReturn:
    raise HTTPException(
        status_code=501, detail=f"Not implemented yet: this is a contract ({issue})."
    )


Responses = dict[int | str, dict[str, Any]]

UNAUTHORIZED: Responses = {401: _problem("Missing or invalid access token", "unauthorized")}
INVALID: Responses = {422: _problem("Invalid input; `errors` lists the fields", "invalid_input")}

Period = Annotated[
    Literal["term", "all"],
    Query(description="This term (Fall 2026, from Payments' settings) or all time."),
]


@earnings_router.get(
    "",
    summary="My earnings",
    description="Totals for the logged-in driver: pending and settled amounts, trip and seat "
    "counts, the next payout and earnings per week. Only your own earnings; a student who "
    "has never driven gets zeros.",
    responses={**UNAUTHORIZED, **INVALID},
)
async def my_earnings(
    user: AuthenticatedUser, service: EarningsService, period: Period = "term"
) -> Earnings:
    summary = await service.summary(user.id, period)
    return Earnings(
        period=EarningsPeriod(
            kind=summary.period.kind,
            label=summary.period.label,
            starts_on=summary.period.starts_on,
            ends_on=summary.period.ends_on,
        ),
        total_cents=summary.total_cents,
        pending_cents=summary.pending_cents,
        settled_cents=summary.settled_cents,
        trip_count=summary.trip_count,
        seat_count=summary.seat_count,
        pending_trip_count=summary.pending_trip_count,
        next_payout_on=summary.next_payout_on,
        weeks=[EarningsWeek(week_start=week, amount_cents=cents) for week, cents in summary.weeks],
    )


@earnings_router.get(
    "/trips",
    summary="My earnings per trip",
    description="One row per completed trip with charges, most recent first, paged with `cursor`.",
    responses={**UNAUTHORIZED, **INVALID},
)
async def my_earnings_trips(
    user: AuthenticatedUser,
    service: EarningsService,
    period: Period = "term",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> EarningsTrips:
    trips, next_cursor = await service.trips(user.id, period, limit, cursor)
    return EarningsTrips(
        items=[
            EarningsTrip(
                trip_id=trip.trip_id,
                departure_at=trip.departure_at,
                direction=trip.direction,
                rider_count=trip.rider_count,
                amount_cents=trip.amount_cents,
                status=trip.status,
                settles_on=trip.settles_on,
            )
            for trip in trips
        ],
        next_cursor=next_cursor,
    )


@cards_contract_router.delete(
    "/methods/{payment_method_id}",
    status_code=204,
    summary="Remove a card",
    description="Detaches the card from the rider's Stripe customer. Refused while the rider "
    "has an upcoming accepted ride, since its hold needs a card: add a new card to replace "
    "it instead (#464).",
    responses={
        **UNAUTHORIZED,
        404: _problem("No card with this ID on your account", "card_not_found"),
        409: _problem(
            "You have an upcoming accepted ride; add a new card to replace this one instead",
            "card_in_use",
        ),
        503: _problem("Stripe can't be reached right now", "payments_unavailable"),
    },
)
async def remove_card(
    user: AuthenticatedUser,
    payment_method_id: Annotated[str, Path(min_length=1, max_length=100)],
) -> None:
    _not_implemented("#464")

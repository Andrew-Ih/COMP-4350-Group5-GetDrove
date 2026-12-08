"""Request and response models for the Payments API (contracts: #108, #262)."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, validate_by_alias=True
    )


class QuoteRequest(ApiModel):
    distance_meters: int = Field(
        ge=0, le=200_000, description="How far the rider travels in the car.", examples=[9300]
    )


class Quote(ApiModel):
    amount_cents: int = Field(
        ge=0,
        description="$0.45 per km, rounded to the nearest 5 cents, at least $2.00.",
        examples=[420],
    )
    currency: Literal["CAD"] = "CAD"
    explanation: str = Field(description="One line for the rider.", examples=["9.3 km at $0.45/km"])


# A search prices every matching trip at once (#192). Trips sends more than this in chunks.
MAX_BATCH_QUOTES = 100


class QuoteBatchRequest(ApiModel):
    distances_meters: list[Annotated[int, Field(ge=0, le=200_000)]] = Field(
        min_length=1,
        max_length=MAX_BATCH_QUOTES,
        description="How far the rider would travel in each car, one per trip.",
        examples=[[9300, 4100]],
    )


class QuoteBatch(ApiModel):
    quotes: list[Quote] = Field(description="One quote per distance, in the same order.")


# ---------------------------------------------------------------- cards (#150)


class SetupIntent(ApiModel):
    client_secret: str = Field(
        description="Pass to Stripe Elements (`stripe.confirmCardSetup`). Card details go "
        "straight to Stripe and never reach our servers.",
        examples=["seti_1Nx…_secret_…"],
    )


class PaymentMethod(ApiModel):
    """A saved card. Only what's needed to recognise it."""

    id: str = Field(description="Stripe's payment method ID.", examples=["pm_1Nx…"])
    brand: str = Field(examples=["visa"])
    last4: str = Field(min_length=4, max_length=4, examples=["4242"])
    exp_month: int = Field(ge=1, le=12, examples=[12])
    exp_year: int = Field(examples=[2030])
    is_default: bool = Field(
        description="The card holds are placed on: the most recently added one. Adding a card "
        "replaces the old one; a card can be removed with `DELETE /methods/{id}` (#464)."
    )


class CardStatus(ApiModel):
    user_id: UUID
    has_card: bool


class InvalidFieldOut(ApiModel):
    field: str
    message: str


class Problem(ApiModel):
    """Every error response (RFC 9457 Problem Details, `application/problem+json`)."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    code: str = Field(description="Stable error name.")
    request_id: str | None = None
    errors: list[InvalidFieldOut] | None = None


# ---------------------------------------------------------------- earnings (#164)


class EarningsPeriod(ApiModel):
    kind: Literal["term", "all"]
    label: str = Field(examples=["Fall term 2026"])
    starts_on: date | None = Field(description="Null for all time.")
    ends_on: date | None = Field(description="Null for all time.")


class EarningsWeek(ApiModel):
    week_start: date = Field(description="The Monday the week starts on (Winnipeg time).")
    amount_cents: int = Field(ge=0)


class Earnings(ApiModel):
    """A driver's earnings for the earnings page (#166). Simulated payouts (#165): no real
    money moves. Refunded trips are left out."""

    period: EarningsPeriod
    currency: Literal["CAD"] = "CAD"
    total_cents: int = Field(ge=0, description="Pending plus settled.")
    pending_cents: int = Field(ge=0, description="Captured, not paid out yet.")
    settled_cents: int = Field(ge=0, description="Paid out by the weekly settlement (#165).")
    trip_count: int = Field(ge=0, description="Completed trips with at least one charge.")
    seat_count: int = Field(ge=0, description="Rider seats charged on those trips.")
    pending_trip_count: int = Field(ge=0)
    next_payout_on: date | None = Field(
        description="When the pending amount is paid out; null if nothing is pending."
    )
    weeks: list[EarningsWeek] = Field(
        description="Earnings per week in the period, oldest first, for the chart. Weeks with "
        "nothing earned are included as 0."
    )


class EarningsTrip(ApiModel):
    trip_id: UUID
    departure_at: AwareDatetime
    direction: Literal["to_campus", "from_campus"]
    rider_count: int = Field(ge=1, description="Riders charged on this trip, no-shows included.")
    amount_cents: int = Field(ge=0)
    status: Literal["pending", "settled"]
    settles_on: date | None = Field(description="Pending trips only.")


class EarningsTrips(ApiModel):
    items: list[EarningsTrip] = Field(description="Most recent first.")
    next_cursor: str | None = Field(
        description="Pass as `cursor` for the next page; null at the end."
    )

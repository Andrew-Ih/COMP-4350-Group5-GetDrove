"""A driver's earnings: one entry per charge (#163), paid out weekly (#165).

Payouts are simulated: no real money moves. Weeks run Monday to Sunday in Winnipeg time,
and everything earned in a week is paid out on the Monday after it.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

WINNIPEG = ZoneInfo("America/Winnipeg")

ChargeReason = Literal["trip_completed", "no_show"]


class EarningsStatus(StrEnum):
    PENDING = "PENDING"  # charged, not paid out yet
    SETTLED = "SETTLED"  # paid out by the weekly settlement (#165)


def week_start(moment: datetime) -> date:
    """The Monday of the Winnipeg week ``moment`` falls in."""
    day = moment.astimezone(WINNIPEG).date()
    return day - timedelta(days=day.weekday())


def payout_date(captured_at: datetime) -> date:
    """The Monday after the week the charge was made in."""
    return week_start(captured_at) + timedelta(days=7)


def payout_day(now: datetime) -> date:
    """Today in Winnipeg: pending entries with ``settles_on`` on or before it are paid out
    (#165). From midnight on the payout Monday, so a late run still pays everything due."""
    return now.astimezone(WINNIPEG).date()


@dataclass(frozen=True)
class EarningsEntry:
    """What the driver earned from one charge: a rider's share after the trip, or a
    no-show's charge. ``payment_id`` identifies the charge, so it's recorded once."""

    payment_id: UUID
    request_id: UUID
    trip_id: UUID
    driver_id: UUID
    rider_id: UUID
    amount_cents: int
    currency: Literal["CAD"]
    reason: ChargeReason
    captured_at: datetime
    settles_on: date
    status: EarningsStatus = EarningsStatus.PENDING
    settled_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.amount_cents <= 0 or self.currency != "CAD":
            raise ValueError("Earnings need a positive CAD amount")
        if self.captured_at.tzinfo is None:
            raise ValueError("captured_at must include a time zone")
        if (self.status is EarningsStatus.SETTLED) != (self.settled_at is not None):
            raise ValueError("Only settled earnings have a settled_at, and they all do")

    @classmethod
    def for_charge(
        cls,
        *,
        payment_id: UUID,
        request_id: UUID,
        trip_id: UUID,
        driver_id: UUID,
        rider_id: UUID,
        amount_cents: int,
        currency: Literal["CAD"],
        reason: ChargeReason,
        captured_at: datetime,
    ) -> "EarningsEntry":
        """A new, pending entry, paid out the Monday after the charge's week."""
        return cls(
            payment_id=payment_id,
            request_id=request_id,
            trip_id=trip_id,
            driver_id=driver_id,
            rider_id=rider_id,
            amount_cents=amount_cents,
            currency=currency,
            reason=reason,
            captured_at=captured_at,
            settles_on=payout_date(captured_at),
        )


# ---------------------------------------------------------------- the earnings page (#164)

Direction = Literal["to_campus", "from_campus"]


@dataclass(frozen=True)
class EarnedCharge:
    """One entry as the earnings page needs it, with its trip's departure and direction
    (from the rider's hold)."""

    trip_id: UUID
    amount_cents: int
    status: EarningsStatus
    settles_on: date
    captured_at: datetime
    departure_at: datetime
    direction: Direction


@dataclass(frozen=True)
class Period:
    """This term (dates from settings) or all time (no dates)."""

    kind: Literal["term", "all"]
    label: str
    starts_on: date | None = None
    ends_on: date | None = None

    def bounds(self) -> tuple[datetime | None, datetime | None]:
        """When charges count: from the first day's start to the day after the last, in
        Winnipeg time. None on a side with no limit."""
        start = datetime.combine(self.starts_on, time(), WINNIPEG) if self.starts_on else None
        end = (
            datetime.combine(self.ends_on + timedelta(days=1), time(), WINNIPEG)
            if self.ends_on
            else None
        )
        return start, end


@dataclass(frozen=True)
class EarningsSummary:
    period: Period
    total_cents: int
    pending_cents: int
    settled_cents: int
    trip_count: int
    seat_count: int
    pending_trip_count: int
    next_payout_on: date | None
    weeks: list[tuple[date, int]]  # (Monday, amount), oldest first


@dataclass(frozen=True)
class TripEarnings:
    trip_id: UUID
    departure_at: datetime
    direction: Direction
    rider_count: int
    amount_cents: int
    status: Literal["pending", "settled"]
    settles_on: date | None


def summarize(charges: list[EarnedCharge], period: Period, today: date) -> EarningsSummary:
    """Totals for the period's charges. ``weeks`` has every week from the period's first
    (the term's, or the first charge's for all time) to this one, 0 where nothing was earned."""
    pending = [c for c in charges if c.status is EarningsStatus.PENDING]
    pending_cents = sum(c.amount_cents for c in pending)
    settled_cents = sum(c.amount_cents for c in charges if c.status is EarningsStatus.SETTLED)
    return EarningsSummary(
        period=period,
        total_cents=pending_cents + settled_cents,
        pending_cents=pending_cents,
        settled_cents=settled_cents,
        trip_count=len({c.trip_id for c in charges}),
        seat_count=len(charges),
        pending_trip_count=len({c.trip_id for c in pending}),
        next_payout_on=min((c.settles_on for c in pending), default=None),
        weeks=_weeks(charges, period, today),
    )


def _weeks(charges: list[EarnedCharge], period: Period, today: date) -> list[tuple[date, int]]:
    earned: dict[date, int] = {}
    for charge in charges:
        week = week_start(charge.captured_at)
        earned[week] = earned.get(week, 0) + charge.amount_cents
    if period.starts_on is not None:
        first = period.starts_on - timedelta(days=period.starts_on.weekday())
    elif earned:
        first = min(earned)
    else:
        return []
    last_day = min(today, period.ends_on) if period.ends_on is not None else today
    last = last_day - timedelta(days=last_day.weekday())
    weeks = []
    week = first
    while week <= last:
        weeks.append((week, earned.get(week, 0)))
        week += timedelta(days=7)
    return weeks


def by_trip(charges: list[EarnedCharge]) -> list[TripEarnings]:
    """One row per trip, most recent departure first (ties by trip ID). A trip is pending
    while any of its charges is, and paid out on the last of their payout days."""
    trips: dict[UUID, list[EarnedCharge]] = {}
    for charge in charges:
        trips.setdefault(charge.trip_id, []).append(charge)
    rows = []
    for trip_id, trip in trips.items():
        pending = [c.settles_on for c in trip if c.status is EarningsStatus.PENDING]
        rows.append(
            TripEarnings(
                trip_id=trip_id,
                departure_at=trip[0].departure_at,
                direction=trip[0].direction,
                rider_count=len(trip),
                amount_cents=sum(c.amount_cents for c in trip),
                status="pending" if pending else "settled",
                settles_on=max(pending) if pending else None,
            )
        )
    rows.sort(key=lambda row: (row.departure_at, row.trip_id), reverse=True)
    return rows

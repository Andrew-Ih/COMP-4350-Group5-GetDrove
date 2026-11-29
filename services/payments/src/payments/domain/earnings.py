"""A driver's earnings: one entry per charge (#163), paid out weekly (#165).

Payouts are simulated: no real money moves. Weeks run Monday to Sunday in Winnipeg time,
and everything earned in a week is paid out on the Monday after it.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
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

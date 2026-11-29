"""Recording what a driver earns from each charge (#163), showing it (#164), and paying
it out (#165)."""

import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from common_web.errors import InvalidInputError
from payments.application.ports import EarningsReader, EarningsRepository, EarningsSettlement
from payments.domain.earnings import (
    WINNIPEG,
    ChargeReason,
    EarningsEntry,
    EarningsSummary,
    Period,
    TripEarnings,
    by_trip,
    payout_day,
    summarize,
)


@dataclass(frozen=True)
class Charge:
    """A rider was charged: what ``PaymentCaptured`` reports."""

    payment_id: UUID
    request_id: UUID
    trip_id: UUID
    driver_id: UUID
    rider_id: UUID
    amount_cents: int
    currency: Literal["CAD"]
    reason: ChargeReason
    captured_at: datetime


class RecordEarnings:
    """Turns each charge into one pending earnings entry for the trip's driver."""

    def __init__(self, earnings: EarningsRepository) -> None:
        self.earnings = earnings

    async def __call__(self, charge: Charge) -> bool:
        """Return whether a new entry was recorded: a charge of nothing earns nothing,
        and a charge that's already recorded isn't recorded again."""
        if charge.amount_cents == 0:
            return False
        return await self.earnings.add(
            EarningsEntry.for_charge(
                payment_id=charge.payment_id,
                request_id=charge.request_id,
                trip_id=charge.trip_id,
                driver_id=charge.driver_id,
                rider_id=charge.rider_id,
                amount_cents=charge.amount_cents,
                currency=charge.currency,
                reason=charge.reason,
                captured_at=charge.captured_at,
            )
        )


class SettleEarnings:
    """The weekly settlement (#165): pending earnings are paid out on their payout Monday.

    Simulated: no money moves; the entry is marked ``SETTLED`` with ``settled_at``. One
    call settles one batch; the caller runs batches until one comes back short. Anything
    that came due while the service was down is settled on the next run.
    """

    def __init__(self, earnings: EarningsSettlement, batch: int = 500) -> None:
        self.earnings = earnings
        self.batch = batch

    async def __call__(self, now: datetime) -> int:
        return await self.earnings.settle_due(payout_day(now), now, self.batch)


# ---------------------------------------------------------------- the earnings page (#164)


@dataclass(frozen=True)
class Term:
    """The current term, from settings: what ``period=term`` means."""

    label: str
    starts_on: date
    ends_on: date


def _utc_now() -> datetime:
    return datetime.now(UTC)


class DriverEarnings:
    """A driver's earnings: only their own entries, never anyone else's."""

    def __init__(
        self,
        charges: EarningsReader,
        term: Term,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.charges = charges
        self.term = term
        self.clock = clock

    def period(self, kind: Literal["term", "all"]) -> Period:
        if kind == "term":
            return Period("term", self.term.label, self.term.starts_on, self.term.ends_on)
        return Period("all", "All time")

    async def summary(self, driver_id: UUID, kind: Literal["term", "all"]) -> EarningsSummary:
        period = self.period(kind)
        charges = await self.charges.charges_for_driver(driver_id, *period.bounds())
        return summarize(charges, period, self.clock().astimezone(WINNIPEG).date())

    async def trips(
        self, driver_id: UUID, kind: Literal["term", "all"], limit: int, cursor: str | None
    ) -> tuple[list[TripEarnings], str | None]:
        """One page of trips, most recent first, and the cursor for the next (None at the
        end). The cursor is the last trip's position, so pages don't repeat or skip a trip
        when newer charges arrive in between."""
        after = _decode(cursor) if cursor is not None else None
        rows = by_trip(
            await self.charges.charges_for_driver(driver_id, *self.period(kind).bounds())
        )
        if after is not None:
            rows = [row for row in rows if (row.departure_at, row.trip_id) < after]
        page = rows[:limit]
        more = len(rows) > limit
        return page, _encode(page[-1]) if more and page else None


def _encode(row: TripEarnings) -> str:
    raw = f"{row.departure_at.isoformat()}|{row.trip_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        departure, trip_id = raw.split("|")
        at = datetime.fromisoformat(departure)
        if at.tzinfo is None:
            raise ValueError("no time zone")
        return at, UUID(trip_id)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise InvalidInputError("This cursor isn't one we gave out") from None

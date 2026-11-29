"""Recording what a driver earns from each charge (#163), and paying it out (#165)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from payments.application.ports import EarningsRepository, EarningsSettlement
from payments.domain.earnings import ChargeReason, EarningsEntry, payout_day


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

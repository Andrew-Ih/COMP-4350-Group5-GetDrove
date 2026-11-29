"""Which saved cards active holds still need, read from ``payment_holds`` (#464)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from payments.adapters.persistence.tables import payment_holds
from payments.domain.cards import PLACING_SOON, HoldsNeedingCards
from payments.domain.holds import HoldStatus

holds = payment_holds.c

# Scheduled or placed, and not being released: the hold will still need its card.
_ACTIVE = and_(
    holds.status.in_((HoldStatus.SCHEDULED.value, HoldStatus.AUTHORIZED.value)),
    holds.release_requested.is_(False),
)
_UNPLACED = and_(holds.status == HoldStatus.SCHEDULED.value, holds.payment_method_id.is_(None))


class SQLAlchemyCardUsage:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def needs(self, rider_id: UUID, customer_id: str, now: datetime) -> HoldsNeedingCards:
        rows = await self.session.execute(
            select(holds.payment_method_id, holds.authorize_at, holds.retry_at).where(
                _ACTIVE,
                or_(
                    and_(holds.customer_id == customer_id, holds.payment_method_id.is_not(None)),
                    and_(holds.rider_id == rider_id, _UNPLACED),
                ),
            )
        )
        held: set[str] = set()
        unplaced = placing_soon = False
        soon = now + PLACING_SOON
        for card_id, authorize_at, retry_at in rows:
            if card_id is not None:
                held.add(card_id)
                continue
            unplaced = True
            # The worker takes it once both times are due; a null retry_at waits for an
            # operator, so the worker won't take it.
            if retry_at is not None and max(authorize_at, retry_at) <= soon:
                placing_soon = True
        return HoldsNeedingCards(frozenset(held), unplaced, placing_soon)

"""Which saved cards active holds still need, read from ``payment_holds`` (#464)."""

from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from payments.adapters.persistence.tables import payment_holds
from payments.domain.holds import HoldStatus

# Scheduled or placed, and not being released: the hold will still need its card.
_ACTIVE = (
    payment_holds.c.status.in_((HoldStatus.SCHEDULED.value, HoldStatus.AUTHORIZED.value)),
    payment_holds.c.release_requested.is_(False),
)


class SQLAlchemyCardUsage:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def held_cards(self, customer_id: str) -> set[str]:
        result = await self.session.execute(
            select(payment_holds.c.payment_method_id)
            .where(*_ACTIVE, payment_holds.c.customer_id == customer_id)
            .distinct()
        )
        return {card_id for card_id in result.scalars() if card_id is not None}

    async def has_unplaced_hold(self, rider_id: UUID) -> bool:
        result = await self.session.execute(
            select(
                exists().where(
                    *_ACTIVE,
                    payment_holds.c.rider_id == rider_id,
                    payment_holds.c.payment_method_id.is_(None),
                )
            )
        )
        return bool(result.scalar())

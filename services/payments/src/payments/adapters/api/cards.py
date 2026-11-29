"""Run card use cases with committed customer mappings and short-lived sessions."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from payments.adapters.persistence.card_usage import SQLAlchemyCardUsage
from payments.adapters.persistence.customers import SQLAlchemyCustomers
from payments.application.cards import CardNotFoundError, Cards, PaymentsUnavailableError
from payments.application.ports import PaymentGatewayPort, SetupIntentResult
from payments.domain.cards import CardView


def utc_now() -> datetime:
    return datetime.now(UTC)


class CardOperations:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        gateway: PaymentGatewayPort | None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self.sessions = sessions
        self._gateway = gateway
        self.clock = clock

    @property
    def gateway(self) -> PaymentGatewayPort:
        if self._gateway is None:
            raise PaymentsUnavailableError()
        return self._gateway

    async def setup(self, user_id: UUID) -> SetupIntentResult:
        async with self.sessions() as session:
            cards = Cards(SQLAlchemyCustomers(session), self.gateway)
            async with session.begin():
                customer_id = await cards.ensure_customer(user_id)
            # Keep the mapping even when SetupIntent creation fails.
            return await cards.setup(customer_id)

    async def methods(self, user_id: UUID) -> list[CardView]:
        gateway = self.gateway
        async with self.sessions() as session:
            customers = SQLAlchemyCustomers(session)
            async with session.begin():
                customer = await customers.get(user_id)
            # The SELECT transaction has ended and returned its pooled connection.
            methods = await Cards(customers, gateway).methods(customer)
            default_id = next((item.card.id for item in methods if item.is_default), None)
            if customer is not None and customer.default_payment_method_id != default_id:
                async with session.begin():
                    await customers.update_default(customer, default_id)
            return methods

    async def remove(self, user_id: UUID, card_id: str) -> None:
        """Remove a card (#464), one removal per rider at a time.

        The rider's customer row stays locked from reading what the holds need until the
        card is detached, Stripe calls included (as the hold worker does around its Stripe
        call). Otherwise two removals at once could each see "another card is left" and
        both go ahead.
        """
        gateway = self.gateway
        async with self.sessions() as session:
            customers = SQLAlchemyCustomers(session)
            async with session.begin():
                found = await customers.get(user_id)
            # Checked before locking, which would create an empty row for a stranger.
            if found is None or found.stripe_customer_id is None:
                raise CardNotFoundError()
            async with session.begin():
                customer = await customers.lock(user_id)
                holds = await SQLAlchemyCardUsage(session).needs(
                    user_id, found.stripe_customer_id, self.clock()
                )
                default_id = await Cards(customers, gateway).remove(customer, card_id, holds)
                if customer.default_payment_method_id != default_id:
                    await customers.update_default(customer, default_id)


def get_card_operations(request: Request) -> CardOperations:
    return CardOperations(request.app.state.sessions, request.app.state.payment_gateway)


CardService = Annotated[CardOperations, Depends(get_card_operations)]

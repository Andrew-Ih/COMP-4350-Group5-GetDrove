"""Run card use cases with committed customer mappings and short-lived sessions."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from payments.adapters.persistence.card_usage import SQLAlchemyCardUsage
from payments.adapters.persistence.customers import SQLAlchemyCustomers
from payments.application.cards import Cards, PaymentsUnavailableError
from payments.application.ports import PaymentGatewayPort, SetupIntentResult
from payments.domain.cards import CardView


class CardOperations:
    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], gateway: PaymentGatewayPort | None
    ) -> None:
        self.sessions = sessions
        self._gateway = gateway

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

    async def methods(self, user_id: UUID, *, retire_replaced: bool = False) -> list[CardView]:
        """The rider's cards. ``retire_replaced`` (the rider's own list, which the web app
        refetches right after adding a card): also remove the cards a new one replaced
        (#464). Trips' card check and the hold worker never remove cards."""
        gateway = self.gateway
        async with self.sessions() as session:
            customers = SQLAlchemyCustomers(session)
            async with session.begin():
                customer = await customers.get(user_id)
            # The SELECT transaction has ended and returned its pooled connection.
            cards = Cards(customers, gateway)
            methods = await cards.methods(customer)
            customer_id = customer.stripe_customer_id if customer is not None else None
            if retire_replaced and customer_id is not None and len(methods) > 1:
                async with session.begin():
                    held = await SQLAlchemyCardUsage(session).held_cards(customer_id)
                methods = await cards.retire_replaced(methods, held)
            default_id = next((item.card.id for item in methods if item.is_default), None)
            if customer is not None and customer.default_payment_method_id != default_id:
                async with session.begin():
                    await customers.update_default(customer, default_id)
            return methods

    async def remove(self, user_id: UUID, card_id: str) -> None:
        gateway = self.gateway
        async with self.sessions() as session:
            customers = SQLAlchemyCustomers(session)
            usage = SQLAlchemyCardUsage(session)
            async with session.begin():
                customer = await customers.get(user_id)
                held = (
                    await usage.held_cards(customer.stripe_customer_id)
                    if customer is not None and customer.stripe_customer_id is not None
                    else set()
                )
                unplaced_hold = await usage.has_unplaced_hold(user_id)
            # Stripe calls run outside any transaction, as for listing cards.
            default_id = await Cards(customers, gateway).remove(
                customer, card_id, held=held, unplaced_hold=unplaced_hold
            )
            if customer is not None and customer.default_payment_method_id != default_id:
                async with session.begin():
                    await customers.update_default(customer, default_id)


def get_card_operations(request: Request) -> CardOperations:
    return CardOperations(request.app.state.sessions, request.app.state.payment_gateway)


CardService = Annotated[CardOperations, Depends(get_card_operations)]

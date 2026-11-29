"""Card setup, discovery and removal through provider references, not card data."""

import logging
from dataclasses import replace
from uuid import UUID, uuid4

from common_web.errors import DomainError
from payments.application.ports import (
    CustomerRepository,
    PaymentGatewayError,
    PaymentGatewayPort,
    SetupIntentResult,
)
from payments.domain.cards import CardView, Customer, SavedCard, newest, removable, replaced

logger = logging.getLogger(__name__)


class PaymentsUnavailableError(DomainError):
    status = 503
    code = "payments_unavailable"
    title = "Payments are temporarily unavailable"


class CardNotFoundError(DomainError):
    status = 404
    code = "card_not_found"
    title = "No card with this ID on your account"


class CardInUseError(DomainError):
    status = 409
    code = "card_in_use"
    title = "You have an upcoming accepted ride; add a new card to replace this one instead"


class Cards:
    def __init__(self, customers: CustomerRepository, gateway: PaymentGatewayPort) -> None:
        self.customers = customers
        self.gateway = gateway

    async def ensure_customer(self, user_id: UUID) -> str:
        customer = await self.customers.lock(user_id)
        if customer.stripe_customer_id is not None:
            return customer.stripe_customer_id
        try:
            customer_id = await self.gateway.create_customer(
                user_id=str(user_id), idempotency_key=f"customer:{user_id}"
            )
        except PaymentGatewayError:
            raise PaymentsUnavailableError() from None
        await self.customers.save(replace(customer, stripe_customer_id=customer_id))
        return customer_id

    async def setup(self, customer_id: str) -> SetupIntentResult:
        try:
            return await self.gateway.create_setup_intent(
                customer_id=customer_id, idempotency_key=f"setup:{uuid4()}"
            )
        except PaymentGatewayError:
            raise PaymentsUnavailableError() from None

    async def methods(self, customer: Customer | None) -> list[CardView]:
        """Fetch display data from a detached snapshot, without database work."""
        if customer is None or customer.stripe_customer_id is None:
            return []
        cards = await self._list(customer.stripe_customer_id)
        # Stripe timestamps have second precision; IDs break ties consistently.
        cards.sort(key=lambda card: (card.created, card.id), reverse=True)
        current = newest(cards)
        return [CardView(card=card, is_default=card == current) for card in cards]

    async def remove(
        self, customer: Customer | None, card_id: str, *, held: set[str], unplaced_hold: bool
    ) -> str | None:
        """Remove one of the rider's cards in Stripe (#464); return the new default.

        Refused while an active hold needs it: ``held`` and ``unplaced_hold`` come from
        ``CardUsage``. Another rider's card, or one already removed, is not found.
        """
        if customer is None or customer.stripe_customer_id is None:
            raise CardNotFoundError()
        cards = await self._list(customer.stripe_customer_id)
        if not any(card.id == card_id for card in cards):
            raise CardNotFoundError()
        if not removable(card_id, cards, held, unplaced_hold):
            raise CardInUseError()
        try:
            await self.gateway.detach_card(
                payment_method_id=card_id, idempotency_key=f"detach:{card_id}"
            )
        except PaymentGatewayError:
            raise PaymentsUnavailableError() from None
        remaining = newest([card for card in cards if card.id != card_id])
        return remaining.id if remaining else None

    async def retire_replaced(self, methods: list[CardView], held: set[str]) -> list[CardView]:
        """After a new card is added, remove the older ones in Stripe, so only one card
        stays saved (#464). A card a hold is placed on stays until that hold is done.

        Best effort: a card Stripe won't remove now stays listed and is tried next time.
        """
        retired: set[str] = set()
        for card_id in replaced([item.card for item in methods], held):
            try:
                await self.gateway.detach_card(
                    payment_method_id=card_id, idempotency_key=f"detach:{card_id}"
                )
            except PaymentGatewayError:
                logger.warning("Could not remove a replaced card", extra={"card_id": card_id})
                continue
            retired.add(card_id)
        return [item for item in methods if item.card.id not in retired]

    async def _list(self, customer_id: str) -> list[SavedCard]:
        try:
            return await self.gateway.list_cards(customer_id=customer_id)
        except PaymentGatewayError:
            raise PaymentsUnavailableError() from None

"""Stateful test doubles for card setup; no Stripe or database calls."""

from dataclasses import replace
from uuid import UUID

from payments.application.cards import Cards
from payments.application.ports import PaymentGatewayError, SetupIntentResult
from payments.domain.cards import CardView, Customer, SavedCard


class MemoryCustomers:
    def __init__(self) -> None:
        self.values: dict[UUID, Customer] = {}

    async def get(self, user_id: UUID) -> Customer | None:
        return self.values.get(user_id)

    async def update_default(self, customer: Customer, payment_method_id: str | None) -> None:
        if self.values.get(customer.user_id) == customer:
            self.values[customer.user_id] = replace(
                customer, default_payment_method_id=payment_method_id
            )

    async def lock(self, user_id: UUID) -> Customer:
        return self.values.setdefault(user_id, Customer(user_id, None))

    async def save(self, customer: Customer) -> None:
        self.values[customer.user_id] = customer


class FakeGateway:
    def __init__(self) -> None:
        self.created = 0
        self.cards: dict[str, list[SavedCard]] = {}
        self.fail = False
        self.fail_setup = False
        self.setup_keys: list[str] = []
        self.detached: list[str] = []
        self.fail_detach: set[str] = set()

    async def create_customer(self, *, user_id: str, idempotency_key: str) -> str:
        if self.fail:
            raise PaymentGatewayError("Provider failure")
        self.created += 1
        customer = f"cus_{user_id}"
        self.cards[customer] = []
        return customer

    async def create_setup_intent(
        self, *, customer_id: str, idempotency_key: str
    ) -> SetupIntentResult:
        if self.fail:
            raise PaymentGatewayError("Provider failure")
        if self.fail_setup:
            raise PaymentGatewayError("Setup temporarily unavailable")
        self.setup_keys.append(idempotency_key)
        return SetupIntentResult("seti_test", "seti_test_secret_example")

    async def list_cards(self, *, customer_id: str) -> list[SavedCard]:
        if self.fail:
            raise PaymentGatewayError("Provider failure")
        return list(self.cards[customer_id])

    async def detach_card(self, *, payment_method_id: str, idempotency_key: str) -> None:
        if self.fail or payment_method_id in self.fail_detach:
            raise PaymentGatewayError("Provider failure")
        self.detached.append(payment_method_id)
        for customer, cards in self.cards.items():
            self.cards[customer] = [card for card in cards if card.id != payment_method_id]


class MemoryCardUsage:
    """What active holds need, set directly by tests."""

    def __init__(self) -> None:
        self.held: set[str] = set()
        self.unplaced: set[UUID] = set()

    async def held_cards(self, customer_id: str) -> set[str]:
        return set(self.held)

    async def has_unplaced_hold(self, rider_id: UUID) -> bool:
        return rider_id in self.unplaced


class FakeOperations:
    """``CardOperations`` without a database: the same steps, on in-memory fakes."""

    def __init__(self, cards: Cards, usage: MemoryCardUsage | None = None) -> None:
        self.cards = cards
        self.usage = usage or MemoryCardUsage()

    async def setup(self, user_id: UUID) -> SetupIntentResult:
        customer_id = await self.cards.ensure_customer(user_id)
        return await self.cards.setup(customer_id)

    async def methods(self, user_id: UUID, *, retire_replaced: bool = False) -> list[CardView]:
        customer = await self.cards.customers.get(user_id)
        methods = await self.cards.methods(customer)
        if retire_replaced and customer is not None and customer.stripe_customer_id is not None:
            held = await self.usage.held_cards(customer.stripe_customer_id)
            methods = await self.cards.retire_replaced(methods, held)
        default_id = next((item.card.id for item in methods if item.is_default), None)
        if customer is not None and customer.default_payment_method_id != default_id:
            await self.cards.customers.update_default(customer, default_id)
        return methods

    async def remove(self, user_id: UUID, card_id: str) -> None:
        customer = await self.cards.customers.get(user_id)
        held = (
            await self.usage.held_cards(customer.stripe_customer_id)
            if customer is not None and customer.stripe_customer_id is not None
            else set()
        )
        default_id = await self.cards.remove(
            customer,
            card_id,
            held=held,
            unplaced_hold=await self.usage.has_unplaced_hold(user_id),
        )
        if customer is not None and customer.default_payment_method_id != default_id:
            await self.cards.customers.update_default(customer, default_id)

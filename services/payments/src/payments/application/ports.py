"""Framework-free gateway interface; amounts are integer cents."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from payments.domain.cards import Customer, HoldsNeedingCards, SavedCard
from payments.domain.earnings import EarnedCharge, EarningsEntry
from payments.domain.holds import FailureReason, PaymentHold, SavedPaymentCard


class PaymentGatewayError(Exception):
    """A payment provider operation failed."""


class PaymentDeclinedError(PaymentGatewayError):
    """The payment method was declined."""


class AuthenticationRequiredError(PaymentGatewayError):
    """The customer must authenticate before payment can proceed."""


class GatewayUnavailableError(PaymentGatewayError):
    """The provider is temporarily unavailable; retry with the same operation key."""


class PaymentIntentStatus(StrEnum):
    REQUIRES_PAYMENT_METHOD = "requires_payment_method"
    REQUIRES_CONFIRMATION = "requires_confirmation"
    REQUIRES_ACTION = "requires_action"
    PROCESSING = "processing"
    REQUIRES_CAPTURE = "requires_capture"
    CANCELED = "canceled"
    SUCCEEDED = "succeeded"


@dataclass(frozen=True)
class SetupIntentResult:
    id: str
    client_secret: str


@dataclass(frozen=True)
class PaymentIntentResult:
    id: str
    status: PaymentIntentStatus
    amount_received: int | None = None
    currency: str | None = None
    captured_at: datetime | None = None


class PaymentGatewayPort(Protocol):
    """Operations raise PaymentGatewayError subclasses, never provider SDK errors."""

    async def create_customer(self, *, user_id: str, idempotency_key: str) -> str: ...
    async def create_setup_intent(
        self, *, customer_id: str, idempotency_key: str
    ) -> SetupIntentResult: ...
    async def list_cards(self, *, customer_id: str) -> list[SavedCard]: ...
    async def authorize(
        self,
        *,
        customer_id: str,
        payment_method_id: str,
        amount_cents: int,
        currency: str,
        idempotency_key: str,
    ) -> PaymentIntentResult: ...
    async def capture(
        self, *, payment_intent_id: str, idempotency_key: str, amount_cents: int | None = None
    ) -> PaymentIntentResult: ...
    async def retrieve_payment_intent(self, *, payment_intent_id: str) -> PaymentIntentResult: ...

    async def cancel(
        self, *, payment_intent_id: str, idempotency_key: str
    ) -> PaymentIntentResult: ...

    async def detach_card(self, *, payment_method_id: str, idempotency_key: str) -> None:
        """Remove the card from its customer in the provider, not just hide it (#464)."""
        ...


class CustomerRepository(Protocol):
    async def get(self, user_id: UUID) -> Customer | None: ...

    async def update_default(self, customer: Customer, payment_method_id: str | None) -> None: ...

    async def lock(self, user_id: UUID) -> Customer:
        """Ensure a row exists and lock it until the caller's transaction ends."""
        ...

    async def save(self, customer: Customer) -> None: ...


class SavedCardLookup(Protocol):
    async def for_rider(self, rider_id: UUID) -> SavedPaymentCard | None:
        """Return the saved references, None for no card; raise on lookup failure.

        Database/provider failures must propagate, never be reported as no_card.
        """
        ...


class CardUsage(Protocol):
    """Which cards active holds need (#464). Active: scheduled or authorized, not being
    released."""

    async def needs(self, rider_id: UUID, customer_id: str, now: datetime) -> HoldsNeedingCards:
        """The customer's cards an active hold is placed (or being placed) on; whether the
        rider has an active hold that hasn't taken a card yet; and whether one of those is
        due to be placed by ``now + PLACING_SOON``."""
        ...


class HoldRepository(Protocol):
    async def schedule(self, hold: PaymentHold) -> None: ...
    async def lock(self, request_id: UUID) -> PaymentHold | None: ...
    async def save(self, hold: PaymentHold) -> None: ...
    async def due(self, now: datetime, limit: int = 20) -> list[UUID]: ...

    async def request_release(
        self,
        request_id: UUID,
        trip_id: UUID,
        rider_id: UUID,
        driver_id: UUID,
        correlation_id: str | None,
        now: datetime,
    ) -> None: ...

    async def release_trip(
        self, trip_id: UUID, driver_id: UUID, correlation_id: str | None, now: datetime
    ) -> None: ...


class EarningsSettlement(Protocol):
    async def settle_due(self, payout_day: date, at: datetime, limit: int) -> int:
        """Mark up to ``limit`` pending entries with ``settles_on`` on or before
        ``payout_day`` as settled at ``at``; return how many. Rows another worker is
        settling are skipped, never waited for or settled twice."""
        ...


class EarningsReader(Protocol):
    async def charges_for_driver(
        self, driver_id: UUID, start: datetime | None, end: datetime | None
    ) -> list[EarnedCharge]:
        """The driver's earnings entries charged in ``[start, end)`` (None: no limit on that
        side), each with its trip's departure and direction."""
        ...


class EarningsRepository(Protocol):
    async def add(self, entry: EarningsEntry) -> bool:
        """Save the entry unless one already exists for its ``payment_id``; return whether
        it was added. A charge is never recorded twice."""
        ...


class HoldEvents(Protocol):
    async def held(self, hold: PaymentHold) -> None: ...

    async def released(self, hold: PaymentHold) -> None: ...
    async def failed(self, hold: PaymentHold, reason: FailureReason) -> None: ...

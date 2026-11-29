"""Which cards active holds need, and removing cards at the same time, with a real
database (#464)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import pytest
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from payments.adapters.api.cards import CardOperations
from payments.adapters.persistence.card_usage import SQLAlchemyCardUsage
from payments.adapters.persistence.tables import customers, payment_holds
from payments.application.cards import CardInUseError
from payments.application.ports import PaymentGatewayPort
from payments.domain.cards import HoldsNeedingCards, SavedCard
from payments.testing import FakeGateway

NOW = datetime.now(UTC)
NEXT_WEEK = NOW + timedelta(days=7)
OLD = SavedCard("pm_old", "visa", "4242", 12, 2030, 1)
NEW = SavedCard("pm_new", "mastercard", "4444", 1, 2031, 2)


@pytest.fixture
async def sessions(payments_database: str):
    engine = create_async_engine(payments_database, hide_parameters=True)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


async def hold(
    sessions: async_sessionmaker[AsyncSession],
    rider: UUID,
    *,
    status: str,
    customer: str | None = None,
    card: str | None = None,
    releasing: bool = False,
    authorize_at: datetime = NOW,
    retry_at: datetime | None = NOW,
) -> None:
    async with sessions() as session, session.begin():
        await session.execute(
            insert(payment_holds).values(
                request_id=uuid4(),
                trip_id=uuid4(),
                rider_id=rider,
                driver_id=uuid4(),
                amount_cents=450,
                currency="CAD",
                departure_at=NEXT_WEEK + timedelta(days=1),
                authorize_at=authorize_at,
                retry_at=retry_at,
                status=status,
                release_requested=releasing,
                customer_id=customer,
                payment_method_id=card,
            )
        )


async def needs(
    sessions: async_sessionmaker[AsyncSession], rider: UUID, customer: str
) -> HoldsNeedingCards:
    async with sessions() as session, session.begin():
        return await SQLAlchemyCardUsage(session).needs(rider, customer, NOW)


# ---------------------------------------------------------------- what holds need


async def test_scheduled_and_authorized_holds_need_their_cards(sessions) -> None:
    rider, customer = uuid4(), f"cus_{uuid4().hex}"
    await hold(sessions, rider, status="AUTHORIZED", customer=customer, card="pm_held")
    await hold(sessions, rider, status="SCHEDULED", customer=customer, card="pm_placing")

    assert await needs(sessions, rider, customer) == HoldsNeedingCards(
        held=frozenset({"pm_held", "pm_placing"})
    )


async def test_a_hold_next_week_is_unplaced_but_not_placing_soon(sessions) -> None:
    rider = uuid4()
    await hold(sessions, rider, status="SCHEDULED", authorize_at=NEXT_WEEK, retry_at=NEXT_WEEK)

    assert await needs(sessions, rider, f"cus_{uuid4().hex}") == HoldsNeedingCards(unplaced=True)


@pytest.mark.parametrize("due_in", [timedelta(0), timedelta(minutes=4), -timedelta(hours=1)])
async def test_a_hold_due_within_minutes_is_placing_soon(sessions, due_in) -> None:
    rider = uuid4()
    await hold(sessions, rider, status="SCHEDULED", authorize_at=NOW + due_in, retry_at=NOW)

    assert await needs(sessions, rider, f"cus_{uuid4().hex}") == HoldsNeedingCards(
        unplaced=True, placing_soon=True
    )


async def test_a_hold_waiting_for_an_operator_isnt_placing_soon(sessions) -> None:
    rider = uuid4()
    await hold(sessions, rider, status="SCHEDULED", retry_at=None)

    assert await needs(sessions, rider, f"cus_{uuid4().hex}") == HoldsNeedingCards(unplaced=True)


@pytest.mark.parametrize(
    ("status", "releasing"),
    [("CAPTURED", False), ("RELEASED", True), ("FAILED", False), ("AUTHORIZED", True)],
)
async def test_finished_or_releasing_holds_need_no_card(sessions, status, releasing) -> None:
    rider, customer = uuid4(), f"cus_{uuid4().hex}"
    await hold(
        sessions, rider, status=status, customer=customer, card="pm_done", releasing=releasing
    )
    await hold(sessions, rider, status=status, releasing=releasing)

    assert await needs(sessions, rider, customer) == HoldsNeedingCards()


async def test_other_riders_holds_dont_count(sessions) -> None:
    rider, customer = uuid4(), f"cus_{uuid4().hex}"
    await hold(sessions, uuid4(), status="AUTHORIZED", customer=f"cus_{uuid4().hex}", card="pm_x")
    await hold(sessions, uuid4(), status="SCHEDULED")

    assert await needs(sessions, rider, customer) == HoldsNeedingCards()


# ---------------------------------------------------------------- removals at the same time


class SlowGateway(FakeGateway):
    """Stripe takes a moment to answer, so two removals overlap: the list it returns can
    already be out of date by the time it arrives."""

    async def list_cards(self, *, customer_id: str) -> list[SavedCard]:
        cards = await super().list_cards(customer_id=customer_id)
        await asyncio.sleep(0.05)
        return cards


async def test_two_removals_at_once_cant_take_the_last_card_a_hold_needs(sessions) -> None:
    rider, customer = uuid4(), f"cus_{uuid4().hex}"
    async with sessions() as session, session.begin():
        await session.execute(insert(customers).values(user_id=rider, stripe_customer_id=customer))
    # A ride next week still has to be held: one of the two cards must stay.
    await hold(sessions, rider, status="SCHEDULED", authorize_at=NEXT_WEEK, retry_at=NEXT_WEEK)
    gateway = SlowGateway()
    gateway.cards[customer] = [OLD, NEW]
    operations = CardOperations(sessions, cast(PaymentGatewayPort, gateway), clock=lambda: NOW)

    results = await asyncio.gather(
        operations.remove(rider, "pm_old"),
        operations.remove(rider, "pm_new"),
        return_exceptions=True,
    )

    assert sorted(type(result).__name__ for result in results) == ["CardInUseError", "NoneType"]
    assert any(isinstance(result, CardInUseError) for result in results)
    assert len(gateway.detached) == 1
    assert len(gateway.cards[customer]) == 1

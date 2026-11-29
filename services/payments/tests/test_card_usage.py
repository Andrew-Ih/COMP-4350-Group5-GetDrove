"""Which cards active holds need, read from a real ``payment_holds`` table (#464)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from payments.adapters.persistence.card_usage import SQLAlchemyCardUsage
from payments.adapters.persistence.tables import payment_holds

NOW = datetime.now(UTC)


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
                departure_at=NOW + timedelta(days=1),
                authorize_at=NOW,
                status=status,
                release_requested=releasing,
                customer_id=customer,
                payment_method_id=card,
            )
        )


async def usage(sessions: async_sessionmaker[AsyncSession], customer: str, rider: UUID):
    async with sessions() as session, session.begin():
        cards = SQLAlchemyCardUsage(session)
        return await cards.held_cards(customer), await cards.has_unplaced_hold(rider)


async def test_scheduled_and_authorized_holds_need_their_cards(sessions) -> None:
    rider, customer = uuid4(), f"cus_{uuid4().hex}"
    await hold(sessions, rider, status="AUTHORIZED", customer=customer, card="pm_held")
    await hold(sessions, rider, status="SCHEDULED", customer=customer, card="pm_placing")

    assert await usage(sessions, customer, rider) == ({"pm_held", "pm_placing"}, False)


async def test_a_scheduled_hold_without_a_card_yet_is_unplaced(sessions) -> None:
    rider = uuid4()
    await hold(sessions, rider, status="SCHEDULED")

    assert await usage(sessions, f"cus_{uuid4().hex}", rider) == (set(), True)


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

    assert await usage(sessions, customer, rider) == (set(), False)


async def test_other_riders_holds_dont_count(sessions) -> None:
    rider, customer = uuid4(), f"cus_{uuid4().hex}"
    await hold(sessions, uuid4(), status="AUTHORIZED", customer=f"cus_{uuid4().hex}", card="pm_x")
    await hold(sessions, uuid4(), status="SCHEDULED")

    assert await usage(sessions, customer, rider) == (set(), False)

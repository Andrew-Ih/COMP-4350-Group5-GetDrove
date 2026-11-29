"""Earnings entries and recording them from charges (#163); no database."""

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest

from payments.application.earnings import Charge, RecordEarnings
from payments.domain.earnings import EarningsEntry, EarningsStatus, payout_date, week_start

# Summer dates: Winnipeg is UTC-5 in July whichever tz rules are installed.
WEDNESDAY = datetime(2026, 7, 8, 15, 0, tzinfo=UTC)
SUNDAY_LATE_IN_WINNIPEG = datetime(2026, 7, 13, 4, 30, tzinfo=UTC)  # Sun Jul 12, 11:30 PM
MONDAY_EARLY_IN_WINNIPEG = datetime(2026, 7, 13, 5, 30, tzinfo=UTC)  # Mon Jul 13, 12:30 AM


class MemoryEarnings:
    def __init__(self) -> None:
        self.entries: dict[UUID, EarningsEntry] = {}

    async def add(self, entry: EarningsEntry) -> bool:
        if entry.payment_id in self.entries:
            return False
        self.entries[entry.payment_id] = entry
        return True


def charge(**changes: object) -> Charge:
    base = Charge(
        payment_id=uuid4(),
        request_id=uuid4(),
        trip_id=uuid4(),
        driver_id=uuid4(),
        rider_id=uuid4(),
        amount_cents=625,
        currency="CAD",
        reason="trip_completed",
        captured_at=WEDNESDAY,
    )
    return replace(base, **changes)  # type: ignore[arg-type]


# ---------------------------------------------------------------- the payout week


def test_a_charge_is_paid_out_the_monday_after_its_week() -> None:
    assert week_start(WEDNESDAY) == date(2026, 7, 6)
    assert payout_date(WEDNESDAY) == date(2026, 7, 13)


def test_weeks_follow_winnipeg_time_not_utc() -> None:
    # Already Monday in UTC, still Sunday in Winnipeg: paid out the next day.
    assert payout_date(SUNDAY_LATE_IN_WINNIPEG) == date(2026, 7, 13)
    # Just after midnight on Monday in Winnipeg: the new week, paid out a week later.
    assert payout_date(MONDAY_EARLY_IN_WINNIPEG) == date(2026, 7, 20)


# ---------------------------------------------------------------- an entry


def test_a_new_entry_is_pending_until_its_payout() -> None:
    entry = EarningsEntry.for_charge(**vars(charge()))

    assert entry.status is EarningsStatus.PENDING
    assert entry.settled_at is None
    assert entry.settles_on == date(2026, 7, 13)


@pytest.mark.parametrize(
    "changes",
    [
        {"amount_cents": 0},
        {"amount_cents": -100},
        {"currency": "USD"},
        {"captured_at": datetime(2026, 7, 8, 15, 0)},  # no time zone
    ],
)
def test_an_entry_needs_a_positive_cad_amount_and_an_aware_time(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        EarningsEntry.for_charge(**{**vars(charge()), **changes})


def test_settled_and_settled_at_go_together() -> None:
    entry = EarningsEntry.for_charge(**vars(charge()))

    with pytest.raises(ValueError):
        replace(entry, status=EarningsStatus.SETTLED)
    with pytest.raises(ValueError):
        replace(entry, settled_at=WEDNESDAY)
    settled = replace(entry, status=EarningsStatus.SETTLED, settled_at=WEDNESDAY)
    assert settled.status is EarningsStatus.SETTLED


# ---------------------------------------------------------------- recording a charge


async def test_each_charge_becomes_one_pending_entry_for_the_driver() -> None:
    earnings = MemoryEarnings()
    paid = charge(reason="no_show", amount_cents=300)

    assert await RecordEarnings(earnings)(paid) is True

    [entry] = earnings.entries.values()
    assert (entry.payment_id, entry.driver_id, entry.trip_id) == (
        paid.payment_id,
        paid.driver_id,
        paid.trip_id,
    )
    assert (entry.amount_cents, entry.reason) == (300, "no_show")
    assert entry.status is EarningsStatus.PENDING


async def test_the_same_charge_reported_again_is_not_recorded_twice() -> None:
    earnings = MemoryEarnings()
    paid = charge()

    assert await RecordEarnings(earnings)(paid) is True
    assert await RecordEarnings(earnings)(paid) is False

    assert len(earnings.entries) == 1


async def test_a_charge_of_nothing_earns_nothing() -> None:
    earnings = MemoryEarnings()

    assert await RecordEarnings(earnings)(charge(amount_cents=0)) is False

    assert earnings.entries == {}

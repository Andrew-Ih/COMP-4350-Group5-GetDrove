"""A driver's earnings: totals, weeks, trips and paging (#164); no database."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from common_web.errors import InvalidInputError
from payments.application.earnings import DriverEarnings, Term
from payments.domain.earnings import (
    EarnedCharge,
    EarningsStatus,
    Period,
    by_trip,
    summarize,
)

# Summer dates: Winnipeg is UTC-5 in July whichever tz rules are installed.
TERM = Term("Summer term 2026", date(2026, 7, 6), date(2026, 7, 31))  # Mon Jul 6 to Fri Jul 31
TERM_PERIOD = Period("term", TERM.label, TERM.starts_on, TERM.ends_on)
TODAY = date(2026, 7, 22)  # a Wednesday, in the week of Jul 20
NOW = datetime(2026, 7, 22, 17, 0, tzinfo=UTC)
TRIP_A, TRIP_B = uuid4(), uuid4()


def charge(
    trip: UUID = TRIP_A,
    cents: int = 500,
    captured: datetime = datetime(2026, 7, 8, 15, 0, tzinfo=UTC),  # Wed, week of Jul 6
    *,
    settled: bool = False,
    departure: datetime | None = None,
    direction: str = "to_campus",
) -> EarnedCharge:
    return EarnedCharge(
        trip_id=trip,
        amount_cents=cents,
        status=EarningsStatus.SETTLED if settled else EarningsStatus.PENDING,
        settles_on=date(2026, 7, 13),
        captured_at=captured,
        departure_at=departure or captured - timedelta(minutes=40),
        direction=direction,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------- totals


def test_totals_count_pending_and_settled_trips_and_seats() -> None:
    charges = [
        charge(TRIP_A, 500, settled=True),
        charge(TRIP_A, 450, settled=True),
        charge(TRIP_B, 600, captured=datetime(2026, 7, 15, 15, 0, tzinfo=UTC)),
    ]

    summary = summarize(charges, TERM_PERIOD, TODAY)

    assert (summary.total_cents, summary.pending_cents, summary.settled_cents) == (1550, 600, 950)
    assert (summary.trip_count, summary.seat_count, summary.pending_trip_count) == (2, 3, 1)
    assert summary.next_payout_on == date(2026, 7, 13)


def test_a_student_who_never_drove_gets_zeros() -> None:
    summary = summarize([], TERM_PERIOD, TODAY)

    assert (summary.total_cents, summary.trip_count, summary.seat_count) == (0, 0, 0)
    assert summary.next_payout_on is None


def test_next_payout_is_the_earliest_pending_one() -> None:
    later = charge()
    sooner = charge(cents=300)
    later = EarnedCharge(**{**vars(later), "settles_on": date(2026, 7, 20)})

    assert summarize([later, sooner], TERM_PERIOD, TODAY).next_payout_on == date(2026, 7, 13)


# ---------------------------------------------------------------- weeks for the chart


def test_term_weeks_run_from_the_terms_first_week_to_this_one_with_zeros() -> None:
    weeks = summarize([charge(cents=500), charge(cents=200)], TERM_PERIOD, TODAY).weeks

    assert weeks == [(date(2026, 7, 6), 700), (date(2026, 7, 13), 0), (date(2026, 7, 20), 0)]


def test_term_weeks_stop_at_the_end_of_the_term() -> None:
    after_term = date(2026, 8, 20)

    weeks = summarize([], TERM_PERIOD, after_term).weeks

    assert weeks[0][0] == date(2026, 7, 6)
    assert weeks[-1][0] == date(2026, 7, 27)  # the week Fri Jul 31 is in


def test_before_the_term_starts_there_are_no_weeks() -> None:
    assert summarize([], TERM_PERIOD, date(2026, 6, 30)).weeks == []


def test_all_time_weeks_start_at_the_first_charge() -> None:
    period = Period("all", "All time")
    first = charge(captured=datetime(2026, 7, 15, 15, 0, tzinfo=UTC))

    assert summarize([first], period, TODAY).weeks == [
        (date(2026, 7, 13), 500),
        (date(2026, 7, 20), 0),
    ]
    assert summarize([], period, TODAY).weeks == []


def test_a_charge_late_on_sunday_counts_in_that_week_in_winnipeg() -> None:
    sunday_night = datetime(2026, 7, 13, 4, 30, tzinfo=UTC)  # Sun Jul 12, 11:30 PM

    weeks = summarize([charge(captured=sunday_night)], TERM_PERIOD, TODAY).weeks

    assert weeks[0] == (date(2026, 7, 6), 500)


def test_the_term_counts_whole_days_in_winnipeg() -> None:
    start, end = TERM_PERIOD.bounds()

    assert start == datetime(2026, 7, 6, 5, 0, tzinfo=UTC)  # midnight in Winnipeg
    assert end == datetime(2026, 8, 1, 5, 0, tzinfo=UTC)  # the day after the last
    assert Period("all", "All time").bounds() == (None, None)


# ---------------------------------------------------------------- per trip


def test_one_row_per_trip_most_recent_first() -> None:
    older = datetime(2026, 7, 8, 12, 0, tzinfo=UTC)
    newer = datetime(2026, 7, 15, 12, 0, tzinfo=UTC)
    charges = [
        charge(TRIP_A, 500, departure=older, settled=True),
        charge(TRIP_A, 450, departure=older, settled=True),
        charge(TRIP_B, 600, departure=newer, direction="from_campus"),
    ]

    rows = by_trip(charges)

    assert [row.trip_id for row in rows] == [TRIP_B, TRIP_A]
    assert (rows[0].rider_count, rows[0].amount_cents, rows[0].direction) == (
        1,
        600,
        "from_campus",
    )
    assert (rows[0].status, rows[0].settles_on) == ("pending", date(2026, 7, 13))
    assert (rows[1].rider_count, rows[1].amount_cents) == (2, 950)
    assert (rows[1].status, rows[1].settles_on) == ("settled", None)


def test_a_trip_is_pending_while_any_charge_is() -> None:
    rows = by_trip([charge(settled=True), charge()])

    assert rows[0].status == "pending"


# ---------------------------------------------------------------- paging


class MemoryCharges:
    def __init__(self, charges: list[EarnedCharge]) -> None:
        self.charges = charges
        self.asked: list[tuple[UUID, datetime | None, datetime | None]] = []

    async def charges_for_driver(
        self, driver_id: UUID, start: datetime | None, end: datetime | None
    ) -> list[EarnedCharge]:
        self.asked.append((driver_id, start, end))
        return self.charges


def trips(count: int) -> list[EarnedCharge]:
    base = datetime(2026, 7, 8, 12, 0, tzinfo=UTC)
    return [charge(uuid4(), departure=base + timedelta(hours=i)) for i in range(count)]


async def test_pages_follow_on_without_repeating_or_skipping() -> None:
    earnings = DriverEarnings(MemoryCharges(trips(5)), TERM, lambda: NOW)
    driver = uuid4()

    first, cursor = await earnings.trips(driver, "term", 2, None)
    second, cursor2 = await earnings.trips(driver, "term", 2, cursor)
    third, end = await earnings.trips(driver, "term", 2, cursor2)

    seen = [row.trip_id for row in first + second + third]
    assert len(seen) == len(set(seen)) == 5
    assert [len(first), len(second), len(third)] == [2, 2, 1]
    assert end is None


async def test_a_page_that_fits_has_no_next_cursor() -> None:
    earnings = DriverEarnings(MemoryCharges(trips(2)), TERM, lambda: NOW)

    _, cursor = await earnings.trips(uuid4(), "term", 2, None)

    assert cursor is None


@pytest.mark.parametrize("cursor", ["not-base64!", "aGVsbG8", "bm90LWEtZGF0ZXxub3QtYS11dWlk"])
async def test_a_cursor_we_didnt_give_out_is_invalid_input(cursor: str) -> None:
    earnings = DriverEarnings(MemoryCharges([]), TERM, lambda: NOW)

    with pytest.raises(InvalidInputError):
        await earnings.trips(uuid4(), "term", 20, cursor)


async def test_term_asks_for_the_terms_charges_and_all_time_for_everything() -> None:
    charges = MemoryCharges([])
    earnings = DriverEarnings(charges, TERM, lambda: NOW)
    driver = uuid4()

    term = await earnings.summary(driver, "term")
    everything = await earnings.summary(driver, "all")

    assert charges.asked == [(driver, *TERM_PERIOD.bounds()), (driver, None, None)]
    assert (term.period.label, term.period.starts_on) == ("Summer term 2026", TERM.starts_on)
    assert (everything.period.kind, everything.period.starts_on) == ("all", None)

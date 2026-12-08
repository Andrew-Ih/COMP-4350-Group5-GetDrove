"""A driver's late cancellations (#134): one per late cancellation, shown on their profile."""

from accounts.application.late_cancellations import RecordDriverLateCancellation
from accounts.application.profiles import GetPublicProfile
from accounts.domain.email import Email
from accounts.domain.reputation import Reputation
from accounts.domain.user import User
from accounts.testing import FakeClock, FakeUnitOfWork


async def test_each_late_cancellation_adds_one_and_keeps_the_other_numbers() -> None:
    uow = FakeUnitOfWork()
    driver = User.register(Email.parse("late@myumanitoba.ca"), "unused", "Maya", "Test")
    await uow.users.add(driver)
    uow.reputation.rows[driver.id] = Reputation(driver.id, trip_count=6, no_show_count=1)

    record = RecordDriverLateCancellation(uow.reputation)
    await record(driver.id)
    await record(driver.id)

    assert uow.reputation.rows[driver.id] == Reputation(
        driver.id, trip_count=6, no_show_count=1, late_cancellation_count=2
    )


async def test_a_first_late_cancellation_shows_on_the_profile() -> None:
    uow = FakeUnitOfWork()
    driver = User.register(Email.parse("firstlate@myumanitoba.ca"), "unused", "Tomas", "Test")
    await uow.users.add(driver)

    await RecordDriverLateCancellation(uow.reputation)(driver.id)

    summary = await GetPublicProfile(uow, FakeClock())(driver.id)
    assert summary.reputation.late_cancellation_count == 1
    assert summary.reputation.no_show_count == 0

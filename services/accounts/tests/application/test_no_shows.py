"""A rider's no-show count (#170): one per no-show, shown on their profile."""

from accounts.application.no_shows import RecordRiderNoShow
from accounts.application.profiles import GetPublicProfile
from accounts.domain.email import Email
from accounts.domain.reputation import Reputation
from accounts.domain.user import User
from accounts.testing import FakeClock, FakeUnitOfWork


async def test_each_no_show_adds_one_and_keeps_the_other_numbers() -> None:
    uow = FakeUnitOfWork()
    rider = User.register(Email.parse("noshow@myumanitoba.ca"), "unused", "Noah", "Test")
    await uow.users.add(rider)
    uow.reputation.rows[rider.id] = Reputation(rider.id, rating_sum=9, rating_count=2, trip_count=4)

    record = RecordRiderNoShow(uow.reputation)
    await record(rider.id)
    await record(rider.id)

    assert uow.reputation.rows[rider.id] == Reputation(
        rider.id, rating_sum=9, rating_count=2, trip_count=4, no_show_count=2
    )


async def test_a_first_no_show_starts_the_count_at_one() -> None:
    uow = FakeUnitOfWork()
    rider = User.register(Email.parse("first@myumanitoba.ca"), "unused", "Owen", "Test")
    await uow.users.add(rider)

    await RecordRiderNoShow(uow.reputation)(rider.id)

    summary = await GetPublicProfile(uow, FakeClock())(rider.id)
    assert summary.reputation.no_show_count == 1

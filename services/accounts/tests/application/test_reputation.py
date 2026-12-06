"""Reputation aggregation reuses the clock-aware rating source (#168)."""

from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from accounts.application.profiles import GetPublicProfile, LookUpUsers
from accounts.application.ratings import RecordTripCompletion, SubmitRating
from accounts.domain.email import Email
from accounts.domain.ratings import CompletedTrip
from accounts.domain.reputation import Reputation
from accounts.domain.user import User
from accounts.testing import FIXED_NOW, FakeClock, FakeUnitOfWork


@pytest.fixture
async def context():
    uow, clock = FakeUnitOfWork(), FakeClock()
    users = [
        User.register(Email.parse(f"reputation{i}@myumanitoba.ca"), "unused", f"Person{i}", "Test")
        for i in range(4)
    ]
    for user in users:
        await uow.users.add(user)
    trip = CompletedTrip(
        uuid4(), users[0].id, (users[1].id, users[2].id), FIXED_NOW, FIXED_NOW, "to_campus"
    )
    await RecordTripCompletion(uow.ratings, uow.reputation)(trip)
    return uow, clock, users, trip


async def test_hidden_then_reciprocal_ratings_refresh_both_parties_but_not_siblings(context):
    uow, clock, users, trip = context
    submit = SubmitRating(uow, clock)
    await submit(users[0].id, trip.trip_id, users[1].id, 5, "Private")
    await submit(users[0].id, trip.trip_id, users[2].id, 1, None)
    assert uow.reputation.rows[users[1].id].rating is None
    clock.current += timedelta(hours=1)
    await submit(users[1].id, trip.trip_id, users[0].id, 3, None)
    assert uow.reputation.rows[users[0].id].rating == 3
    assert uow.reputation.rows[users[1].id].rating == 5
    assert uow.reputation.rows[users[2].id].rating_count == 0
    found = await LookUpUsers(uow, clock)([u.id for u in users])
    assert [p.reputation.trip_count for p in found] == [1, 1, 1, 0]


@pytest.mark.parametrize(
    "delta,expected", [(timedelta(hours=72, microseconds=-1), None), (timedelta(hours=72), 4.0)]
)
async def test_profile_refresh_releases_by_time_without_another_submission(
    context, delta, expected
):
    uow, clock, users, trip = context
    await SubmitRating(uow, clock)(users[0].id, trip.trip_id, users[1].id, 4, None)
    clock.current = trip.completed_at + delta
    summary = await GetPublicProfile(uow, clock)(users[1].id)
    assert summary.reputation.rating == expected
    assert uow.reputation.rows[users[1].id] == summary.reputation
    assert summary.reputation.trip_count == 1


async def test_late_submission_is_in_stored_totals_immediately(context):
    uow, clock, users, trip = context
    clock.current += timedelta(days=4)
    result = await SubmitRating(uow, clock)(users[0].id, trip.trip_id, users[1].id, 2, None)
    assert result.visible_from == clock.now()
    assert uow.reputation.rows[users[1].id].rating == 2


async def test_refresh_preserves_counts_and_replaces_stale_rating_totals(context):
    uow, clock, users, _ = context
    uow.reputation.rows[users[1].id] = Reputation(
        users[1].id, rating_sum=5, rating_count=1, trip_count=9, no_show_count=2
    )
    summary = await GetPublicProfile(uow, clock)(users[1].id)
    assert summary.reputation == Reputation(users[1].id, trip_count=9, no_show_count=2)


async def test_new_events_for_same_trip_count_separately_without_reopening_windows(context):
    uow, _clock, users, trip = context
    record = RecordTripCompletion(uow.ratings, uow.reputation)
    await record(trip)  # another distinct event; transport deduplication is tested in PostgreSQL
    assert [uow.reputation.rows[u.id].trip_count for u in users[:3]] == [2, 2, 2]
    assert len(uow.ratings.windows) == 2
    historical = replace(trip, trip_id=uuid4(), direction=None, rider_ids=(users[1].id,))
    await record(historical)
    assert uow.reputation.rows[users[0].id].trip_count == 3
    assert uow.reputation.rows[users[1].id].trip_count == 3
    assert not any(key[0] == historical.trip_id for key in uow.ratings.windows)
    await record(replace(trip, trip_id=uuid4(), rider_ids=()))
    assert uow.reputation.rows[users[0].id].trip_count == 4
    assert uow.reputation.rows[users[1].id].trip_count == 3


async def test_profile_uses_sampled_visibility_not_a_later_cache_observation(context, monkeypatch):
    uow, clock, users, trip = context
    await SubmitRating(uow, clock)(users[0].id, trip.trip_id, users[1].id, 4, None)
    original = uow.reputation.get_many
    calls = 0

    async def advanced_cache(ids):
        nonlocal calls
        calls += 1
        if calls == 2:
            # Another observation can advance the cache between the optimistic
            # check and loading counters. It must not replace this read's totals.
            uow.reputation.rows[users[1].id] = replace(
                uow.reputation.rows[users[1].id], rating_sum=4, rating_count=1
            )
        return await original(ids)

    monkeypatch.setattr(uow.reputation, "get_many", advanced_cache)
    summary = await GetPublicProfile(uow, clock)(users[1].id)
    assert summary.reputation.rating is None and summary.reputation.rating_count == 0
    assert summary.reputation.trip_count == 1
    assert uow.reputation.rows[users[1].id].rating_count == 1

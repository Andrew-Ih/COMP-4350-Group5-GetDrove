"""Pair eligibility, exact clock boundaries and application orchestration (#167)."""

from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from accounts.application.ratings import ListPendingRatings, RecordTripCompletion, SubmitRating
from accounts.domain.email import Email
from accounts.domain.ratings import (
    AlreadyRatedError,
    CannotRateSelfError,
    CompletedTrip,
    NotOnTripError,
    Rating,
    RatingClosedError,
    RatingWindow,
    TripNotCompletedError,
)
from accounts.domain.user import User
from accounts.testing import FIXED_NOW, FakeClock, FakeUnitOfWork
from common_web import InvalidInputError


@pytest.fixture
async def setup():
    uow, clock = FakeUnitOfWork(), FakeClock()
    people = [
        User.register(Email.parse(f"person{i}@myumanitoba.ca"), "hash", f"Name{i}", "Test")
        for i in range(4)
    ]
    for person in people:
        await uow.users.add(person)
    driver, rider, other, outsider = people
    trip = CompletedTrip(
        uuid4(),
        driver.id,
        (rider.id, other.id),
        FIXED_NOW - timedelta(hours=1),
        FIXED_NOW,
        "to_campus",
    )
    await RecordTripCompletion(uow.ratings, uow.reputation)(trip)
    return uow, clock, trip, outsider.id


@pytest.mark.parametrize("pair", ["driver", "rider", "other"])
async def test_completed_participants_can_rate_only_their_driver_rider_pair(setup, pair):
    uow, clock, trip, _outsider = setup
    rater, ratee = (
        (trip.driver_id, trip.rider_ids[0])
        if pair == "driver"
        else (trip.rider_ids[pair == "other"], trip.driver_id)
    )
    result = await SubmitRating(uow, clock)(rater, trip.trip_id, ratee, 5, "Thanks")
    assert result.visible_from is None
    assert uow.committed
    assert all(p.ratee_id != ratee for p in await ListPendingRatings(uow, clock)(rater))


@pytest.mark.parametrize("pair", ["outsider", "no_show", "rider_to_rider"])
async def test_ineligible_pairs_are_rejected(setup, pair):
    uow, clock, trip, outsider = setup
    rater, ratee = {
        "outsider": (outsider, trip.driver_id),
        "no_show": (trip.driver_id, outsider),
        "rider_to_rider": trip.rider_ids,
    }[pair]
    with pytest.raises(NotOnTripError):
        await SubmitRating(uow, clock)(rater, trip.trip_id, ratee, 4, None)
    assert not uow.committed and not uow.ratings.rows


async def test_self_missing_completion_and_duplicates_have_contract_errors(setup):
    uow, clock, trip, _ = setup
    submit = SubmitRating(uow, clock)
    with pytest.raises(CannotRateSelfError):
        await submit(trip.driver_id, trip.trip_id, trip.driver_id, 5, None)
    with pytest.raises(TripNotCompletedError):
        await submit(trip.driver_id, uuid4(), trip.rider_ids[0], 5, None)
    await submit(trip.driver_id, trip.trip_id, trip.rider_ids[0], 5, None)
    with pytest.raises(AlreadyRatedError):
        await submit(trip.driver_id, trip.trip_id, trip.rider_ids[0], 2, "Changed")
    assert len(uow.ratings.rows) == 1


@pytest.mark.parametrize(
    "delta,accepted",
    [
        (timedelta(microseconds=-1), False),
        (timedelta(), True),
        (timedelta(days=7, microseconds=-1), True),
        (timedelta(days=7), False),
        (timedelta(days=8), False),
    ],
)
async def test_exclusive_submission_window(setup, delta, accepted):
    uow, clock, trip, _ = setup
    clock.current = trip.completed_at + delta
    if accepted:
        await SubmitRating(uow, clock)(trip.driver_id, trip.trip_id, trip.rider_ids[0], 1, None)
    else:
        with pytest.raises(TripNotCompletedError if delta < timedelta() else RatingClosedError):
            await SubmitRating(uow, clock)(trip.driver_id, trip.trip_id, trip.rider_ids[0], 1, None)
        assert not uow.committed


async def test_pair_visibility_is_independent_and_does_not_leak_other_submission(setup):
    uow, clock, trip, _ = setup
    first, second = trip.rider_ids
    submit = SubmitRating(uow, clock)
    await submit(trip.driver_id, trip.trip_id, first, 5, "Private")
    await submit(trip.driver_id, trip.trip_id, second, 1, "Also private")
    # Their own pending prompts reveal neither the other party's comment nor submission.
    assert len(await ListPendingRatings(uow, clock)(first)) == 1
    clock.current += timedelta(hours=1)
    result = await submit(first, trip.trip_id, trip.driver_id, 3, None)
    assert result.visible_from == clock.now()
    visible = await uow.ratings.visible_received([trip.driver_id, first, second], clock.now())
    assert {(r.rater_id, r.ratee_id) for r in visible} == {
        (first, trip.driver_id),
        (trip.driver_id, first),
    }
    assert uow.ratings.windows[trip.trip_id, second].reveals_at == trip.completed_at + timedelta(
        hours=72
    )


@pytest.mark.parametrize(
    "offset,visible",
    [
        (timedelta(hours=72, microseconds=-1), False),
        (timedelta(hours=72), True),
        (timedelta(days=4), True),
    ],
)
async def test_time_release_needs_no_further_submission(setup, offset, visible):
    uow, clock, trip, _ = setup
    await SubmitRating(uow, clock)(trip.driver_id, trip.trip_id, trip.rider_ids[0], 4, None)
    clock.current += offset
    assert bool(await uow.ratings.visible_received([trip.rider_ids[0]], clock.now())) is visible


async def test_late_submission_is_immediately_visible_but_not_backdated(setup):
    uow, clock, trip, _ = setup
    clock.current += timedelta(days=4)
    result = await SubmitRating(uow, clock)(
        trip.driver_id, trip.trip_id, trip.rider_ids[0], 5, None
    )
    assert result.visible_from == clock.now()
    assert (
        await uow.ratings.visible_received(
            [trip.rider_ids[0]], clock.now() - timedelta(microseconds=1)
        )
        == []
    )


async def test_replay_cannot_extend_windows_or_backfill_historical_direction(setup):
    uow, clock, trip, _ = setup
    historical = replace(trip, trip_id=uuid4(), direction=None)
    await RecordTripCompletion(uow.ratings, uow.reputation)(historical)
    await RecordTripCompletion(uow.ratings, uow.reputation)(
        replace(historical, direction="from_campus", completed_at=clock.now() + timedelta(days=1)),
    )
    assert await uow.ratings.completion(historical.trip_id) == historical
    assert {p.trip_id for p in await ListPendingRatings(uow, clock)(trip.driver_id)} == {
        trip.trip_id
    }
    assert (historical.trip_id, trip.rider_ids[0]) not in uow.ratings.windows


@pytest.mark.parametrize("stars", [0, 6, -1, True, 1.5, "5"])
def test_invalid_stars_are_rejected(stars):
    with pytest.raises(InvalidInputError):
        Rating(uuid4(), uuid4(), uuid4(), stars, None, FIXED_NOW)


def test_comment_limit_and_visibility_before_creation():
    with pytest.raises(InvalidInputError):
        Rating(uuid4(), uuid4(), uuid4(), 5, "x" * 501, FIXED_NOW)
    trip = CompletedTrip(uuid4(), uuid4(), (), FIXED_NOW, FIXED_NOW, None)
    rating = Rating(trip.trip_id, trip.driver_id, uuid4(), 5, None, FIXED_NOW + timedelta(days=4))
    assert (
        rating.visible_from(RatingWindow.open(trip, rating.ratee_id), FIXED_NOW + timedelta(days=3))
        is None
    )


async def test_completion_without_picked_up_riders_is_retained_without_rating_prompts(setup):
    uow, clock, trip, _ = setup
    empty = replace(trip, trip_id=uuid4(), rider_ids=())
    await RecordTripCompletion(uow.ratings, uow.reputation)(empty)
    assert await uow.ratings.completion(empty.trip_id) == empty
    assert all(
        p.trip_id != empty.trip_id for p in await ListPendingRatings(uow, clock)(trip.driver_id)
    )


@pytest.mark.parametrize(
    "case,error",
    [
        ("driver", RatingClosedError),
        ("rider", RatingClosedError),
        ("outsider", NotOnTripError),
        ("no_show", NotOnTripError),
        ("riders", NotOnTripError),
        ("driver_self", CannotRateSelfError),
        ("rider_self", CannotRateSelfError),
    ],
)
async def test_historical_completion_errors_preserve_eligibility_and_self_validation(
    setup, case, error
):
    uow, clock, trip, outsider = setup
    historical = replace(trip, trip_id=uuid4(), direction=None)
    await RecordTripCompletion(uow.ratings, uow.reputation)(historical)
    rater, ratee = {
        "driver": (trip.driver_id, trip.rider_ids[0]),
        "rider": (trip.rider_ids[0], trip.driver_id),
        "outsider": (outsider, trip.driver_id),
        "no_show": (trip.driver_id, outsider),
        "riders": trip.rider_ids,
        "driver_self": (trip.driver_id, trip.driver_id),
        "rider_self": (trip.rider_ids[0], trip.rider_ids[0]),
    }[case]
    with pytest.raises(error):
        await SubmitRating(uow, clock)(rater, historical.trip_id, ratee, 4, None)
    assert not uow.committed and not uow.ratings.rows
    assert not any(key[0] == historical.trip_id for key in uow.ratings.windows)
    assert all(p.trip_id != historical.trip_id for p in await ListPendingRatings(uow, clock)(rater))

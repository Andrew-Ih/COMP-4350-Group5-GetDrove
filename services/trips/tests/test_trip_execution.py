"""Domain transition matrix for trips and passengers (#156)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from trips.domain.entities import Trip
from trips.domain.errors import NotTripDriverError
from trips.domain.trip_execution import (
    PassengerAlreadyMarkedError,
    PassengersNotMarkedError,
    PassengerStatus,
    TooEarlyToStartError,
    TripNotInProgressError,
    TripNotStartableError,
    TripPassenger,
)
from trips.domain.values import Direction, Location, TripStatus

NOW = datetime(2026, 12, 1, 14, tzinfo=UTC)


def trip() -> Trip:
    return Trip.create(
        uuid4(),
        Direction.TO_CAMPUS,
        Location("Private", 49.8, -97.1),
        NOW + timedelta(minutes=30),
        900,
        6000,
        3,
    )


def passenger() -> TripPassenger:
    return TripPassenger(uuid4(), uuid4(), uuid4(), "Pickup", 1)


@pytest.mark.parametrize("offset", [0, 1, 1800, 86400])
def test_start_at_boundary_and_late(offset: int) -> None:
    t = trip()
    at = NOW + timedelta(seconds=offset)
    t.start(t.driver_id, at)
    assert t.status is TripStatus.IN_PROGRESS
    assert t.started_at == at


def test_start_one_microsecond_too_early() -> None:
    t = trip()
    with pytest.raises(TooEarlyToStartError):
        t.start(t.driver_id, NOW - timedelta(microseconds=1))
    assert t.status is TripStatus.SCHEDULED


@pytest.mark.parametrize(
    "status", [TripStatus.IN_PROGRESS, TripStatus.COMPLETED, TripStatus.CANCELLED]
)
def test_start_rejects_every_other_state(status: TripStatus) -> None:
    t = trip()
    t.status = status
    with pytest.raises(TripNotStartableError):
        t.start(t.driver_id, NOW)


@pytest.mark.parametrize("status", list(TripStatus))
def test_only_driver_can_start_or_complete(status: TripStatus) -> None:
    t = trip()
    t.status = status
    with pytest.raises(NotTripDriverError):
        t.start(uuid4(), NOW)
    with pytest.raises(NotTripDriverError):
        t.complete(uuid4(), [], NOW)


@pytest.mark.parametrize("outcome", [PassengerStatus.PICKED_UP, PassengerStatus.NO_SHOW])
def test_passenger_marking_is_irreversible(outcome: PassengerStatus) -> None:
    p = passenger()
    p.mark(outcome, NOW)
    assert p.status is outcome and p.marked_at == NOW
    for next_outcome in (PassengerStatus.PICKED_UP, PassengerStatus.NO_SHOW):
        with pytest.raises(PassengerAlreadyMarkedError):
            p.mark(next_outcome, NOW)


def test_waiting_is_not_an_outcome() -> None:
    with pytest.raises(ValueError):
        passenger().mark(PassengerStatus.WAITING, NOW)


@pytest.mark.parametrize(
    "status", [TripStatus.SCHEDULED, TripStatus.COMPLETED, TripStatus.CANCELLED]
)
def test_complete_requires_in_progress(status: TripStatus) -> None:
    t = trip()
    t.status = status
    with pytest.raises(TripNotInProgressError):
        t.complete(t.driver_id, [], NOW)


def test_complete_requires_every_passenger_accounted_for() -> None:
    t = trip()
    t.start(t.driver_id, NOW)
    picked_up, waiting = passenger(), passenger()
    picked_up.mark(PassengerStatus.PICKED_UP, NOW)
    with pytest.raises(PassengersNotMarkedError):
        t.complete(t.driver_id, [picked_up, waiting], NOW)
    waiting.mark(PassengerStatus.NO_SHOW, NOW)
    t.complete(t.driver_id, [picked_up, waiting], NOW)
    assert t.status is TripStatus.COMPLETED and t.completed_at == NOW


def test_empty_roster_can_complete() -> None:
    t = trip()
    t.start(t.driver_id, NOW)
    t.complete(t.driver_id, [], NOW)
    assert t.status is TripStatus.COMPLETED


def test_legacy_in_progress_requires_reconciliation() -> None:
    t = trip()
    t.status = TripStatus.IN_PROGRESS
    with pytest.raises(TripNotInProgressError, match="reconciliation"):
        t.require_in_progress()
    with pytest.raises(TripNotInProgressError, match="reconciliation"):
        t.complete(t.driver_id, [], NOW)

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from trips.domain.entities import Trip
from trips.domain.values import CAMPUS, Direction, Location, TripStatus


@pytest.fixture
def place() -> Location:
    return Location(
        label="Pembina Highway",
        lat=49.82,
        lng=-97.15,
    )


def test_create_trip_to_campus(place: Location) -> None:
    departure = datetime(2026, 10, 20, 8, 0, tzinfo=UTC)

    trip = Trip.create(
        driver_id=uuid4(),
        direction=Direction.TO_CAMPUS,
        place=place,
        departure_at=departure,
        duration_seconds=900,
        distance_meters=6000,
        seats_total=3,
    )

    assert trip.origin == place
    assert trip.destination == CAMPUS
    assert trip.estimated_arrival_at == departure + timedelta(minutes=15)
    assert trip.seats_total == 3
    assert trip.seats_available == 3
    assert trip.status == TripStatus.SCHEDULED


def test_create_trip_from_campus(place: Location) -> None:
    trip = Trip.create(
        driver_id=uuid4(),
        direction=Direction.FROM_CAMPUS,
        place=place,
        departure_at=datetime(2026, 10, 20, 8, 0, tzinfo=UTC),
        duration_seconds=900,
        distance_meters=6000,
        seats_total=2,
    )

    assert trip.origin == CAMPUS
    assert trip.destination == place


@pytest.mark.parametrize("seats", [0, -1, 7])
def test_reject_invalid_seats(place: Location, seats: int) -> None:
    with pytest.raises(ValueError, match="Seats must be between 1 and 6"):
        Trip.create(
            driver_id=uuid4(),
            direction=Direction.TO_CAMPUS,
            place=place,
            departure_at=datetime(2026, 10, 20, 8, 0, tzinfo=UTC),
            duration_seconds=900,
            distance_meters=6000,
            seats_total=seats,
        )


@pytest.mark.parametrize(
    ("duration", "distance"),
    [(-1, 6000), (900, -1)],
)
def test_reject_negative_route_values(
    place: Location,
    duration: int,
    distance: int,
) -> None:
    with pytest.raises(ValueError):
        Trip.create(
            driver_id=uuid4(),
            direction=Direction.TO_CAMPUS,
            place=place,
            departure_at=datetime(2026, 10, 20, 8, 0, tzinfo=UTC),
            duration_seconds=duration,
            distance_meters=distance,
            seats_total=3,
        )


def test_reject_naive_departure(place: Location) -> None:
    with pytest.raises(ValueError, match="timezone"):
        Trip.create(
            driver_id=uuid4(),
            direction=Direction.TO_CAMPUS,
            place=place,
            departure_at=datetime(2026, 10, 20, 8, 0),
            duration_seconds=900,
            distance_meters=6000,
            seats_total=3,
        )


# The rules a trip keeps however it's built, e.g. loaded from the database rather than
# Trip.create (#437). replace() builds a new Trip, so each rule is checked again.
@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"seats_available": 4}, "Invalid seat availability"),  # more free seats than seats
        ({"seats_available": -1}, "Invalid seat availability"),
        ({"departure_at": datetime(2026, 10, 20, 8, 0)}, "Departure time must include a timezone"),
        (
            {"estimated_arrival_at": datetime(2026, 10, 20, 8, 15)},
            "Arrival time must include a timezone",
        ),
        (
            {"estimated_arrival_at": datetime(2026, 10, 20, 7, 59, tzinfo=UTC)},
            "Arrival cannot be before departure",
        ),
    ],
)
def test_a_trip_keeps_its_rules_however_its_built(
    place: Location, change: dict[str, object], message: str
) -> None:
    trip = Trip.create(
        driver_id=uuid4(),
        direction=Direction.TO_CAMPUS,
        place=place,
        departure_at=datetime(2026, 10, 20, 8, 0, tzinfo=UTC),
        duration_seconds=900,
        distance_meters=6000,
        seats_total=3,
    )

    with pytest.raises(ValueError, match=message):
        replace(trip, **change)  # type: ignore[arg-type]

"""The shared event contracts."""

import secrets
from datetime import UTC, datetime
from typing import ClassVar
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from events import EventEnvelope, EventPayload
from events.catalog import (
    ALL_EVENTS,
    PassengerOutcome,
    RequestAccepted,
    TripCompleted,
    UserRegistered,
    VerificationEmailRequested,
)


class LegacyTripCompleted(EventPayload):
    """The v1 payload before direction was added, to exercise an older deployed reader."""

    event_type: ClassVar[str] = "TripCompleted"
    trip_id: UUID
    driver_id: UUID
    departure_at: datetime
    completed_at: datetime
    passengers: list[PassengerOutcome]


def _legacy_completion() -> LegacyTripCompleted:
    now = datetime(2026, 12, 1, 15, tzinfo=UTC)
    return LegacyTripCompleted(
        trip_id=uuid4(),
        driver_id=uuid4(),
        departure_at=now,
        completed_at=now,
        passengers=[PassengerOutcome(request_id=uuid4(), rider_id=uuid4(), status="picked_up")],
    )


@pytest.mark.parametrize("direction", ["to_campus", "from_campus"])
def test_completion_direction_round_trips_and_older_readers_ignore_it(direction: str) -> None:
    old = _legacy_completion()
    event = TripCompleted.model_validate({**old.model_dump(), "direction": direction})
    envelope = EventEnvelope.wrap(event, producer="trips")
    received = EventEnvelope.from_json(envelope.to_json())

    assert envelope.version == 1
    assert envelope.payload["direction"] == direction
    assert received.payload_as(TripCompleted) == event
    assert received.payload_as(LegacyTripCompleted) == old


@pytest.mark.parametrize("explicit_null", [False, True])
def test_legacy_completion_has_unknown_direction_without_guessing(explicit_null: bool) -> None:
    envelope = EventEnvelope.wrap(_legacy_completion(), producer="trips")
    if explicit_null:
        envelope.payload["direction"] = None
    received = EventEnvelope.from_json(envelope.to_json()).payload_as(TripCompleted)

    assert received.direction is None
    assert received.passengers


@pytest.mark.parametrize("direction", ["sideways", "", 1])
def test_completion_rejects_unknown_directions(direction: object) -> None:
    with pytest.raises(ValidationError):
        TripCompleted.model_validate({**_legacy_completion().model_dump(), "direction": direction})


def test_user_registered_round_trips_in_camel_case() -> None:
    event = UserRegistered(
        user_id=uuid4(),
        email="ada.lovelace@myumanitoba.ca",
        first_name="Ada",
        verification_token=secrets.token_urlsafe(),
    )
    envelope = EventEnvelope.wrap(event, producer="accounts")

    assert envelope.type == "UserRegistered"
    assert envelope.version == 1
    assert set(envelope.payload) == {"userId", "email", "firstName", "verificationToken"}
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(UserRegistered) == event


def test_verification_email_requested_round_trips_in_camel_case() -> None:
    event = VerificationEmailRequested(
        user_id=uuid4(),
        email="ada.lovelace@myumanitoba.ca",
        first_name="Ada",
        verification_token=secrets.token_urlsafe(),
    )
    envelope = EventEnvelope.wrap(event, producer="accounts")

    assert envelope.type == "VerificationEmailRequested"
    assert envelope.version == 1
    assert set(envelope.payload) == {"userId", "email", "firstName", "verificationToken"}
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(VerificationEmailRequested) == (
        event
    )


def test_every_event_has_a_type_and_version() -> None:
    names = [(event.event_type, event.event_version) for event in ALL_EVENTS]

    assert len(names) == len(set(names))
    assert all(name and version >= 1 for name, version in names)


def test_request_accepted_round_trips_in_camel_case() -> None:
    """One of the Sprint 2 events (#262), with a time and money in it."""
    event = RequestAccepted(
        request_id=uuid4(),
        trip_id=uuid4(),
        rider_id=uuid4(),
        driver_id=uuid4(),
        departure_at=datetime(2026, 11, 16, 13, 10, tzinfo=UTC),
        pickup_label="Osborne St & River Ave",
        amount_cents=420,
        auto_accepted=False,
    )
    envelope = EventEnvelope.wrap(event, producer="trips")

    assert envelope.type == "RequestAccepted"
    assert set(envelope.payload) == {
        "requestId",
        "tripId",
        "riderId",
        "driverId",
        "departureAt",
        "pickupLabel",
        "direction",
        "pickupLat",
        "pickupLng",
        "amountCents",
        "currency",
        "autoAccepted",
    }
    assert envelope.payload["currency"] == "CAD"
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(RequestAccepted) == event


@pytest.mark.parametrize("direction", ["to_campus", "from_campus"])
def test_request_accepted_says_which_way_the_trip_goes(direction: str) -> None:
    """So `pickupLabel` can be told apart: pickup going to campus, drop-off leaving it (#352)."""
    event = RequestAccepted.model_validate({**_request_accepted_payload(), "direction": direction})
    envelope = EventEnvelope.wrap(event, producer="trips")

    assert envelope.payload["direction"] == direction
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(RequestAccepted) == event


def test_a_request_accepted_published_before_direction_still_reads() -> None:
    """Old events in the stream have no `direction`: a consumer replaying them gets None."""
    event = RequestAccepted.model_validate(_request_accepted_payload())

    assert event.direction is None


def test_request_accepted_carries_the_pickup_coordinates() -> None:
    """Routing plans the pickup order from them (#160); older events have none."""
    event = RequestAccepted.model_validate(
        {**_request_accepted_payload(), "pickupLat": 49.82, "pickupLng": -97.15}
    )
    envelope = EventEnvelope.wrap(event, producer="trips")

    assert (envelope.payload["pickupLat"], envelope.payload["pickupLng"]) == (49.82, -97.15)
    assert RequestAccepted.model_validate(_request_accepted_payload()).pickup_lat is None


def test_request_accepted_refuses_an_unknown_direction() -> None:
    with pytest.raises(ValidationError):
        RequestAccepted.model_validate({**_request_accepted_payload(), "direction": "sideways"})


def _request_accepted_payload() -> dict[str, object]:
    """A RequestAccepted payload as an older Trips published it: camelCase, no direction."""
    return {
        "requestId": str(uuid4()),
        "tripId": str(uuid4()),
        "riderId": str(uuid4()),
        "driverId": str(uuid4()),
        "departureAt": "2026-11-16T13:10:00Z",
        "pickupLabel": "Osborne St & River Ave",
        "amountCents": 420,
        "currency": "CAD",
        "autoAccepted": False,
    }


def test_sprint_2_events_are_in_the_catalog() -> None:
    types = {event.event_type for event in ALL_EVENTS}

    assert types >= {
        "SeatRequested",
        "RequestAccepted",
        "RequestDeclined",
        "RequestCancelled",
        "TripCancelled",
        "DriverLateCancellation",
        "DriverApproved",
        "DriverRejected",
        "PaymentHeld",
        "PaymentFailed",
        "PaymentReleased",
    }


def test_trip_completed_lists_each_riders_outcome_in_camel_case() -> None:
    """The trip-day events (#156): Payments charges the riders who were picked up (#71)."""
    from events.catalog import RiderNoShow, TripCompleted, TripStarted

    now = datetime.now(UTC)
    completed = TripCompleted(
        trip_id=uuid4(),
        driver_id=uuid4(),
        departure_at=now,
        completed_at=now,
        passengers=[
            {"request_id": uuid4(), "rider_id": uuid4(), "status": "picked_up"},
            {"request_id": uuid4(), "rider_id": uuid4(), "status": "no_show"},
        ],
    )
    envelope = EventEnvelope.wrap(completed, producer="trips")

    assert envelope.type == "TripCompleted"
    assert set(envelope.payload["passengers"][0]) == {"requestId", "riderId", "status"}
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(TripCompleted) == completed
    assert {TripStarted.event_type, RiderNoShow.event_type} == {"TripStarted", "RiderNoShow"}


def test_a_passenger_outcome_is_only_picked_up_or_no_show() -> None:
    from events.catalog import TripCompleted

    with pytest.raises(ValidationError):
        TripCompleted(
            trip_id=uuid4(),
            driver_id=uuid4(),
            departure_at=datetime.now(UTC),
            completed_at=datetime.now(UTC),
            passengers=[{"request_id": uuid4(), "rider_id": uuid4(), "status": "waiting"}],
        )


def test_payment_captured_says_why_the_rider_was_charged() -> None:
    """PaymentCaptured (#71, #155): earnings are recorded from it (#163)."""
    from events.catalog import PaymentCaptured

    event = PaymentCaptured(
        payment_id=uuid4(),
        trip_id=uuid4(),
        request_id=uuid4(),
        rider_id=uuid4(),
        driver_id=uuid4(),
        amount_cents=410,
        reason="no_show",
        captured_at=datetime.now(UTC),
    )
    envelope = EventEnvelope.wrap(event, producer="payments")

    assert envelope.payload["reason"] == "no_show"
    assert envelope.payload["currency"] == "CAD"
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(PaymentCaptured) == event


def test_user_blocked_round_trips() -> None:
    from events.catalog import UserBlocked

    event = UserBlocked(blocker_id=uuid4(), blocked_id=uuid4(), blocked_at=datetime.now(UTC))
    envelope = EventEnvelope.wrap(event, producer="accounts")

    assert set(envelope.payload) == {"blockerId", "blockedId", "blockedAt"}
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(UserBlocked) == event


def test_request_expired_round_trips_in_camel_case() -> None:
    """RequestExpired (#156, #158): the trip started before the driver answered."""
    from events.catalog import RequestExpired

    event = RequestExpired(
        request_id=uuid4(),
        trip_id=uuid4(),
        rider_id=uuid4(),
        driver_id=uuid4(),
        reason="trip_started",
        expired_at=datetime.now(UTC),
    )
    envelope = EventEnvelope.wrap(event, producer="trips")

    assert envelope.type == "RequestExpired"
    assert envelope.version == 1
    assert set(envelope.payload) == {
        "requestId",
        "tripId",
        "riderId",
        "driverId",
        "reason",
        "expiredAt",
    }
    assert EventEnvelope.from_json(envelope.to_json()).payload_as(RequestExpired) == event
    assert RequestExpired in ALL_EVENTS


def test_request_expired_only_has_known_reasons() -> None:
    from events.catalog import RequestExpired

    with pytest.raises(ValidationError):
        RequestExpired(
            request_id=uuid4(),
            trip_id=uuid4(),
            rider_id=uuid4(),
            driver_id=uuid4(),
            reason="driver_forgot",
            expired_at=datetime.now(UTC),
        )

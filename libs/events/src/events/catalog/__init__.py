"""Events shared between services: the event contracts (issues #108, #262).

Each event is an ``EventPayload`` subclass in the module for the service that publishes it.
Producers and consumers both import it from here, so they always agree on its shape, and
``scripts/export_openapi.py`` writes its JSON Schema to ``contracts/events/``.

Rules: payloads carry IDs and only the data consumers need; adding an optional field keeps
the version; renaming or removing a field means a new version.
"""

from events.catalog.accounts import (
    DriverApproved,
    DriverRejected,
    UserBlocked,
    UserRegistered,
    VerificationEmailRequested,
)
from events.catalog.payments import PaymentCaptured, PaymentFailed, PaymentHeld, PaymentReleased
from events.catalog.trips import (
    DriverLateCancellation,
    PassengerOutcome,
    RequestAccepted,
    RequestCancelled,
    RequestDeclined,
    RequestExpired,
    RiderNoShow,
    RiderPickedUp,
    SeatRequested,
    TripCancelled,
    TripCompleted,
    TripPosted,
    TripStarted,
)
from events.envelope import EventPayload

ALL_EVENTS: list[type[EventPayload]] = [
    UserRegistered,
    VerificationEmailRequested,
    DriverApproved,
    DriverRejected,
    UserBlocked,
    TripPosted,
    SeatRequested,
    RequestAccepted,
    RequestDeclined,
    RequestCancelled,
    RequestExpired,
    TripCancelled,
    DriverLateCancellation,
    TripStarted,
    RiderPickedUp,
    RiderNoShow,
    TripCompleted,
    PaymentHeld,
    PaymentFailed,
    PaymentReleased,
    PaymentCaptured,
]

__all__ = [
    "ALL_EVENTS",
    "DriverApproved",
    "DriverLateCancellation",
    "DriverRejected",
    "PassengerOutcome",
    "PaymentCaptured",
    "PaymentFailed",
    "PaymentHeld",
    "PaymentReleased",
    "RequestAccepted",
    "RequestCancelled",
    "RequestDeclined",
    "RequestExpired",
    "RiderNoShow",
    "RiderPickedUp",
    "SeatRequested",
    "TripCancelled",
    "TripCompleted",
    "TripPosted",
    "TripStarted",
    "UserBlocked",
    "UserRegistered",
    "VerificationEmailRequested",
]

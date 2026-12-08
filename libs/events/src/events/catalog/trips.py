"""Events published by the Trips service, on the ``events.trips`` stream."""

from datetime import datetime
from typing import ClassVar, Literal
from uuid import UUID

from pydantic import Field

from events.envelope import EventModel, EventPayload


class TripPosted(EventPayload):
    """A trip was posted. Published on the events.trips stream."""

    event_type: ClassVar[str] = "TripPosted"
    event_version: ClassVar[int] = 1

    # Do not include private driver locations in this event.
    trip_id: UUID


class SeatRequested(EventPayload):
    """A rider asked for a seat and the request is waiting for the driver (#137).

    Not published for a request that was auto-accepted straight away: that one publishes
    ``RequestAccepted`` instead. Consumers: Notifications (tells the driver).
    """

    event_type: ClassVar[str] = "SeatRequested"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    driver_id: UUID
    departure_at: datetime


class RequestAccepted(EventPayload):
    """The driver accepted a request, or auto-accept did (#138, #43).

    Consumers: Payments (holds ``amountCents`` on the rider's card, #70), Notifications
    (tells the rider and schedules their reminder, #146, #148).
    """

    event_type: ClassVar[str] = "RequestAccepted"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    driver_id: UUID
    departure_at: datetime
    pickup_label: str = Field(
        description="The rider's point on the route, for the reminder: where they're picked up "
        "going to campus, where they're dropped off leaving it (see `direction`)."
    )
    direction: Literal["to_campus", "from_campus"] | None = Field(
        default=None,
        description="Which way the trip goes (#352), so consumers know whether `pickupLabel` is "
        "the pickup (to campus) or the drop-off (from campus; the rider is picked up on "
        "campus). Null in events published before it was added.",
    )
    amount_cents: int = Field(
        ge=0, description="The rider's share saved when they requested (#69). Never recalculated."
    )
    currency: Literal["CAD"] = "CAD"
    auto_accepted: bool
    pickup_lat: float | None = Field(
        default=None,
        ge=-90,
        le=90,
        description="Where the rider's point on the route is, so Routing can plan the pickup "
        "order and times (#160). Null in events published before it was added.",
    )
    pickup_lng: float | None = Field(default=None, ge=-180, le=180)


class RequestDeclined(EventPayload):
    """The driver declined a request, pending or already accepted (#138).

    Consumers: Payments (releases the hold if there was one, #72), Notifications.
    """

    event_type: ClassVar[str] = "RequestDeclined"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    driver_id: UUID
    was_accepted: bool = Field(description="True if the rider had a seat (and maybe a hold).")


class RequestCancelled(EventPayload):
    """The rider cancelled their request, pending or accepted (#138).

    Consumers: Payments (releases the hold if there was one, #72), Notifications (tells the
    driver and cancels the rider's reminder, #146, #148).
    """

    event_type: ClassVar[str] = "RequestCancelled"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    driver_id: UUID
    was_accepted: bool = Field(description="True if the rider had a seat (and maybe a hold).")


class RequestExpired(EventPayload):
    """A rider's pending request expired without an answer: the driver started the trip
    first (#156). Only pending requests expire; accepted ones are on the trip.

    Consumers: Notifications (tells the rider, #158). No hold to release: holds are only
    placed after a request is accepted.
    """

    event_type: ClassVar[str] = "RequestExpired"
    event_version: ClassVar[int] = 1

    request_id: UUID
    trip_id: UUID
    rider_id: UUID
    driver_id: UUID
    reason: Literal["trip_started"] = Field(
        description="Why it expired. Only `trip_started` for now; a new reason keeps the "
        "version, so consumers should treat an unknown one like `trip_started`."
    )
    expired_at: datetime


class TripCancelled(EventPayload):
    """The driver cancelled a trip before it started (#132, #18).

    Consumers: Payments (releases every hold on the trip, #72), Notifications (tells the
    riders and cancels their reminders), Routing (forgets the route).
    """

    event_type: ClassVar[str] = "TripCancelled"
    event_version: ClassVar[int] = 1

    trip_id: UUID
    driver_id: UUID
    series_id: UUID | None = Field(description="Set when the trip is part of a recurring series.")
    departure_at: datetime
    rider_ids: list[UUID] = Field(
        description="Riders who had a pending or accepted request on the trip."
    )


class DriverLateCancellation(EventPayload):
    """A trip was cancelled less than one hour before departure (#132). Published alongside
    ``TripCancelled``. Consumers: Accounts (the driver's reliability record, Sprint 3, #134).
    """

    event_type: ClassVar[str] = "DriverLateCancellation"
    event_version: ClassVar[int] = 1

    trip_id: UUID
    driver_id: UUID
    departure_at: datetime
    cancelled_at: datetime


# ---------------------------------------------------------------- the trip day (#156)


class TripStarted(EventPayload):
    """The driver started a trip (#156). Consumers: Routing (fixes the pickup plan, #161),
    Notifications (tells the riders, #158)."""

    event_type: ClassVar[str] = "TripStarted"
    event_version: ClassVar[int] = 1

    trip_id: UUID
    driver_id: UUID
    started_at: datetime
    rider_ids: list[UUID] = Field(description="The accepted riders on the trip.")


class RiderPickedUp(EventPayload):
    """The driver marked an accepted rider as picked up (#156). Consumers: Notifications."""

    event_type: ClassVar[str] = "RiderPickedUp"
    event_version: ClassVar[int] = 1

    trip_id: UUID
    request_id: UUID
    rider_id: UUID
    driver_id: UUID
    picked_up_at: datetime


class RiderNoShow(EventPayload):
    """The driver marked an accepted rider as a no-show (#156). Consumers: Payments (charges
    per the cancellation policy, #155), Accounts (the rider's no-show count, #170),
    Notifications (tells the rider)."""

    event_type: ClassVar[str] = "RiderNoShow"
    event_version: ClassVar[int] = 1

    trip_id: UUID
    request_id: UUID
    rider_id: UUID
    driver_id: UUID
    departure_at: datetime
    marked_at: datetime


class PassengerOutcome(EventModel):
    """One accepted rider's outcome in ``TripCompleted``. Not an event on its own."""

    request_id: UUID
    rider_id: UUID
    status: Literal["picked_up", "no_show"]


class TripCompleted(EventPayload):
    """The driver confirmed the trip happened (#156). Every accepted rider is marked by then.
    Consumers: Payments (captures the holds of riders who were picked up, #71), Notifications
    (closes the trip chat, #62; tells the riders, #158), Routing (forgets the plan),
    Accounts (opens rating windows, #167; counts completed trips, #168)."""

    event_type: ClassVar[str] = "TripCompleted"
    event_version: ClassVar[int] = 1

    trip_id: UUID
    driver_id: UUID
    departure_at: datetime
    completed_at: datetime
    passengers: list[PassengerOutcome]
    direction: Literal["to_campus", "from_campus"] | None = Field(
        default=None,
        description="Which way this completed occurrence went (#167). Trips always sets it "
        "on new events. Missing or null on older events means unknown, never an inferred "
        "direction. Accounts records these completions for reputation counting but creates "
        "no pending ratings for them. No historical backfill.",
    )

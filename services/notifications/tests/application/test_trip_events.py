"""TripEventNotifications (#146): the right people are told, and trip_members follows the
trip."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from notifications.application.notify import Notify
from notifications.application.trip_events import TripEventNotifications
from notifications.domain.directions import TripDirection
from notifications.domain.notification_email import Contact
from notifications.domain.notifications import NotificationType
from notifications.domain.trip_members import TripRole
from notifications.testing import (
    FakeContactDirectory,
    FakeEmailSender,
    InMemoryNotificationStore,
    InMemoryTripMembers,
)

DEPARTURE = datetime(2026, 11, 16, 13, 45, tzinfo=UTC)
TRIP, DRIVER, RIDER = uuid4(), uuid4(), uuid4()


class World:
    def __init__(self) -> None:
        self.store = InMemoryNotificationStore()
        self.sender = FakeEmailSender()
        self.members = InMemoryTripMembers()
        contacts = FakeContactDirectory(
            {
                DRIVER: Contact("Maya", "maya@myumanitoba.ca"),
                RIDER: Contact("Ada", "ada@myumanitoba.ca"),
            }
        )
        self.contacts = contacts
        notify = Notify(
            store=self.store, contacts=contacts, sender=self.sender, web_base_url="https://x"
        )
        self.events = TripEventNotifications(notify, self.members, contacts)

    def told(self) -> list[tuple[UUID, NotificationType]]:
        return [(n.user_id, n.type) for n in self.store.notifications.values()]

    async def active(self) -> list[tuple[UUID, TripRole]]:
        return [(m.user_id, m.role) for m in await self.members.active(TRIP)]


@pytest.fixture
def world() -> World:
    return World()


async def accept(
    world: World, request_id: UUID | None = None, *, auto_accepted: bool = False
) -> None:
    await world.events.request_accepted(
        request_id=request_id or uuid4(),
        trip_id=TRIP,
        rider_id=RIDER,
        driver_id=DRIVER,
        departure_at=DEPARTURE,
        pickup_label="Pembina Hwy at Chancellor Matheson Rd",
        auto_accepted=auto_accepted,
    )


async def test_a_seat_request_tells_the_driver(world: World) -> None:
    await world.events.seat_requested(
        request_id=uuid4(), trip_id=TRIP, driver_id=DRIVER, departure_at=DEPARTURE
    )

    assert world.told() == [(DRIVER, NotificationType.SEAT_REQUESTED)]
    assert [email.to for email in world.sender.sent] == ["maya@myumanitoba.ca"]
    assert await world.active() == [(DRIVER, TripRole.DRIVER)]


async def test_acceptance_tells_the_rider_and_puts_them_on_the_trip(world: World) -> None:
    await accept(world)

    assert world.told() == [(RIDER, NotificationType.REQUEST_ACCEPTED)]
    assert [email.to for email in world.sender.sent] == ["ada@myumanitoba.ca"]
    assert await world.active() == [(DRIVER, TripRole.DRIVER), (RIDER, TripRole.RIDER)]


async def test_an_auto_accepted_rider_is_news_to_the_driver_too(world: World) -> None:
    """Auto-accept publishes only RequestAccepted (no SeatRequested), so the driver is
    told here."""
    await accept(world, auto_accepted=True)

    assert world.told() == [
        (RIDER, NotificationType.REQUEST_ACCEPTED),
        # seat_requested, so the bell opens the driver's trip page, not the rider's view.
        (DRIVER, NotificationType.SEAT_REQUESTED),
    ]
    assert [email.to for email in world.sender.sent] == [
        "ada@myumanitoba.ca",
        "maya@myumanitoba.ca",
    ]
    [driver_note] = [n for n in world.store.notifications.values() if n.user_id == DRIVER]
    assert driver_note.title == "Rider accepted automatically"


async def test_a_decline_tells_the_rider_and_takes_them_off(world: World) -> None:
    request = uuid4()
    await accept(world, request)

    await world.events.request_declined(
        request_id=request, trip_id=TRIP, rider_id=RIDER, was_accepted=True
    )

    assert world.told()[-1] == (RIDER, NotificationType.REQUEST_DECLINED)
    assert await world.active() == [(DRIVER, TripRole.DRIVER)]


async def test_a_cancellation_tells_the_driver_and_takes_the_rider_off(world: World) -> None:
    request = uuid4()
    await accept(world, request)

    await world.events.request_cancelled(
        request_id=request, trip_id=TRIP, rider_id=RIDER, driver_id=DRIVER, was_accepted=True
    )

    assert world.told()[-1] == (DRIVER, NotificationType.REQUEST_CANCELLED)
    assert await world.active() == [(DRIVER, TripRole.DRIVER)]


async def test_a_cancelled_trip_tells_every_rider_and_keeps_its_members_for_the_chat(
    world: World,
) -> None:
    waiting = uuid4()  # requested but not accepted yet, so not a trip member
    await accept(world)

    await world.events.trip_cancelled(
        trip_id=TRIP, rider_ids=[RIDER, waiting], departure_at=DEPARTURE
    )

    assert world.told()[-2:] == [
        (RIDER, NotificationType.TRIP_CANCELLED),
        (waiting, NotificationType.TRIP_CANCELLED),
    ]
    # They can still read the read-only chat (#61).
    assert await world.active() == [(DRIVER, TripRole.DRIVER), (RIDER, TripRole.RIDER)]


async def test_drivers_hear_about_approval(world: World) -> None:
    await world.events.driver_approved(driver_id=DRIVER)
    await world.events.driver_rejected(driver_id=DRIVER, reason="Blurry photo")

    assert world.told() == [
        (DRIVER, NotificationType.DRIVER_APPROVED),
        (DRIVER, NotificationType.DRIVER_REJECTED),
    ]


async def test_a_failed_payment_tells_the_rider_and_frees_their_place(world: World) -> None:
    request = uuid4()
    await accept(world, request)

    await world.events.payment_failed(
        request_id=request, trip_id=TRIP, rider_id=RIDER, reason="card_declined"
    )

    assert world.told()[-1] == (RIDER, NotificationType.PAYMENT_FAILED)
    assert await world.active() == [(DRIVER, TripRole.DRIVER)]


async def test_leaving_campus_the_rider_hears_where_they_are_dropped_off(world: World) -> None:
    await world.events.request_accepted(
        request_id=uuid4(),
        trip_id=TRIP,
        rider_id=RIDER,
        driver_id=DRIVER,
        departure_at=DEPARTURE,
        pickup_label="Pembina Hwy at Chancellor Matheson Rd",
        auto_accepted=False,
        direction=TripDirection.FROM_CAMPUS,
    )

    [note] = world.store.notifications.values()
    assert "dropped off at Pembina Hwy at Chancellor Matheson Rd" in note.body
    assert "Pickup" not in note.body


async def test_no_show_charge_explains_amount_and_policy(world: World) -> None:
    await world.events.no_show_charged(
        request_id=uuid4(), trip_id=TRIP, rider_id=RIDER, amount_cents=625
    )
    notification = next(iter(world.store.notifications.values()))
    assert notification.user_id == RIDER
    assert notification.type is NotificationType.PAYMENT_CAPTURED
    assert "CAD 6.25" in notification.body
    assert "no-show" in notification.body
    assert "cancellation policy" in notification.body
    assert len(world.sender.sent) == 1


async def test_started_only_notifies_event_riders_once_without_membership_changes(
    world: World,
) -> None:
    await world.events.trip_started(
        trip_id=TRIP, driver_id=DRIVER, rider_ids=[RIDER, RIDER, DRIVER]
    )
    assert world.told() == [(RIDER, NotificationType.TRIP_STARTED)]
    [note] = world.store.notifications.values()
    assert note.body == "Your driver has started the trip. Head to your pickup point now."
    assert note.body in world.sender.sent[0].text
    assert [m.to for m in world.sender.sent] == ["ada@myumanitoba.ca"]
    assert await world.active() == []


async def test_started_with_no_riders_does_no_lookups_or_delivery(world: World) -> None:
    world.contacts.unavailable = True
    await world.events.trip_started(trip_id=TRIP, driver_id=DRIVER, rider_ids=[])
    assert world.told() == [] and world.contacts.asked == [] and world.sender.sent == []


async def test_picked_up_is_bell_only_even_with_accounts_and_smtp_down(world: World) -> None:
    world.contacts.unavailable = True
    world.sender.fail_with = ConnectionError("SMTP down")
    request = uuid4()
    await world.events.rider_picked_up(trip_id=TRIP, request_id=request, rider_id=RIDER)
    assert world.told() == [(RIDER, NotificationType.RIDER_PICKED_UP)]
    [note] = world.store.notifications.values()
    assert note.request_id == request and note.body == "Your driver marked you as picked up."
    assert world.contacts.asked == [] and world.sender.sent == []


async def test_no_show_warns_only_that_rider_and_emails_them(world: World) -> None:
    await world.events.rider_no_show(
        trip_id=TRIP,
        request_id=uuid4(),
        rider_id=RIDER,
        departure_at=datetime(2026, 7, 6, 12, 45, tzinfo=UTC),
    )
    assert world.told() == [(RIDER, NotificationType.RIDER_NO_SHOW)]
    [note] = world.store.notifications.values()
    assert note.body == (
        "Your driver marked you as a no-show for your trip on Mon, Jul 6 at 7:45 AM. "
        "No-shows are charged their full share."
    )
    assert len(world.sender.sent) == 1 and world.sender.sent[0].to == "ada@myumanitoba.ca"
    assert note.body in world.sender.sent[0].text


async def test_completion_is_one_prompt_per_person_and_preserves_membership(world: World) -> None:
    await accept(world)
    world.store.notifications.clear()
    world.sender.sent.clear()
    await world.events.trip_completed(
        trip_id=TRIP, driver_id=DRIVER, picked_up_rider_ids=[RIDER, RIDER]
    )
    assert world.told() == [
        (DRIVER, NotificationType.TRIP_COMPLETED),
        (RIDER, NotificationType.TRIP_COMPLETED),
    ]
    assert [n.body for n in world.store.notifications.values()] == [
        "Rate your riders.",
        "Trip complete. Rate Maya.",
    ]
    assert len(world.sender.sent) == 2
    assert all("https://x/trips" in email.text for email in world.sender.sent)
    assert await world.active() == [(DRIVER, TripRole.DRIVER), (RIDER, TripRole.RIDER)]


async def test_completion_without_picked_up_riders_notifies_nobody(world: World) -> None:
    world.contacts.unavailable = True
    await world.events.trip_completed(trip_id=TRIP, driver_id=DRIVER, picked_up_rider_ids=[])
    assert world.told() == [] and world.sender.sent == [] and world.contacts.asked == []


async def test_completion_without_driver_contact_uses_generic_name(world: World) -> None:
    del world.contacts.known[DRIVER]
    await world.events.trip_completed(trip_id=TRIP, driver_id=DRIVER, picked_up_rider_ids=[RIDER])
    assert [n.body for n in world.store.notifications.values()] == [
        "Rate your riders.",
        "Trip complete. Rate your driver.",
    ]
    assert [email.to for email in world.sender.sent] == ["ada@myumanitoba.ca"]


async def test_expiry_exact_wording_and_search_link(world: World) -> None:
    request = uuid4()
    await world.events.request_expired(trip_id=TRIP, request_id=request, rider_id=RIDER)
    [note] = world.store.notifications.values()
    assert note.type is NotificationType.REQUEST_EXPIRED and note.request_id == request
    assert note.title == "Request expired"
    assert note.body == (
        "The driver started the trip before answering your request. "
        "You weren't charged. Search for another ride."
    )
    [email] = world.sender.sent
    assert note.body in email.text and "https://x/ride" in email.text

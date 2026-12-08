"""Request, trip, driver and payment events becoming notifications (#146), with real Redis
and PostgreSQL, a fake Accounts and a fake mail server: one in-app notification and one
email per person, exactly once, even when an event arrives twice or after a restart."""

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from events import EventEnvelope, EventPayload, stream_name
from events.catalog import (
    DriverApproved,
    DriverRejected,
    PaymentFailed,
    RequestAccepted,
    RequestCancelled,
    RequestDeclined,
    RequestExpired,
    RiderNoShow,
    RiderPickedUp,
    SeatRequested,
    TripCancelled,
    TripCompleted,
    TripStarted,
)
from events.consumer import StreamConsumer
from events.streams import ENVELOPE_FIELD
from notifications.adapters.events.notification_handlers import register_notification_handlers
from notifications.adapters.persistence.tables import consumer as consumer_tables
from notifications.adapters.persistence.tables import notifications, trip_members
from notifications.domain.notification_email import Contact
from notifications.testing import FakeContactDirectory, FakeEmailSender

STREAMS = [stream_name("trips"), stream_name("accounts"), stream_name("payments")]
DEPARTURE = datetime(2026, 11, 16, 13, 45, tzinfo=UTC)
TRIP, DRIVER, RIDER = uuid4(), uuid4(), uuid4()

NewConsumer = Callable[[], StreamConsumer]


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    client = Redis.from_url(redis_url)
    await client.delete(*STREAMS)  # fresh streams (and consumer groups) for every test
    yield client
    await client.aclose()


@pytest.fixture
def sender() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
def contacts() -> FakeContactDirectory:
    return FakeContactDirectory(
        {
            DRIVER: Contact("Maya", "maya@myumanitoba.ca"),
            RIDER: Contact("Ada", "ada@myumanitoba.ca"),
        }
    )


@pytest.fixture
def new_consumer(
    redis: Redis, session: AsyncSession, sender: FakeEmailSender, contacts: FakeContactDirectory
) -> NewConsumer:
    """Starts a consumer the way the running service does. Calling it again is like
    restarting the service: a new consumer in the same group, with the same database."""
    sessions = async_sessionmaker(session.bind, expire_on_commit=False)

    def start() -> StreamConsumer:
        consumer = StreamConsumer(
            redis=redis,
            session_factory=sessions,
            group="notifications",
            streams=STREAMS,
            tables=consumer_tables,
            consumer_name=f"notifications-test-{uuid4().hex[:6]}",
            retry_after_ms=0,
        )
        register_notification_handlers(
            consumer, contacts=contacts, sender=sender, web_base_url="https://getdrove.example"
        )
        return consumer

    return start


async def publish(redis: Redis, event: EventPayload, producer: str = "trips") -> EventEnvelope:
    """Puts an event on a stream exactly the way the producer's outbox relay does."""
    envelope = EventEnvelope.wrap(event, producer=producer)
    await redis.xadd(
        stream_name(producer), {ENVELOPE_FIELD: envelope.to_json(), "type": envelope.type}
    )
    return envelope


async def handle_new_events(consumer: StreamConsumer) -> None:
    await consumer.ensure_groups()
    await consumer.process_once(block_ms=0)


async def told(session: AsyncSession) -> list[tuple[UUID, str]]:
    rows = await session.execute(
        select(notifications.c.user_id, notifications.c.type).order_by(notifications.c.created_at)
    )
    return [(row.user_id, row.type) for row in rows]


async def active_members(session: AsyncSession) -> set[UUID]:
    rows = await session.execute(
        select(trip_members.c.user_id).where(
            trip_members.c.trip_id == TRIP, trip_members.c.active.is_(True)
        )
    )
    return set(rows.scalars())


def lifecycle_event(kind: str) -> EventPayload:
    identity = {"trip_id": TRIP, "driver_id": DRIVER}
    if kind == "trip_started":
        return TripStarted(**identity, started_at=DEPARTURE, rider_ids=[RIDER, RIDER])
    if kind == "rider_picked_up":
        return RiderPickedUp(**identity, request_id=uuid4(), rider_id=RIDER, picked_up_at=DEPARTURE)
    if kind == "rider_no_show":
        return RiderNoShow(
            **identity,
            request_id=uuid4(),
            rider_id=RIDER,
            departure_at=datetime(2026, 7, 6, 12, 45, tzinfo=UTC),
            marked_at=DEPARTURE,
        )
    if kind == "request_expired":
        return RequestExpired(
            **identity,
            request_id=uuid4(),
            rider_id=RIDER,
            reason="trip_started",
            expired_at=DEPARTURE,
        )
    return TripCompleted(
        **identity,
        departure_at=DEPARTURE,
        completed_at=DEPARTURE,
        passengers=[
            {"request_id": uuid4(), "rider_id": RIDER, "status": "picked_up"},
            {"request_id": uuid4(), "rider_id": uuid4(), "status": "no_show"},
        ],
    )


@pytest.mark.parametrize(
    ("kind", "direction"),
    [
        ("trip_started", None),
        ("rider_picked_up", None),
        ("rider_no_show", None),
        ("trip_completed", None),
        ("trip_completed", "to_campus"),
        ("trip_completed", "from_campus"),
        ("request_expired", None),
    ],
)
async def test_lifecycle_recipients_channels_and_duplicate_delivery(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    new_consumer: NewConsumer,
    kind: str,
    direction: str | None,
) -> None:
    event = lifecycle_event(kind)
    if direction is not None:
        event = event.model_copy(update={"direction": direction})
    envelope = await publish(redis, event)
    await handle_new_events(new_consumer())
    expected = {(DRIVER, kind), (RIDER, kind)} if kind == "trip_completed" else {(RIDER, kind)}
    assert set(await told(session)) == expected
    rows = list((await session.execute(select(notifications))).mappings())
    assert len(rows) == len(expected)
    assert await active_members(session) == set()  # lifecycle events do not change chat membership
    assert len(sender.sent) == (
        0 if kind in {"rider_picked_up", "rider_no_show"} else len(expected)
    )
    if kind == "trip_completed":
        assert {r["body"] for r in rows} == {"Rate your riders.", "Trip complete. Rate Maya."}
        assert all("https://getdrove.example/trips" in email.text for email in sender.sent)
    if kind == "request_expired":
        assert rows[0]["title"] == "Request expired"
        assert rows[0]["body"] == (
            "The driver started the trip before answering your request. "
            "You weren't charged. Search for another ride."
        )
        assert "https://getdrove.example/ride" in sender.sent[0].text
    if kind == "rider_no_show":
        assert rows[0]["body"] == (
            "Your driver marked you as a no-show for your trip on Mon, Jul 6 at 7:45 AM."
        )
    if kind == "trip_started":
        assert rows[0]["body"] == (
            "Your driver has started the trip. Head to your pickup point now."
        )
    if kind in {"request_expired", "trip_started"}:
        assert rows[0]["body"] in sender.sent[0].text
    email_count = len(sender.sent)
    await redis.xadd(
        stream_name("trips"), {ENVELOPE_FIELD: envelope.to_json(), "type": envelope.type}
    )
    await handle_new_events(new_consumer())  # restart, same consumer group and event ID
    assert len(await told(session)) == len(expected) and len(sender.sent) == email_count


@pytest.mark.parametrize("kind", ["rider_picked_up", "rider_no_show"])
async def test_bell_only_status_survives_accounts_and_smtp_outage(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    contacts: FakeContactDirectory,
    new_consumer: NewConsumer,
    kind: str,
) -> None:
    contacts.unavailable = True
    sender.fail_with = ConnectionError("SMTP unavailable")
    await publish(redis, lifecycle_event(kind))
    await handle_new_events(new_consumer())
    assert await told(session) == [(RIDER, kind)]
    assert sender.sent == [] and contacts.asked == []


@pytest.mark.parametrize("kind", ["trip_started", "trip_completed", "request_expired"])
async def test_lifecycle_accounts_failure_rolls_back_and_retries(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    contacts: FakeContactDirectory,
    new_consumer: NewConsumer,
    kind: str,
) -> None:
    contacts.unavailable = True
    event = await publish(redis, lifecycle_event(kind))
    await handle_new_events(new_consumer())
    assert await told(session) == [] and sender.sent == []
    assert (
        await session.scalar(
            select(consumer_tables.processed.c.event_id).where(
                consumer_tables.processed.c.event_id == event.event_id
            )
        )
        is None
    )
    contacts.unavailable = False
    await handle_new_events(new_consumer())
    expected_count = 2 if kind == "trip_completed" else 1
    assert len(await told(session)) == expected_count and len(sender.sent) == expected_count


async def test_partial_completion_email_failure_keeps_existing_at_least_once_semantics(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    new_consumer: NewConsumer,
) -> None:
    sender.rejects.add("ada@myumanitoba.ca")
    await publish(redis, lifecycle_event("trip_completed"))
    await handle_new_events(new_consumer())
    assert await told(session) == []  # both bell records rolled back
    assert [email.to for email in sender.sent] == ["maya@myumanitoba.ca"]
    sender.rejects.clear()
    await handle_new_events(new_consumer())
    assert set(await told(session)) == {(DRIVER, "trip_completed"), (RIDER, "trip_completed")}
    assert [email.to for email in sender.sent] == [
        "maya@myumanitoba.ca",
        "maya@myumanitoba.ca",
        "ada@myumanitoba.ca",
    ]


@pytest.mark.parametrize("outcomes", [[], ["no_show"]])
async def test_completion_empty_or_all_no_show_notifies_nobody(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    new_consumer: NewConsumer,
    contacts: FakeContactDirectory,
    outcomes: list[str],
) -> None:
    contacts.unavailable = True
    await publish(
        redis,
        TripCompleted(
            trip_id=TRIP,
            driver_id=DRIVER,
            departure_at=DEPARTURE,
            completed_at=DEPARTURE,
            passengers=[
                {"request_id": uuid4(), "rider_id": RIDER, "status": status} for status in outcomes
            ],
        ),
    )
    await handle_new_events(new_consumer())
    assert await told(session) == [] and sender.sent == [] and contacts.asked == []


async def test_started_without_riders_does_no_delivery_or_lookup(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    contacts: FakeContactDirectory,
    new_consumer: NewConsumer,
) -> None:
    contacts.unavailable = True
    await publish(
        redis, TripStarted(trip_id=TRIP, driver_id=DRIVER, started_at=DEPARTURE, rider_ids=[])
    )
    await handle_new_events(new_consumer())
    assert await told(session) == [] and sender.sent == [] and contacts.asked == []


def accepted(request_id: UUID, *, auto_accepted: bool = False) -> RequestAccepted:
    return RequestAccepted(
        request_id=request_id,
        trip_id=TRIP,
        rider_id=RIDER,
        driver_id=DRIVER,
        departure_at=DEPARTURE,
        pickup_label="Pembina Hwy at Chancellor Matheson Rd",
        amount_cents=450,
        auto_accepted=auto_accepted,
    )


@pytest.mark.parametrize(
    ("event", "producer", "who", "kind"),
    [
        (
            SeatRequested(
                request_id=uuid4(),
                trip_id=TRIP,
                rider_id=RIDER,
                driver_id=DRIVER,
                departure_at=DEPARTURE,
            ),
            "trips",
            DRIVER,
            "seat_requested",
        ),
        (accepted(uuid4()), "trips", RIDER, "request_accepted"),
        (
            RequestDeclined(
                request_id=uuid4(),
                trip_id=TRIP,
                rider_id=RIDER,
                driver_id=DRIVER,
                was_accepted=False,
            ),
            "trips",
            RIDER,
            "request_declined",
        ),
        (
            RequestCancelled(
                request_id=uuid4(),
                trip_id=TRIP,
                rider_id=RIDER,
                driver_id=DRIVER,
                was_accepted=False,
            ),
            "trips",
            DRIVER,
            "request_cancelled",
        ),
        (
            TripCancelled(
                trip_id=TRIP,
                driver_id=DRIVER,
                series_id=None,
                departure_at=DEPARTURE,
                rider_ids=[RIDER],
            ),
            "trips",
            RIDER,
            "trip_cancelled",
        ),
        (DriverApproved(user_id=DRIVER), "accounts", DRIVER, "driver_approved"),
        (
            DriverRejected(user_id=DRIVER, reason="The licence photo is blurry."),
            "accounts",
            DRIVER,
            "driver_rejected",
        ),
        (
            PaymentFailed(request_id=uuid4(), trip_id=TRIP, rider_id=RIDER, reason="card_declined"),
            "payments",
            RIDER,
            "payment_failed",
        ),
    ],
)
async def test_each_event_tells_the_right_person_once_in_app_and_by_email(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    new_consumer: NewConsumer,
    event: EventPayload,
    producer: str,
    who: UUID,
    kind: str,
) -> None:
    envelope = await publish(redis, event, producer)
    # Delivered twice (e.g. the relay resent it after a crash).
    await redis.xadd(
        stream_name(producer), {ENVELOPE_FIELD: envelope.to_json(), "type": envelope.type}
    )

    await handle_new_events(new_consumer())

    assert await told(session) == [(who, kind)]
    email = {DRIVER: "maya@myumanitoba.ca", RIDER: "ada@myumanitoba.ca"}[who]
    assert [message.to for message in sender.sent] == [email]


async def test_auto_accept_tells_the_rider_and_the_driver_once(
    redis: Redis, session: AsyncSession, sender: FakeEmailSender, new_consumer: NewConsumer
) -> None:
    envelope = await publish(redis, accepted(uuid4(), auto_accepted=True))
    await redis.xadd(
        stream_name("trips"), {ENVELOPE_FIELD: envelope.to_json(), "type": envelope.type}
    )

    await handle_new_events(new_consumer())

    assert sorted(await told(session)) == sorted(
        [(RIDER, "request_accepted"), (DRIVER, "seat_requested")]
    )
    assert sorted(message.to for message in sender.sent) == [
        "ada@myumanitoba.ca",
        "maya@myumanitoba.ca",
    ]


async def test_a_restart_doesnt_notify_again(
    redis: Redis, session: AsyncSession, sender: FakeEmailSender, new_consumer: NewConsumer
) -> None:
    envelope = await publish(redis, accepted(uuid4()))
    await handle_new_events(new_consumer())

    await redis.xadd(
        stream_name("trips"), {ENVELOPE_FIELD: envelope.to_json(), "type": envelope.type}
    )
    await handle_new_events(new_consumer())

    assert len(await told(session)) == 1
    assert len(sender.sent) == 1


async def test_if_accounts_is_down_the_event_is_retried_and_then_sent_once(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    contacts: FakeContactDirectory,
    new_consumer: NewConsumer,
) -> None:
    await publish(redis, DriverApproved(user_id=DRIVER), "accounts")
    consumer = new_consumer()
    contacts.unavailable = True

    await handle_new_events(consumer)
    assert await told(session) == []  # rolled back, so it will be retried
    assert sender.sent == []

    contacts.unavailable = False
    await handle_new_events(consumer)  # the retry

    assert await told(session) == [(DRIVER, "driver_approved")]
    assert len(sender.sent) == 1


async def test_trip_members_follow_the_trip(
    redis: Redis, session: AsyncSession, new_consumer: NewConsumer
) -> None:
    request = uuid4()
    await publish(redis, accepted(request))
    await handle_new_events(new_consumer())
    assert await active_members(session) == {DRIVER, RIDER}

    await publish(
        redis,
        RequestCancelled(
            request_id=request, trip_id=TRIP, rider_id=RIDER, driver_id=DRIVER, was_accepted=True
        ),
    )
    await handle_new_events(new_consumer())
    assert await active_members(session) == {DRIVER}

    await publish(
        redis,
        TripCancelled(
            trip_id=TRIP, driver_id=DRIVER, series_id=None, departure_at=DEPARTURE, rider_ids=[]
        ),
    )
    await handle_new_events(new_consumer())
    # A cancelled trip keeps its members, so they can still read its chat (#61).
    assert await active_members(session) == {DRIVER}


@pytest.mark.parametrize("amount_cents", [625, 313])
async def test_no_show_charge_notification_survives_combined_migrations(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    new_consumer: NewConsumer,
    amount_cents: int,
) -> None:
    from events.catalog import PaymentCaptured

    event = await publish(
        redis,
        PaymentCaptured(
            payment_id=uuid4(),
            request_id=uuid4(),
            trip_id=TRIP,
            rider_id=RIDER,
            driver_id=DRIVER,
            amount_cents=amount_cents,
            currency="CAD",
            reason="no_show",
            captured_at=DEPARTURE,
        ),
        producer="payments",
    )
    await redis.xadd(stream_name("payments"), {ENVELOPE_FIELD: event.to_json()})
    await handle_new_events(new_consumer())
    assert await told(session) == [(RIDER, "no_show_charged")]
    assert len(sender.sent) == 1
    assert f"${amount_cents // 100}.{amount_cents % 100:02d}" in sender.sent[0].text
    assert "cancellation policy" in sender.sent[0].text


@pytest.mark.parametrize("amount_cents", [625, 313])
@pytest.mark.parametrize("charge_first", [False, True])
async def test_no_show_lifecycle_sends_only_one_email_with_actual_amount(
    redis: Redis,
    session: AsyncSession,
    sender: FakeEmailSender,
    new_consumer: NewConsumer,
    amount_cents: int,
    charge_first: bool,
) -> None:
    from events.catalog import PaymentCaptured

    request_id = uuid4()
    status = RiderNoShow(
        trip_id=TRIP,
        request_id=request_id,
        rider_id=RIDER,
        driver_id=DRIVER,
        departure_at=DEPARTURE,
        marked_at=DEPARTURE,
    )
    charge = PaymentCaptured(
        payment_id=uuid4(),
        request_id=request_id,
        trip_id=TRIP,
        rider_id=RIDER,
        driver_id=DRIVER,
        amount_cents=amount_cents,
        currency="CAD",
        reason="no_show",
        captured_at=DEPARTURE,
    )
    events = [(status, "trips"), (charge, "payments")]
    if charge_first:
        events.reverse()
    for payload, producer in events:
        envelope = await publish(redis, payload, producer)
        await redis.xadd(stream_name(producer), {ENVELOPE_FIELD: envelope.to_json()})
        await handle_new_events(new_consumer())
    rows = (await session.execute(select(notifications))).mappings().all()
    assert {row["type"] for row in rows} == {"rider_no_show", "no_show_charged"}
    assert len(rows) == 2
    status_note = next(row for row in rows if row["type"] == "rider_no_show")
    assert status_note["body"].startswith("Your driver marked you as a no-show for your trip on ")
    assert "charged" not in status_note["body"]
    assert "$" not in status_note["body"]
    assert len(sender.sent) == 1
    assert f"${amount_cents // 100}.{amount_cents % 100:02d}" in sender.sent[0].text
    assert "CAD " not in sender.sent[0].text
    assert "full share" not in sender.sent[0].text


async def test_regular_trip_capture_does_not_send_no_show_notice(
    redis: Redis, session: AsyncSession, sender: FakeEmailSender, new_consumer: NewConsumer
) -> None:
    from events.catalog import PaymentCaptured

    await publish(
        redis,
        PaymentCaptured(
            payment_id=uuid4(),
            request_id=uuid4(),
            trip_id=TRIP,
            rider_id=RIDER,
            driver_id=DRIVER,
            amount_cents=625,
            currency="CAD",
            reason="trip_completed",
            captured_at=DEPARTURE,
        ),
        producer="payments",
    )
    await handle_new_events(new_consumer())
    assert await told(session) == []
    assert sender.sent == []

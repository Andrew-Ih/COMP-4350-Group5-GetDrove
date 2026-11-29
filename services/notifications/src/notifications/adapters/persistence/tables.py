"""SQLAlchemy table definitions for the notifications schema.

Every table belongs to this service's own Postgres schema; no other service reads it.
Alembic autogenerates migrations from ``metadata``.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)

from events.consumer import consumer_tables
from notifications.domain.chat import MAX_MESSAGE_LENGTH, ChatEvent, ChatMessageKind
from notifications.domain.directions import TripDirection
from notifications.domain.notifications import NotificationType
from notifications.domain.reminders import ReminderStatus, ScheduledNotificationType
from notifications.domain.trip_members import TripRole

SCHEMA = "notifications"

metadata = MetaData(
    schema=SCHEMA,
    naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    },
)

# Which events have been handled (so a repeat delivery is skipped, even after a restart)
# and which kept failing (parked after 5 tries). From libs/events.
consumer = consumer_tables(metadata)

_STATUSES = ", ".join(f"'{status}'" for status in ReminderStatus)
_DIRECTIONS = ", ".join(f"'{direction}'" for direction in TripDirection)
_SCHEDULED_TYPES = ", ".join(f"'{kind}'" for kind in ScheduledNotificationType)

# Notifications waiting to be sent at a set time by the scheduler (#149). So far only trip
# reminders (#148), one per accepted request.
scheduled_notifications = Table(
    "scheduled_notifications",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("type", String(30), nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("trip_id", Uuid, nullable=False),
    Column("request_id", Uuid, nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("pickup_label", Text, nullable=False),
    Column("send_at", DateTime(timezone=True), nullable=False),
    Column("status", String(20), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # Who drives, so the reminder can name them (#149). Null for reminders stored before.
    Column("driver_id", Uuid, nullable=True),
    # When it was sent or skipped (#149).
    Column("handled_at", DateTime(timezone=True), nullable=True),
    # Which way the trip goes, so the reminder calls pickup_label a pickup or a drop-off
    # (#355). Null for reminders stored before.
    Column("direction", String(20), nullable=True),
    CheckConstraint(f"status IN ({_STATUSES})", name="valid_status"),
    CheckConstraint(f"type IN ({_SCHEDULED_TYPES})", name="valid_type"),
    CheckConstraint(f"direction IS NULL OR direction IN ({_DIRECTIONS})", name="valid_direction"),
    # A request accepted twice (a repeated event) still gets one reminder.
    UniqueConstraint("type", "request_id", name="uq_scheduled_notifications_type_request_id"),
    # Cancelling a trip cancels its reminders.
    Index("ix_scheduled_notifications_trip_id", "trip_id"),
    # What the scheduler looks for: pending reminders that are due.
    Index(
        "ix_scheduled_notifications_pending_send_at",
        "send_at",
        postgresql_where=text("status = 'pending'"),
    ),
)

_TYPES = ", ".join(f"'{value}'" for value in NotificationType)

# In-app notifications, shown in the bell (#145). Only the user they're for can read them.
notifications = Table(
    "notifications",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("user_id", Uuid, nullable=False),
    Column("type", String(30), nullable=False),
    Column("title", Text, nullable=False),
    Column("body", Text, nullable=False),
    Column("trip_id", Uuid, nullable=True),
    Column("request_id", Uuid, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("read_at", DateTime(timezone=True), nullable=True),
    CheckConstraint(f"type IN ({_TYPES})", name="valid_type"),
    # The bell lists a user's newest notifications.
    Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
    # The bell polls the unread count every few seconds while open; this index holds only
    # unread rows, so counting doesn't read everything the user has ever been sent.
    Index("ix_notifications_unread_user_id", "user_id", postgresql_where=text("read_at IS NULL")),
)

_ROLES = ", ".join(f"'{role}'" for role in TripRole)

# Who is on each trip (#146): the driver and the riders with a seat, from Trips' events.
# Riders who leave stay listed as inactive.
trip_members = Table(
    "trip_members",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    Column("user_id", Uuid, primary_key=True),
    Column("role", String(10), nullable=False),
    Column("active", Boolean, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(f"role IN ({_ROLES})", name="valid_role"),
)

# One row per trip chat (#61): created when the first rider is accepted, read-only once the
# trip is completed or cancelled. Saving a message locks its trip's row first, so messages in
# one trip are committed one after another and their IDs only ever appear in order.
trip_chat_state = Table(
    "trip_chat_state",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    Column("started_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("read_only_since", DateTime(timezone=True), nullable=True),
)

_KINDS = ", ".join(f"'{kind}'" for kind in ChatMessageKind)
_EVENTS = ", ".join(f"'{event}'" for event in ChatEvent)

# Every message in every trip chat (#61): what people wrote, and system messages about what
# happened on the trip (the event and who it's about, turned into a sentence when read).
chat_messages = Table(
    "chat_messages",
    metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("trip_id", Uuid, ForeignKey(trip_chat_state.c.trip_id), nullable=False),
    Column("kind", String(10), nullable=False),
    Column("sender_id", Uuid, nullable=True),
    Column("body", Text, nullable=True),
    Column("event", String(20), nullable=True),
    Column("subject_id", Uuid, nullable=True),
    Column("sent_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(f"kind IN ({_KINDS})", name="valid_kind"),
    CheckConstraint(f"event IS NULL OR event IN ({_EVENTS})", name="valid_event"),
    # A person's message has a sender and text; a system message has an event instead.
    CheckConstraint(
        "(kind = 'message' AND sender_id IS NOT NULL AND body IS NOT NULL AND event IS NULL)"
        " OR (kind = 'system' AND sender_id IS NULL AND body IS NULL AND event IS NOT NULL)",
        name="message_or_system",
    ),
    CheckConstraint(
        f"body IS NULL OR char_length(body) BETWEEN 1 AND {MAX_MESSAGE_LENGTH}",
        name="body_length",
    ),
    # Polling asks for a trip's messages after an ID.
    Index("ix_chat_messages_trip_id_id", "trip_id", "id"),
)

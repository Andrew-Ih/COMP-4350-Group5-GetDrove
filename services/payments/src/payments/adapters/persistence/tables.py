"""SQLAlchemy table definitions for the payments schema.

Every table belongs to this service's own Postgres schema; no other service reads it.
Alembic autogenerates migrations from ``metadata``.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Uuid,
    func,
)

from events.consumer import consumer_tables
from events.outbox import outbox_table

SCHEMA = "payments"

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


payment_holds = Table(
    "payment_holds",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    Column("trip_id", Uuid, nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("driver_id", Uuid, nullable=False),
    Column("amount_cents", Integer, nullable=False),
    Column("currency", String(3), nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("authorize_at", DateTime(timezone=True), nullable=False),
    Column("status", String(20), nullable=False),
    Column("stripe_id", String(255), unique=True),
    Column("release_requested", Boolean, nullable=False, server_default="false"),
    Column("customer_id", String(255)),
    Column("payment_method_id", String(255)),
    Column("first_attempt_at", DateTime(timezone=True)),
    Column("retry_at", DateTime(timezone=True)),
    Column("correlation_id", String(255)),
    # Which way the trip goes, from RequestAccepted, for the driver's earnings (#164). Null
    # for holds saved before it was kept.
    Column("direction", String(20), nullable=True),
    CheckConstraint("amount_cents > 0 AND currency = 'CAD'", name="valid_saved_amount"),
    CheckConstraint(
        "status IN ('SCHEDULED','AUTHORIZED','CAPTURED','RELEASED','FAILED')",
        name="valid_hold_status",
    ),
    CheckConstraint(
        "(customer_id IS NULL) = (payment_method_id IS NULL)", name="complete_card_reference"
    ),
    CheckConstraint(
        "direction IS NULL OR direction IN ('to_campus','from_campus')", name="valid_direction"
    ),
    Index("ix_payment_holds_due", "status", "retry_at"),
)
outbox = outbox_table(metadata)
consumer = consumer_tables(metadata)


cancelled_requests = Table(
    "cancelled_requests",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    Column("trip_id", Uuid, nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("driver_id", Uuid, nullable=False),
)
cancelled_trips = Table(
    "cancelled_trips",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    Column("driver_id", Uuid, nullable=False),
)


earnings_entries = Table(
    "earnings_entries",
    metadata,
    # One entry per charge (#163): PaymentCaptured's payment_id.
    Column("payment_id", Uuid, primary_key=True),
    Column("request_id", Uuid, nullable=False),
    Column("trip_id", Uuid, nullable=False),
    Column("driver_id", Uuid, nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("amount_cents", Integer, nullable=False),
    Column("currency", String(3), nullable=False),
    Column("reason", String(20), nullable=False),
    Column("captured_at", DateTime(timezone=True), nullable=False),
    # The Monday it's paid out (#165).
    Column("settles_on", Date, nullable=False),
    Column("status", String(10), nullable=False),
    Column("settled_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("amount_cents > 0 AND currency = 'CAD'", name="valid_amount"),
    CheckConstraint("reason IN ('trip_completed','no_show')", name="valid_reason"),
    CheckConstraint("status IN ('PENDING','SETTLED')", name="valid_status"),
    CheckConstraint(
        "(status = 'SETTLED') = (settled_at IS NOT NULL)", name="settled_at_when_settled"
    ),
    # A driver's earnings page (#164) and the weekly settlement (#165).
    Index("ix_earnings_entries_driver_captured", "driver_id", "captured_at"),
    Index("ix_earnings_entries_due", "status", "settles_on"),
)


customers = Table(
    "customers",
    metadata,
    Column("user_id", Uuid, primary_key=True),
    Column("stripe_customer_id", String(255), unique=True, nullable=True),
    Column("default_payment_method_id", String(255), nullable=True),
)

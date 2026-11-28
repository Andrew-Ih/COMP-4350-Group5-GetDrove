"""SQLAlchemy table definitions for the trips schema.

Every table belongs to this service's own Postgres schema; no other service reads it.
Alembic autogenerates migrations from ``metadata``.
"""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    func,
    text,
)

from events.consumer import consumer_tables
from events.outbox import outbox_table

SCHEMA = "trips"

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

outbox = outbox_table(metadata)

# Events Trips has handled from other services, and ones that kept failing (libs/events):
# each event changes Trips' data once, even if it's delivered twice.
consumer = consumer_tables(metadata)

# Students approved to drive (#11): Trips' copy of Accounts' decisions, filled from the
# DriverApproved event and emptied by DriverRejected. Posting a trip checks it.
approved_drivers = Table(
    "approved_drivers",
    metadata,
    Column("driver_id", Uuid, primary_key=True),
    Column("approved_at", DateTime(timezone=True), nullable=False),
)

trip_series = Table(
    "trip_series",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("driver_id", Uuid, nullable=False),
    Column("direction", String(20), nullable=False),
    Column("place_label", String(200), nullable=False),
    Column("place_lat", Float, nullable=False),
    Column("place_lng", Float, nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("seats_total", Integer, nullable=False),
    Column("weekdays", JSON, nullable=False),
    Column("end_date", Date, nullable=False),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    CheckConstraint(
        "seats_total BETWEEN 1 AND 6",
        name="valid_series_seats_total",
    ),
    Index("ix_trip_series_driver_id", "driver_id"),
)

trips = Table(
    "trips",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("driver_id", Uuid, nullable=False),
    Column(
        "series_id",
        Uuid,
        ForeignKey("trips.trip_series.id"),
        nullable=True,
    ),
    Index("ix_trips_series_id", "series_id"),
    Column("direction", String(20), nullable=False),
    Column("origin_label", String(200), nullable=False),
    Column("origin_lat", Float, nullable=False),
    Column("origin_lng", Float, nullable=False),
    Column("destination_label", String(200), nullable=False),
    Column("destination_lat", Float, nullable=False),
    Column("destination_lng", Float, nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("estimated_arrival_at", DateTime(timezone=True), nullable=False),
    Column("duration_seconds", Integer, nullable=False),
    Column("distance_meters", Integer, nullable=False),
    Column("seats_total", Integer, nullable=False),
    Column("seats_available", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=True),
    Column("completed_at", DateTime(timezone=True), nullable=True),
    CheckConstraint(
        "completed_at IS NULL OR (started_at IS NOT NULL AND completed_at >= started_at)",
        name="valid_execution_times",
    ),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    CheckConstraint(
        "seats_total BETWEEN 1 AND 6",
        name="valid_seats_total",
    ),
    CheckConstraint(
        "seats_available >= 0 AND seats_available <= seats_total",
        name="valid_seats_available",
    ),
    CheckConstraint(
        "duration_seconds >= 0 AND distance_meters >= 0",
        name="valid_route_metrics",
    ),
    Index("ix_trips_driver_departure", "driver_id", "departure_at"),
)

seat_requests = Table(
    "seat_requests",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "trip_id",
        Uuid,
        ForeignKey("trips.trips.id"),
        nullable=False,
    ),
    Column("rider_id", Uuid, nullable=False),
    Column("status", String(20), nullable=False),
    Column("pickup_label", String(200), nullable=False),
    Column("pickup_lat", Float, nullable=False),
    Column("pickup_lng", Float, nullable=False),
    Column("walk_seconds", Integer, nullable=False),
    Column("rider_distance_meters", Integer, nullable=False),
    Column("detour_seconds", Integer, nullable=True),
    Column("detour_position", Integer, nullable=True),
    Column("pickup_order", Integer, nullable=True),
    Column("amount_cents", Integer, nullable=False),
    Column("currency", String(3), nullable=False),
    Column("cost_explanation", String(1000), nullable=False),
    Column(
        "auto_accepted",
        Boolean,
        nullable=False,
        server_default=text("false"),
    ),
    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
    Column("decided_at", DateTime(timezone=True), nullable=True),
    CheckConstraint(
        "status IN ('pending', 'accepted', 'declined', 'cancelled', 'expired', 'payment_failed')",
        name="valid_request_status",
    ),
    CheckConstraint(
        "length(trim(pickup_label)) > 0",
        name="valid_pickup_label",
    ),
    CheckConstraint(
        "pickup_lat BETWEEN -90 AND 90 AND pickup_lng BETWEEN -180 AND 180",
        name="valid_pickup_coordinates",
    ),
    CheckConstraint(
        "walk_seconds >= 0 AND rider_distance_meters >= 0",
        name="valid_request_metrics",
    ),
    CheckConstraint(
        "detour_seconds IS NULL OR detour_seconds >= 0",
        name="valid_detour_seconds",
    ),
    CheckConstraint(
        "detour_position IS NULL OR detour_position >= 0",
        name="valid_detour_position",
    ),
    CheckConstraint(
        "pickup_order IS NULL OR (status = 'accepted' AND pickup_order >= 1)",
        name="valid_pickup_order",
    ),
    # No two accepted requests on a trip share a place in the pickup order (#310). Checked at
    # commit, because pushing later pickups down (pickup_order + 1) passes through duplicates
    # halfway through the UPDATE.
    UniqueConstraint(
        "trip_id",
        "pickup_order",
        name="uq_seat_requests_trip_id_pickup_order",
        deferrable=True,
        initially="DEFERRED",
    ),
    CheckConstraint(
        "amount_cents >= 0 AND currency = 'CAD'",
        name="valid_request_cost",
    ),
    CheckConstraint(
        "decided_at IS NULL OR decided_at >= created_at",
        name="valid_decision_time",
    ),
    Index(
        "uq_seat_requests_active_trip_rider",
        "trip_id",
        "rider_id",
        unique=True,
        postgresql_where=text("status IN ('pending', 'accepted')"),
    ),
    Index("ix_seat_requests_rider_created", "rider_id", "created_at"),
)


trip_passengers = Table(
    "trip_passengers",
    metadata,
    Column("request_id", Uuid, ForeignKey("trips.seat_requests.id"), primary_key=True),
    Column("trip_id", Uuid, ForeignKey("trips.trips.id"), nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("pickup_label", String(200), nullable=False),
    Column("pickup_order", Integer, nullable=True),
    Column("status", String(20), nullable=False),
    Column("marked_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("trip_id", "rider_id"),
    CheckConstraint("status IN ('waiting', 'picked_up', 'no_show')", name="valid_status"),
    CheckConstraint(
        "(status = 'waiting' AND marked_at IS NULL) OR "
        "(status IN ('picked_up', 'no_show') AND marked_at IS NOT NULL)",
        name="valid_marked_at",
    ),
    CheckConstraint("pickup_order IS NULL OR pickup_order >= 1", name="valid_pickup_order"),
    Index("ix_trip_passengers_trip_id", "trip_id"),
)


# Each driver's auto-accept rules (#42). No row means the defaults: off, 5 minutes, no
# minimum rating. driver_id is an Accounts user, so there's no foreign key (no service reads
# another's tables).
auto_accept_rules = Table(
    "auto_accept_rules",
    metadata,
    Column("driver_id", Uuid, primary_key=True),
    Column("enabled", Boolean, nullable=False),
    Column("max_detour_minutes", Integer, nullable=False),
    Column("min_rating", Float, nullable=True),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    ),
    CheckConstraint("max_detour_minutes BETWEEN 0 AND 30", name="valid_max_detour"),
    CheckConstraint("min_rating IS NULL OR min_rating BETWEEN 1 AND 5", name="valid_min_rating"),
)

"""SQLAlchemy table definitions for the routing schema.

Every table belongs to this service's own Postgres schema; no other service reads it.
Alembic autogenerates migrations from ``metadata``.
"""

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

from events.consumer import consumer_tables

SCHEMA = "routing"

# WGS 84 longitude/latitude, the coordinates OSRM and the frontend use.
SRID = 4326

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

# One driving route per trip (#24). Matching (#25, #26) searches these by location.
routes = Table(
    "routes",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    # The spatial index is declared below, so Alembic sees it like any other index.
    Column("path", Geometry("LINESTRING", srid=SRID, spatial_index=False), nullable=False),
    Column("distance_meters", Integer, nullable=False),
    Column("duration_seconds", Integer, nullable=False),
    # Who sees the whole route, and which end is theirs (#135). Null for routes stored
    # before Sprint 2: then both ends are hidden from everyone.
    Column("driver_id", Uuid, nullable=True),
    Column("direction", String(20), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint(
        "distance_meters >= 0 AND duration_seconds >= 0",
        name="valid_route_metrics",
    ),
    CheckConstraint(
        "direction IS NULL OR direction IN ('to_campus', 'from_campus')",
        name="valid_direction",
    ),
    Index("ix_routes_path", "path", postgresql_using="gist"),
)

# Points every 100 m along each route (#25). Geography, so distances are in meters: finding
# the samples within a corridor's radius of a rider is one ST_DWithin on the GiST index.
route_samples = Table(
    "route_samples",
    metadata,
    Column(
        "trip_id",
        Uuid,
        ForeignKey(routes.c.trip_id, ondelete="CASCADE"),
        nullable=False,
    ),
    Column("seq", Integer, nullable=False),
    Column("point", Geography("POINT", srid=SRID, spatial_index=False), nullable=False),
    Column("offset_meters", Integer, nullable=False),
    Column("offset_seconds", Integer, nullable=False),
    PrimaryKeyConstraint("trip_id", "seq"),
    CheckConstraint(
        "seq >= 0 AND offset_meters >= 0 AND offset_seconds >= 0",
        name="valid_sample",
    ),
    Index("ix_route_samples_point", "point", postgresql_using="gist"),
)
# The pickups the driver accepted, as Trips told us in RequestAccepted (#160, #161). One row
# per request, so seeing the same accept twice changes nothing.
accepted_stops = Table(
    "accepted_stops",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    Column("trip_id", Uuid, nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("lat", Double, nullable=False),
    Column("lng", Double, nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180", name="valid_stop"),
    Column("direction", String(20), nullable=True),
    CheckConstraint(
        "direction IS NULL OR direction IN ('to_campus', 'from_campus')",
        name="valid_stop_direction",
    ),
    Index("ix_accepted_stops_trip_id", "trip_id"),
)

# The current pickup plan of each trip (#160): the pickups in order with their planned
# times. ``frozen`` is set when the trip starts and the plan never changes after that (#161).
stop_sequences = Table(
    "stop_sequences",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    Column("version", Integer, nullable=False),
    Column("stops", JSONB, nullable=False),
    Column("duration_s", Integer, nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("arrival_at", DateTime(timezone=True), nullable=False),
    Column("frozen", Boolean, nullable=False, server_default=text("false")),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("version >= 1 AND duration_s >= 0", name="valid_plan"),
)
# Whether a trip has started or is over (#161). Kept apart from the plan, which may not exist
# yet when TripStarted arrives, so a late or repeated accept can't bring a finished or
# started trip's plan back.
trip_lifecycles = Table(
    "trip_lifecycles",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    Column("state", String(20), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("state IN ('started', 'ended')", name="valid_state"),
)
# Requests that left the trip (cancelled, declined, payment failed) (#161). A late or retried
# RequestAccepted for one of them must not bring the rider back.
removed_requests = Table(
    "removed_requests",
    metadata,
    Column("request_id", Uuid, primary_key=True),
    Column("trip_id", Uuid, nullable=False),
    Column("removed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Index("ix_removed_requests_trip_id", "trip_id"),
)
# Which events this service has handled, and the ones it gave up on (libs/events, #37).
consumer = consumer_tables(metadata)

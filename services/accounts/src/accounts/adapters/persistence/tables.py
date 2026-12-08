"""SQLAlchemy table definitions for the accounts schema.

Every table belongs to this service's own Postgres schema; no other service reads it.
Alembic autogenerates migrations from ``metadata``.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY

from events.consumer import consumer_tables
from events.outbox import outbox_table

SCHEMA = "accounts"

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

users = Table(
    "users",
    metadata,
    Column("id", Uuid, primary_key=True),
    # Stored lowercase (the domain normalizes it), so the unique constraint is
    # case-insensitive in practice. A duplicate becomes the 409 email_taken error.
    Column("email", String(254), nullable=False, unique=True),
    # Argon2id hash (ADR 0020); never the password itself.
    Column("password_hash", String(255), nullable=False),
    Column("first_name", String(50), nullable=False),
    Column("last_name", String(50), nullable=False),
    # Null until the student clicks the verification link; the API's emailVerified
    # is "email_verified_at is not null".
    Column("email_verified_at", DateTime(timezone=True), nullable=True),
    # Every account is a "user"; this adds "admin" to the roles (Sprint 2).
    Column("is_admin", Boolean, nullable=False, server_default=false()),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    ),
)

# Both token tables store only the SHA-256 hash of the token we send; the token
# itself is never saved.

verification_tokens = Table(
    "verification_tokens",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "user_id",
        Uuid,
        ForeignKey(users.c.id, ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    # Set when the link is used or a resend replaces it. Used rows are kept, not
    # deleted, so /auth/verify can tell "already used" (400) from "expired" (410).
    Column("consumed_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

refresh_tokens = Table(
    "refresh_tokens",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column(
        "user_id",
        Uuid,
        ForeignKey(users.c.id, ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    # Set on logout, or when /auth/refresh swaps this token for a new one.
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    # The token that replaced this one. Someone presenting a replaced token is
    # reusing a stolen one, so that user's sessions are ended.
    Column(
        "replaced_by_id",
        Uuid,
        ForeignKey(f"{SCHEMA}.refresh_tokens.id", ondelete="SET NULL"),
        nullable=True,
    ),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

# One row per student who has applied to drive, or saved a vehicle (#8). No row means
# status "none". The documents themselves are in DocumentStorage (#9, ADR 0011); only
# their keys are here.
driver_profiles = Table(
    "driver_profiles",
    metadata,
    Column("user_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), primary_key=True),
    Column("status", String(10), nullable=False),
    Column("licence_key", String(200), nullable=True),
    Column("insurance_key", String(200), nullable=True),
    Column("vehicle_make", String(30), nullable=True),
    Column("vehicle_model", String(30), nullable=True),
    Column("vehicle_colour", String(30), nullable=True),
    Column("vehicle_plate", String(8), nullable=True),
    Column("submitted_at", DateTime(timezone=True), nullable=True),
    Column("reviewed_at", DateTime(timezone=True), nullable=True),
    # The admin who decided. Kept if that admin's account is deleted, as null.
    Column(
        "reviewed_by",
        Uuid,
        ForeignKey(users.c.id, ondelete="SET NULL", name="fk_driver_profiles_reviewed_by_users"),
        nullable=True,
    ),
    Column("rejection_reason", String(500), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    ),
    CheckConstraint("status IN ('none', 'pending', 'approved', 'rejected')", name="status"),
    # The admin page lists applications by status, oldest first (#127).
    Index("ix_driver_profiles_status_submitted_at", "status", "submitted_at"),
)

# Ratings, completed trips and no-shows (#143). No row means all zeros, so existing users
# need no backfill. Ratings and no-shows are recorded from Sprint 3.
reputation = Table(
    "reputation",
    metadata,
    Column("user_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), primary_key=True),
    # Sum and count rather than an average, so adding a rating is exact.
    Column("rating_sum", Integer, nullable=False, server_default="0"),
    Column("rating_count", Integer, nullable=False, server_default="0"),
    Column("trip_count", Integer, nullable=False, server_default="0"),
    Column("no_show_count", Integer, nullable=False, server_default="0"),
    # Trips the student cancelled less than an hour before departure, as a driver (#134).
    Column("late_cancellation_count", Integer, nullable=False, server_default="0"),
    Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    ),
    CheckConstraint(
        "rating_count >= 0 AND trip_count >= 0 AND no_show_count >= 0", name="not_negative"
    ),
    CheckConstraint("late_cancellation_count >= 0", name="late_cancellations_not_negative"),
    # Every rating is 1 to 5, so the average always is too.
    CheckConstraint("rating_sum BETWEEN rating_count AND 5 * rating_count", name="ratings_1_to_5"),
)

# Events waiting to be sent to Redis (libs/events). Saved in the same transaction as
# the change that caused them, e.g. UserRegistered with the new user.
outbox = outbox_table(metadata)

# Completion facts are local event projections, never cross-service foreign keys.
rating_completions = Table(
    "rating_completions",
    metadata,
    Column("trip_id", Uuid, primary_key=True),
    Column("driver_id", Uuid, nullable=False),
    Column("rider_ids", ARRAY(Uuid), nullable=False),
    Column("departure_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=False),
    Column("direction", String(20), nullable=True),
    CheckConstraint("direction IN ('to_campus', 'from_campus')", name="direction"),
)

# One lock and visibility boundary per driver-rider pair, not per whole trip.
rating_windows = Table(
    "rating_windows",
    metadata,
    Column(
        "trip_id",
        Uuid,
        ForeignKey(rating_completions.c.trip_id, ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("rider_id", Uuid, primary_key=True),
    Column("closes_at", DateTime(timezone=True), nullable=False),
    Column("reveals_at", DateTime(timezone=True), nullable=False),
    Index("ix_rating_windows_reveals_at", "reveals_at"),
)

ratings = Table(
    "ratings",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("trip_id", Uuid, nullable=False),
    Column("rider_id", Uuid, nullable=False),
    Column("rater_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), nullable=False),
    Column("ratee_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), nullable=False),
    Column("stars", Integer, nullable=False),
    Column("comment", String(500), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["trip_id", "rider_id"],
        [rating_windows.c.trip_id, rating_windows.c.rider_id],
        ondelete="CASCADE",
    ),
    UniqueConstraint("trip_id", "rater_id", "ratee_id", name="uq_ratings_trip_rater_ratee"),
    CheckConstraint("stars BETWEEN 1 AND 5", name="stars"),
    CheckConstraint("rater_id <> ratee_id", name="not_self"),
    Index("ix_ratings_ratee_id", "ratee_id"),
)

consumer = consumer_tables(metadata)


blocks = Table(
    "blocks",
    metadata,
    Column("blocker_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), primary_key=True),
    Column("blocked_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), primary_key=True),
    Column("blocked_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("blocker_id <> blocked_id", name="not_self"),
    Index("ix_blocks_blocked_id", "blocked_id"),
)

reports = Table(
    "reports",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("reporter_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), nullable=False),
    Column("user_id", Uuid, ForeignKey(users.c.id, ondelete="CASCADE"), nullable=False),
    Column("reason", String(30), nullable=False),
    Column("trip_id", Uuid, nullable=True),
    Column("details", String(1000), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("reporter_id <> user_id", name="not_self"),
    CheckConstraint(
        "reason IN ('unsafe_driving', 'no_show', 'harassment', 'inappropriate', 'other')",
        name="reason",
    ),
)

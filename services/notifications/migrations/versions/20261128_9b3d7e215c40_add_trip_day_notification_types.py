"""add the trip-day notification types

trip_started, rider_picked_up, rider_no_show and trip_completed, for the trip-day
notifications (#158). Autogenerate doesn't see a changed check constraint, so it's by hand.

Revision ID: 9b3d7e215c40
Revises: 6e0c41a9d7b2
Create Date: 2026-11-28 21:45:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "9b3d7e215c40"
down_revision: str | None = "6e0c41a9d7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BEFORE = (
    "'seat_requested', 'request_accepted', 'request_declined', 'request_cancelled', 'request_expired', 'trip_cancelled', 'driver_approved', 'driver_rejected', 'payment_failed', 'trip_reminder'"
)
_AFTER = (
    "'seat_requested', 'request_accepted', 'request_declined', 'request_cancelled', 'request_expired', 'trip_cancelled', 'driver_approved', 'driver_rejected', 'payment_failed', 'trip_reminder', 'trip_started', 'rider_picked_up', 'rider_no_show', 'trip_completed'"
)


def _types(values: str) -> None:
    op.drop_constraint(
        op.f("ck_notifications_valid_type"), "notifications", type_="check", schema="notifications"
    )
    op.create_check_constraint(
        op.f("ck_notifications_valid_type"),
        "notifications",
        f"type IN ({values})",
        schema="notifications",
    )


def upgrade() -> None:
    _types(_AFTER)


def downgrade() -> None:
    # Fails if a notification of one of these types exists: remove those first.
    _types(_BEFORE)

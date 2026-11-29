"""add request_expired to the notification types

A rider's pending request expires when the driver starts the trip first (#156); the bell
tells them (#158). Autogenerate doesn't see a changed check constraint, so it's by hand.

Revision ID: 6e0c41a9d7b2
Revises: 2b45264823f2
Create Date: 2026-11-28 19:30:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "6e0c41a9d7b2"
down_revision: str | None = "2b45264823f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BEFORE = (
    "'seat_requested', 'request_accepted', 'request_declined', 'request_cancelled', "
    "'trip_cancelled', 'driver_approved', 'driver_rejected', 'payment_failed', 'trip_reminder'"
)
_AFTER = (
    "'seat_requested', 'request_accepted', 'request_declined', 'request_cancelled', "
    "'request_expired', 'trip_cancelled', 'driver_approved', 'driver_rejected', "
    "'payment_failed', 'trip_reminder'"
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
    # Fails if a request_expired notification exists: remove those first.
    _types(_BEFORE)

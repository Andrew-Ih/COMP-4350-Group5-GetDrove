"""Trip execution timestamps and the immutable start roster (#156).

Revision ID: a15600000001
Revises: 7da7a5edbcf9
"""

from alembic import op
import sqlalchemy as sa

revision = "a15600000001"
down_revision = "7da7a5edbcf9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("started_at", sa.DateTime(timezone=True)), schema="trips")
    op.add_column("trips", sa.Column("completed_at", sa.DateTime(timezone=True)), schema="trips")
    op.create_check_constraint(
        op.f("ck_trips_valid_execution_times"),
        "trips",
        "completed_at IS NULL OR (started_at IS NOT NULL AND completed_at >= started_at)",
        schema="trips",
    )
    op.create_table(
        "trip_passengers",
        sa.Column(
            "request_id", sa.Uuid(), sa.ForeignKey("trips.seat_requests.id"), primary_key=True
        ),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("trips.trips.id"), nullable=False),
        sa.Column("rider_id", sa.Uuid(), nullable=False),
        sa.Column("pickup_label", sa.String(200), nullable=False),
        sa.Column("pickup_order", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("marked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("trip_id", "rider_id", name="uq_trip_passengers_trip_id"),
        sa.CheckConstraint(
            "status IN ('waiting', 'picked_up', 'no_show')",
            name=op.f("ck_trip_passengers_valid_status"),
        ),
        sa.CheckConstraint(
            "(status = 'waiting' AND marked_at IS NULL) OR "
            "(status IN ('picked_up', 'no_show') AND marked_at IS NOT NULL)",
            name=op.f("ck_trip_passengers_valid_marked_at"),
        ),
        sa.CheckConstraint(
            "pickup_order IS NULL OR pickup_order >= 1",
            name=op.f("ck_trip_passengers_valid_pickup_order"),
        ),
        schema="trips",
    )
    op.create_index("ix_trip_passengers_trip_id", "trip_passengers", ["trip_id"], schema="trips")


def downgrade() -> None:
    op.drop_table("trip_passengers", schema="trips")
    op.drop_constraint(
        op.f("ck_trips_valid_execution_times"), "trips", schema="trips", type_="check"
    )
    op.drop_column("trips", "completed_at", schema="trips")
    op.drop_column("trips", "started_at", schema="trips")

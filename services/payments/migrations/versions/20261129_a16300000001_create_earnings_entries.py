"""Drivers' earnings: one entry per charge, paid out weekly (#163, #165)."""

import sqlalchemy as sa
from alembic import op

revision = "a16300000001"
down_revision = "a15115400001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "earnings_entries",
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("trip_id", sa.Uuid(), nullable=False),
        sa.Column("driver_id", sa.Uuid(), nullable=False),
        sa.Column("rider_id", sa.Uuid(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settles_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "amount_cents > 0 AND currency = 'CAD'",
            name=op.f("ck_earnings_entries_valid_amount"),
        ),
        sa.CheckConstraint(
            "reason IN ('trip_completed','no_show')",
            name=op.f("ck_earnings_entries_valid_reason"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','SETTLED')", name=op.f("ck_earnings_entries_valid_status")
        ),
        sa.CheckConstraint(
            "(status = 'SETTLED') = (settled_at IS NOT NULL)",
            name=op.f("ck_earnings_entries_settled_at_when_settled"),
        ),
        sa.PrimaryKeyConstraint("payment_id", name=op.f("pk_earnings_entries")),
        schema="payments",
    )
    op.create_index(
        "ix_earnings_entries_driver_captured",
        "earnings_entries",
        ["driver_id", "captured_at"],
        schema="payments",
    )
    op.create_index(
        "ix_earnings_entries_due", "earnings_entries", ["status", "settles_on"], schema="payments"
    )


def downgrade() -> None:
    op.drop_index("ix_earnings_entries_due", table_name="earnings_entries", schema="payments")
    op.drop_index(
        "ix_earnings_entries_driver_captured", table_name="earnings_entries", schema="payments"
    )
    op.drop_table("earnings_entries", schema="payments")

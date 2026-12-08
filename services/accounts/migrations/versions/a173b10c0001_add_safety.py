"""Add private safety records.

Revision ID: a173b10c0001
Revises: a167d0b1e001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a173b10c0001"
down_revision: str | None = "a167d0b1e001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "blocks",
        sa.Column(
            "blocker_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "blocked_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("blocker_id <> blocked_id", name=op.f("ck_blocks_not_self")),
        schema="accounts",
    )
    op.create_index("ix_blocks_blocked_id", "blocks", ["blocked_id"], schema="accounts")
    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "reporter_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(30), nullable=False),
        sa.Column("trip_id", sa.Uuid(), nullable=True),
        sa.Column("details", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("reporter_id <> user_id", name=op.f("ck_reports_not_self")),
        sa.CheckConstraint(
            "reason IN ('unsafe_driving', 'no_show', 'harassment', 'inappropriate', 'other')",
            name=op.f("ck_reports_reason"),
        ),
        schema="accounts",
    )


def downgrade() -> None:
    op.drop_table("reports", schema="accounts")
    op.drop_index("ix_blocks_blocked_id", table_name="blocks", schema="accounts")
    op.drop_table("blocks", schema="accounts")

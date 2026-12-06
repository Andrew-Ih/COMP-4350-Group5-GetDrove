"""add trip lifecycles

Whether each trip has started or ended, apart from its pickup plan (#161).

Revision ID: c52e8f1a7d34
Revises: a41c7e9d2b60
Create Date: 2026-11-30 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'c52e8f1a7d34'
down_revision: str | None = 'a41c7e9d2b60'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('trip_lifecycles',
    sa.Column('trip_id', sa.Uuid(), nullable=False),
    sa.Column('state', sa.String(length=20), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("state IN ('started', 'ended')", name=op.f('ck_trip_lifecycles_valid_state')),
    sa.PrimaryKeyConstraint('trip_id', name=op.f('pk_trip_lifecycles')),
    schema='routing'
    )


def downgrade() -> None:
    op.drop_table('trip_lifecycles', schema='routing')
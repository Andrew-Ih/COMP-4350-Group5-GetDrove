"""add removed requests

The requests that left a trip (cancelled, declined or payment failed), so a late or retried
RequestAccepted can't bring the rider back (#161).

Revision ID: d63f9a2b8e45
Revises: c52e8f1a7d34
Create Date: 2026-11-30 19:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd63f9a2b8e45'
down_revision: str | None = 'c52e8f1a7d34'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('removed_requests',
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('trip_id', sa.Uuid(), nullable=False),
    sa.Column('removed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('request_id', name=op.f('pk_removed_requests')),
    schema='routing'
    )
    op.create_index('ix_removed_requests_trip_id', 'removed_requests', ['trip_id'], unique=False, schema='routing')


def downgrade() -> None:
    op.drop_index('ix_removed_requests_trip_id', table_name='removed_requests', schema='routing')
    op.drop_table('removed_requests', schema='routing')
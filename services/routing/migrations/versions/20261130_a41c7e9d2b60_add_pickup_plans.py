"""add accepted stops and stop sequences

The pickups each trip's driver has accepted, and the pickup order and planned times worked
out from them (#160, #161).

Revision ID: a41c7e9d2b60
Revises: 3b7e1c9a52d4
Create Date: 2026-11-30 16:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'a41c7e9d2b60'
down_revision: str | None = '3b7e1c9a52d4'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('accepted_stops',
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('trip_id', sa.Uuid(), nullable=False),
    sa.Column('rider_id', sa.Uuid(), nullable=False),
    sa.Column('lat', sa.Double(), nullable=False),
    sa.Column('lng', sa.Double(), nullable=False),
    sa.Column('departure_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('direction', sa.String(length=20), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180', name=op.f('ck_accepted_stops_valid_stop')),
    sa.CheckConstraint("direction IS NULL OR direction IN ('to_campus', 'from_campus')", name=op.f('ck_accepted_stops_valid_stop_direction')),
    sa.PrimaryKeyConstraint('request_id', name=op.f('pk_accepted_stops')),
    schema='routing'
    )
    op.create_index('ix_accepted_stops_trip_id', 'accepted_stops', ['trip_id'], unique=False, schema='routing')
    op.create_table('stop_sequences',
    sa.Column('trip_id', sa.Uuid(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('stops', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('duration_s', sa.Integer(), nullable=False),
    sa.Column('departure_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('arrival_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('frozen', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('version >= 1 AND duration_s >= 0', name=op.f('ck_stop_sequences_valid_plan')),
    sa.PrimaryKeyConstraint('trip_id', name=op.f('pk_stop_sequences')),
    schema='routing'
    )


def downgrade() -> None:
    op.drop_table('stop_sequences', schema='routing')
    op.drop_index('ix_accepted_stops_trip_id', table_name='accepted_stops', schema='routing')
    op.drop_table('accepted_stops', schema='routing')
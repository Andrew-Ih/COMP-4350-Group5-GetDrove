"""create trip chat tables

The trip group chat (#61): trip_chat_state (one row per chat, read-only once the trip is
completed or cancelled) and chat_messages (what people wrote and system messages).

Revision ID: ffbc676b3bf7
Revises: 6e0c41a9d7b2
Create Date: 2026-11-28 20:36:15.910244
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'ffbc676b3bf7'
down_revision: str | None = '6e0c41a9d7b2'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('trip_chat_state',
    sa.Column('trip_id', sa.Uuid(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('read_only_since', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('trip_id', name=op.f('pk_trip_chat_state')),
    schema='notifications'
    )
    op.create_table('chat_messages',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('trip_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=10), nullable=False),
    sa.Column('sender_id', sa.Uuid(), nullable=True),
    sa.Column('body', sa.Text(), nullable=True),
    sa.Column('event', sa.String(length=20), nullable=True),
    sa.Column('subject_id', sa.Uuid(), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(kind = 'message' AND sender_id IS NOT NULL AND body IS NOT NULL AND event IS NULL) OR (kind = 'system' AND sender_id IS NULL AND body IS NULL AND event IS NOT NULL)", name=op.f('ck_chat_messages_message_or_system')),
    sa.CheckConstraint("event IS NULL OR event IN ('rider_joined', 'rider_left', 'trip_completed', 'trip_cancelled')", name=op.f('ck_chat_messages_valid_event')),
    sa.CheckConstraint("kind IN ('message', 'system')", name=op.f('ck_chat_messages_valid_kind')),
    sa.CheckConstraint('body IS NULL OR char_length(body) BETWEEN 1 AND 500', name=op.f('ck_chat_messages_body_length')),
    sa.ForeignKeyConstraint(['trip_id'], ['notifications.trip_chat_state.trip_id'], name=op.f('fk_chat_messages_trip_id_trip_chat_state')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chat_messages')),
    schema='notifications'
    )
    op.create_index('ix_chat_messages_trip_id_id', 'chat_messages', ['trip_id', 'id'], unique=False, schema='notifications')


def downgrade() -> None:
    op.drop_index('ix_chat_messages_trip_id_id', table_name='chat_messages', schema='notifications')
    op.drop_table('chat_messages', schema='notifications')
    op.drop_table('trip_chat_state', schema='notifications')

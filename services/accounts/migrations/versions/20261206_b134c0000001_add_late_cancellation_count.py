"""add late cancellation count

Revision ID: b134c0000001
Revises: a173b10c0001
Create Date: 2026-12-06 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'b134c0000001'
down_revision: str | None = 'a173b10c0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Existing drivers start at zero, like the other reputation counters (#134).
    op.add_column(
        'reputation',
        sa.Column('late_cancellation_count', sa.Integer(), server_default='0', nullable=False),
        schema='accounts',
    )
    op.create_check_constraint(
        op.f('ck_reputation_late_cancellations_not_negative'),
        'reputation',
        'late_cancellation_count >= 0',
        schema='accounts',
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f('ck_reputation_late_cancellations_not_negative'),
        'reputation',
        type_='check',
        schema='accounts',
    )
    op.drop_column('reputation', 'late_cancellation_count', schema='accounts')

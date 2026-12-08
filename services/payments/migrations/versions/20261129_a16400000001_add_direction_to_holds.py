"""Which way each hold's trip goes, for the driver's earnings (#164).

Nullable: holds saved before this don't know it; the earnings show them as "to campus".
"""

import sqlalchemy as sa
from alembic import op

revision = "a16400000001"
down_revision = "a16300000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payment_holds",
        sa.Column("direction", sa.String(length=20), nullable=True),
        schema="payments",
    )
    op.create_check_constraint(
        op.f("ck_payment_holds_valid_direction"),
        "payment_holds",
        "direction IS NULL OR direction IN ('to_campus','from_campus')",
        schema="payments",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_payment_holds_valid_direction"), "payment_holds", type_="check", schema="payments"
    )
    op.drop_column("payment_holds", "direction", schema="payments")

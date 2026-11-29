"""Allow payment capture notifications for no-show charges."""
from alembic import op

revision = "a15500000001"
down_revision = "2b45264823f2"
branch_labels = None
depends_on = None

OLD = "'seat_requested', 'request_accepted', 'request_declined', 'request_cancelled', 'trip_cancelled', 'driver_approved', 'driver_rejected', 'payment_failed', 'trip_reminder'"


def upgrade() -> None:
    op.drop_constraint('ck_notifications_valid_type', 'notifications', schema='notifications')
    op.create_check_constraint('ck_notifications_valid_type', 'notifications',
                               f"type IN ({OLD}, 'payment_captured')", schema='notifications')


def downgrade() -> None:
    op.execute("DELETE FROM notifications.notifications WHERE type = 'payment_captured'")
    op.drop_constraint('ck_notifications_valid_type', 'notifications', schema='notifications')
    op.create_check_constraint('ck_notifications_valid_type', 'notifications',
                               f"type IN ({OLD})", schema='notifications')

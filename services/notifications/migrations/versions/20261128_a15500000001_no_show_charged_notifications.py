"""Allow no_show_charged notifications for actual no-show charges."""
from alembic import op

revision = "a15500000001"
down_revision = "ffbc676b3bf7"
branch_labels = None
depends_on = None

OLD = "'seat_requested', 'request_accepted', 'request_declined', 'request_cancelled', 'trip_cancelled', 'driver_approved', 'driver_rejected', 'payment_failed', 'trip_reminder', 'request_expired', 'trip_started', 'rider_picked_up', 'rider_no_show', 'trip_completed'"


def upgrade() -> None:
    op.drop_constraint(op.f('ck_notifications_valid_type'), 'notifications', type_='check', schema='notifications')
    op.create_check_constraint(op.f('ck_notifications_valid_type'), 'notifications',
                               f"type IN ({OLD}, 'no_show_charged')", schema='notifications')


def downgrade() -> None:
    op.execute("DELETE FROM notifications.notifications WHERE type = 'no_show_charged'")
    op.drop_constraint(op.f('ck_notifications_valid_type'), 'notifications', type_='check', schema='notifications')
    op.create_check_constraint(op.f('ck_notifications_valid_type'), 'notifications',
                               f"type IN ({OLD})", schema='notifications')

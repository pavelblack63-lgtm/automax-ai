"""Make webhook event replay protection unique per organization/provider/event."""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("webhook_events") as batch:
        batch.create_unique_constraint(
            "uq_webhook_event",
            ["organization_id", "provider", "event_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("webhook_events") as batch:
        batch.drop_constraint("uq_webhook_event", type_="unique")

"""Make webhook event replay protection unique per organization/provider/event."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messenger_connections") as batch:
        batch.add_column(sa.Column("webhook_secret_enc", sa.LargeBinary(), nullable=True))
    with op.batch_alter_table("webhook_events") as batch:
        batch.create_unique_constraint(
            "uq_webhook_event",
            ["organization_id", "provider", "event_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("webhook_events") as batch:
        batch.drop_constraint("uq_webhook_event", type_="unique")

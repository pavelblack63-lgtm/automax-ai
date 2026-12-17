"""Telegram and MAX messenger connections."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("messenger_connections", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("branch_id", sa.Integer(), sa.ForeignKey("branches.id", ondelete="CASCADE")), sa.Column("provider", sa.String(30), nullable=False), sa.Column("token_enc", sa.LargeBinary(), nullable=False), sa.Column("webhook_url", sa.String(500)), sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.false()), sa.Column("last_event_at", sa.DateTime(timezone=True)), sa.Column("last_error", sa.String(1000)), sa.CheckConstraint("provider IN ('TELEGRAM', 'MAX')", name="ck_messenger_provider"))


def downgrade() -> None:
    op.drop_table("messenger_connections")

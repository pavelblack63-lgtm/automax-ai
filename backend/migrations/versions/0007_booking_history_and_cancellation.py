"""Booking history, cancellation reason and updated_at trigger support."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("bookings") as batch:
        batch.add_column(sa.Column("cancellation_reason", sa.Text(), nullable=True))

    op.create_table(
        "booking_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("booking_id", sa.Integer(), sa.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("from_starts_at", sa.DateTime(timezone=True)),
        sa.Column("from_ends_at", sa.DateTime(timezone=True)),
        sa.Column("to_starts_at", sa.DateTime(timezone=True)),
        sa.Column("to_ends_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_booking_history_booking", "booking_history", ["booking_id"])
    op.create_index("ix_booking_history_org", "booking_history", ["organization_id"])


def downgrade() -> None:
    op.drop_index("ix_booking_history_org", table_name="booking_history")
    op.drop_index("ix_booking_history_booking", table_name="booking_history")
    op.drop_table("booking_history")
    with op.batch_alter_table("bookings") as batch:
        batch.drop_column("cancellation_reason")

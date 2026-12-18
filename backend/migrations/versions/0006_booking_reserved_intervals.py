"""Persist service-buffer reservation intervals and booking conflict indexes."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("bookings") as batch:
        batch.add_column(sa.Column("reserved_starts_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("reserved_ends_at", sa.DateTime(timezone=True), nullable=True))

    op.execute("UPDATE bookings SET reserved_starts_at = starts_at WHERE reserved_starts_at IS NULL")
    op.execute("UPDATE bookings SET reserved_ends_at = ends_at WHERE reserved_ends_at IS NULL")

    with op.batch_alter_table("bookings") as batch:
        batch.alter_column("reserved_starts_at", existing_type=sa.DateTime(timezone=True), nullable=False)
        batch.alter_column("reserved_ends_at", existing_type=sa.DateTime(timezone=True), nullable=False)

    op.create_index("ix_booking_employee_interval", "bookings", ["organization_id", "employee_id", "reserved_starts_at", "reserved_ends_at"])
    op.create_index("ix_booking_resource_interval", "bookings", ["organization_id", "resource_id", "reserved_starts_at", "reserved_ends_at"])


def downgrade() -> None:
    op.drop_index("ix_booking_resource_interval", table_name="bookings")
    op.drop_index("ix_booking_employee_interval", table_name="bookings")
    with op.batch_alter_table("bookings") as batch:
        batch.drop_column("reserved_ends_at")
        batch.drop_column("reserved_starts_at")

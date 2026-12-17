"""Catalog, employees, resources and compatibility tables."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("service_categories", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("name", sa.String(200), nullable=False))
    op.create_table("services", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("category_id", sa.Integer(), sa.ForeignKey("service_categories.id", ondelete="SET NULL")), sa.Column("name", sa.String(200), nullable=False), sa.Column("description", sa.Text()), sa.Column("price_type", sa.String(30), nullable=False, server_default="fixed"), sa.Column("price", sa.Integer()), sa.Column("duration_min", sa.Integer(), nullable=False), sa.Column("buffer_before_min", sa.Integer(), nullable=False, server_default="0"), sa.Column("buffer_after_min", sa.Integer(), nullable=False, server_default="0"), sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table("employees", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("branch_id", sa.Integer(), sa.ForeignKey("branches.id", ondelete="CASCADE"), nullable=False), sa.Column("first_name", sa.String(100), nullable=False), sa.Column("last_name", sa.String(100), nullable=False), sa.Column("phone", sa.String(50)), sa.Column("photo_url", sa.String(500)), sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table("employee_services", sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True), sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="CASCADE"), primary_key=True))
    op.create_table("resources", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), sa.Column("branch_id", sa.Integer(), sa.ForeignKey("branches.id", ondelete="CASCADE"), nullable=False), sa.Column("name", sa.String(200), nullable=False), sa.Column("type", sa.String(100), nullable=False), sa.Column("description", sa.Text()), sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table("resource_services", sa.Column("resource_id", sa.Integer(), sa.ForeignKey("resources.id", ondelete="CASCADE"), primary_key=True), sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="CASCADE"), primary_key=True))


def downgrade() -> None:
    op.drop_table("resource_services")
    op.drop_table("resources")
    op.drop_table("employee_services")
    op.drop_table("employees")
    op.drop_table("services")
    op.drop_table("service_categories")

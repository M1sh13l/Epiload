"""Explicit transport employee assignment; legacy trips require dispatcher confirmation."""
from alembic import op
import sqlalchemy as sa
revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("transport_assignment",
        sa.Column("trip_id", sa.Integer(), sa.ForeignKey("ambulance_trip.id"), primary_key=True),
        sa.Column("staff_id", sa.Integer(), sa.ForeignKey("staff.id"), nullable=False),
        sa.Column("assigned_by", sa.String(60), sa.ForeignKey("account.username"), nullable=False),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_transport_assignment_staff_id", "transport_assignment", ["staff_id"])


def downgrade():
    op.drop_index("ix_transport_assignment_staff_id", table_name="transport_assignment")
    op.drop_table("transport_assignment")

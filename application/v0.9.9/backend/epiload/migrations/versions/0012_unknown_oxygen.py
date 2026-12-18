"""Preserve missing oxygen support instead of asserting room air."""
from alembic import op
import sqlalchemy as sa
revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table("vital_sign") as batch:
        batch.alter_column("on_oxygen", existing_type=sa.Boolean(), nullable=True)

def downgrade():
    # Cannot faithfully translate unknown into a boolean. Refuse destructive downgrade.
    conn = op.get_bind()
    if conn.execute(sa.text("SELECT COUNT(*) FROM vital_sign WHERE on_oxygen IS NULL")).scalar():
        raise RuntimeError("Unknown oxygen observations exist; restore a pre-upgrade backup instead.")
    with op.batch_alter_table("vital_sign") as batch:
        batch.alter_column("on_oxygen", existing_type=sa.Boolean(), nullable=False)

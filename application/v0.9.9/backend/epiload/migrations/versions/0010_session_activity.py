"""Track server-side inactivity; revoke legacy sessions on upgrade."""
from alembic import op
import sqlalchemy as sa
revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("auth_session", sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(sa.text("DELETE FROM auth_session"))

def downgrade():
    op.execute(sa.text("DELETE FROM auth_session"))
    op.drop_column("auth_session", "last_activity_at")

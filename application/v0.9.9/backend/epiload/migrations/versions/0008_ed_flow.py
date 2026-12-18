"""Separate ED simulation observations, without changing inpatient inventory.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('ed_flow_snapshot',
        sa.Column('hospital_id', sa.String(16), sa.ForeignKey('hospital.id'), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('episode_id', sa.String(40), nullable=False),
        *[sa.Column(k, sa.Integer(), nullable=False) for k in ('staffed','occupied','waiting','arrivals','exits','left_before')],
        sa.Column('source', sa.String(40), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('hospital_id', 'day'),
        sa.CheckConstraint('staffed > 0 AND occupied >= 0 AND occupied <= staffed', name='ck_ed_capacity'),
        sa.CheckConstraint('waiting >= 0 AND arrivals >= 0 AND exits >= 0 AND left_before >= 0 AND left_before <= exits', name='ck_ed_flow'),
        sa.CheckConstraint("source = 'synthetic_ed_flow_v1'", name='ck_ed_source'))


def downgrade():
    op.drop_table('ed_flow_snapshot')

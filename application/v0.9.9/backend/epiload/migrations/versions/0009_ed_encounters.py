"""Patient-level ED encounters, events and daily reconciliation.
Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa
revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    # NULL remains allowed for regional/admin identities; no shared employee record.
    op.create_index('uq_account_staff','account',['staff_id'],unique=True)
    op.create_table('ed_encounter', sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('patient_id',sa.String(24),sa.ForeignKey('patient.id'),nullable=False),
        sa.Column('hospital_id',sa.String(16),sa.ForeignKey('hospital.id'),nullable=False),
        sa.Column('state',sa.String(16),nullable=False),sa.Column('slot',sa.Integer()),
        sa.Column('opened_at',sa.DateTime(timezone=True),nullable=False),sa.Column('closed_at',sa.DateTime(timezone=True)),
        sa.Column('disposition',sa.String(24)),
        sa.CheckConstraint("state IN ('waiting','treatment','closed')",name='ck_ed_encounter_state'),
        sa.CheckConstraint("(state = 'treatment' AND slot IS NOT NULL AND slot > 0) OR (state != 'treatment' AND slot IS NULL)",name='ck_ed_encounter_slot'),
        sa.CheckConstraint("(state = 'closed' AND closed_at IS NOT NULL) OR (state != 'closed' AND closed_at IS NULL)",name='ck_ed_encounter_closed'))
    for name,cols,where in [('uq_ed_active_patient',['patient_id'],"state != 'closed'"),('uq_ed_active_slot',['hospital_id','slot'],'slot IS NOT NULL')]:
        op.create_index(name,'ed_encounter',cols,unique=True,sqlite_where=sa.text(where),postgresql_where=sa.text(where))
    op.create_table('ed_encounter_event',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('encounter_id',sa.Integer(),sa.ForeignKey('ed_encounter.id'),nullable=False),
        sa.Column('hospital_id',sa.String(16),sa.ForeignKey('hospital.id'),nullable=False),
        sa.Column('at',sa.DateTime(timezone=True),nullable=False),sa.Column('action',sa.String(24),nullable=False),
        sa.Column('waiting_delta',sa.Integer(),nullable=False),sa.Column('occupied_delta',sa.Integer(),nullable=False),
        sa.Column('actor',sa.String(60),nullable=False),
        sa.CheckConstraint("action IN ('arrive','assign','release','admit','transfer','discharge','left_before')",name='ck_ed_event_action'))
    op.create_index('ix_ed_event_hospital_at','ed_encounter_event',['hospital_id','at'])
    op.create_table('ed_reconciliation',sa.Column('hospital_id',sa.String(16),sa.ForeignKey('hospital.id'),primary_key=True),
        sa.Column('day',sa.Date(),primary_key=True),sa.Column('tracked_occupied',sa.Integer(),nullable=False),
        sa.Column('tracked_waiting',sa.Integer(),nullable=False),
        sa.CheckConstraint('tracked_occupied >= 0 AND tracked_waiting >= 0',name='ck_ed_reconciliation_nonnegative'))


def downgrade():
    op.drop_index('uq_account_staff',table_name='account')
    op.drop_table('ed_reconciliation')
    op.drop_table('ed_encounter_event')
    op.drop_table('ed_encounter')

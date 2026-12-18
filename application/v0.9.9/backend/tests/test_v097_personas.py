"""Verify the two physician personas absent from seeded demo sign-ins, on test DB only."""
import pytest
from sqlalchemy import select
from epiload.db import transaction, utcnow
from epiload.tables import Account, Staff
from epiload.permissions import PERSONAS
from test_permissions import test_permission_matrix as verify_matrix

@pytest.mark.parametrize('position',['resident','specialist'])
def test_unseeded_physician_persona(api,position):
    username='qa-'+position
    with transaction() as s:
        linked=select(Account.staff_id).where(Account.staff_id.is_not(None))
        st=s.scalars(select(Staff).where(Staff.hospital_id=='JED06',Staff.active==True,Staff.role=='physician',Staff.position==position,Staff.id.not_in(linked))).first()
        assert st is not None, 'No available test staff record'
        template=s.get(Account,'jed06-clinician')
        s.add(Account(username=username,display_name=st.display_name,role='clinician',hospital_id=st.hospital_id,password_hash=template.password_hash,must_change_password=False,active=True,created_at=utcnow(),staff_id=st.id,email=st.email,approval_status='approved'))
    me=api.req('GET','/auth/me',username)
    assert me['persona']==position and set(me['permissions'])==PERSONAS[position]['perms']
    assert api.req('GET','/schedule/me',username)['staff']['id']==me['staff_id']
    assert api.req('GET','/me/profile',username)['position']==position
    verify_matrix(api,username)

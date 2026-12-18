from sqlalchemy import select
from epiload.db import transaction
from epiload.tables import Account,Staff,EDEncounter
from epiload.security import account_staff_valid
from conftest import NEEDS


def test_all_hospital_accounts_linked_and_invalid_creation_rejected(api):
    with transaction() as s:
        rows=s.scalars(select(Account).where(Account.hospital_id.is_not(None))).all()
        assert rows and all(account_staff_valid(s,a) for a in rows if a.active)
        assert len({a.staff_id for a in rows})==len(rows)
        linked=s.get(Staff,s.get(Account,'jed06-nurse').staff_id).employee_no
    body={'username':'v093-test-nurse','display_name':'Test nurse','role':'nurse','hospital_id':'JED06','temporary_password':'Temp-Pass-2026'}
    api.req('POST','/admin/users','admin',body,422)
    api.req('POST','/admin/users','admin',{**body,'employee_no':linked},409)
    api.req('POST','/admin/users','admin',{**body,'employee_no':linked,'hospital_id':'JED02'},422)


def test_ed_discharge_and_abandonment(api):
    p=api.req('POST','/patients','jed06-nurse',api.reg())['id']
    api.req('POST',f'/patients/{p}/ed-action','jed06-nurse',{'action':'discharge'},403)
    api.req('POST',f'/patients/{p}/ed-action','jed06-clinician',{'action':'discharge'},409)
    api.req('POST',f'/patients/{p}/ed-action','jed06-nurse',{'action':'left_before'})
    api.req('POST',f'/patients/{p}/ed-action','jed06-nurse',{'action':'left_before'},409)
    p2,aid,_=api.patient();api.confirm(p2,aid)
    api.req('POST',f'/patients/{p2}/ed-action','jed06-clinician',{'action':'discharge'})
    with transaction() as s:
        for pid,disp in [(p,'left_before'),(p2,'discharge')]:
            e=s.scalars(select(EDEncounter).where(EDEncounter.patient_id==pid)).one()
            assert e.state=='closed' and e.disposition==disp and e.slot is None

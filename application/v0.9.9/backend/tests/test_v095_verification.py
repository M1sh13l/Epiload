"""v0.9.5 focused regression; no real patient data."""
from datetime import timedelta
from sqlalchemy import select
from epiload.db import transaction, utcnow, aware
from epiload.tables import AuthSession, Bed, Patient, Appointment, Staff
from epiload.security import digest
from epiload import config
from conftest import NEEDS


def test_session_inactivity_and_absolute_expiry(api):
    # Independent session: do not overwrite the shared API fixture's tokens.
    def sign_in():
        r = api.c.post('/api/auth/login', json={'username':'jed06-nurse','password':'Demo-Pass-2026'})
        assert r.status_code == 200, r.text
        token = r.json()['token']
        return digest(token), {'Authorization':'Bearer '+token}
    key,h = sign_in()
    with transaction() as s:
        row = s.get(AuthSession,key)
        old = utcnow()-timedelta(minutes=2)
        row.last_activity_at = old
        absolute = aware(row.expires_at)
    assert api.c.get('/api/network', headers=h).status_code == 200
    with transaction() as s:
        row=s.get(AuthSession,key)
        assert aware(row.last_activity_at)==old and aware(row.expires_at)==absolute
    assert api.c.post("/api/auth/activity",headers=h).status_code==200
    with transaction() as s:
        row=s.get(AuthSession,key)
        assert aware(row.last_activity_at)>old and aware(row.expires_at)==absolute
        row.last_activity_at=utcnow()-timedelta(minutes=config.SESSION_IDLE_MINUTES+1)
    for _ in range(2):
        assert api.c.get('/api/network',headers=h).status_code==401
    key,h=sign_in()
    with transaction() as s:
        s.get(AuthSession,key).expires_at=utcnow()-timedelta(seconds=1)
    assert api.c.get('/api/network',headers=h).status_code==401


def test_discharge_cleaning_no_bypass(api):
    pid,aid,_=api.patient('jed05-nurse')
    api.confirm(pid,aid,who='jed05-clinician')
    api.req('POST',f'/patients/{pid}/admit','jed05-clinician',NEEDS)
    with transaction() as s:
        bid=s.scalar(select(Bed.id).where(Bed.patient_id==pid))
    api.req('POST',f'/patients/{pid}/discharge','jed05-clinician')
    with transaction() as s:
        b=s.get(Bed,bid)
        assert (b.status,b.unavailable_reason,b.patient_id)==('out_of_service','cleaning',None)
    assert bid in [b['id'] for b in api.req('GET','/bed-board','jed05-bed-manager')['cleaning']]
    api.req('PATCH',f'/beds/{bid}','jed05-bed-manager',{'status':'available'},409)
    api.req('POST',f'/beds/{bid}/ready','jed06-bed-manager',status=403)
    api.req('POST',f'/beds/{bid}/ready','jed05-nurse',status=403)
    api.req('POST',f'/beds/{bid}/ready','jed05-bed-manager')
    api.req('POST',f'/beds/{bid}/ready','jed05-bed-manager',status=409)
    with transaction() as s:
        b=s.get(Bed,bid);assert (b.status,b.unavailable_reason,b.patient_id)==('available',None,None)


def test_outpatient_old_hospital_cannot_view_or_modify_transferred_patient(api):
    from datetime import datetime
    pid=api.req('POST','/patients','jed05-nurse',{**api.reg(), 'encounter':'clinic'})['id']
    # Represent an appointment left behind when the patient moved to another hospital.
    with transaction() as s:
        p=s.get(Patient,pid)
        doc=s.scalar(select(Staff).where(Staff.hospital_id=='JED05',Staff.role=='physician'))
        a=Appointment(hospital_id='JED05',patient_id=pid,clinic='General',physician_staff_id=doc.id,
                      start_at=utcnow()+timedelta(minutes=3),reason='Synthetic historical appointment',status='booked')
        s.add(a);s.flush();aid=a.id
        day=aware(a.start_at).astimezone(config.TIMEZONE).date().isoformat()
        p.hospital_id='JED06'
    assert all(x['id']!=aid for x in api.req('GET',f'/outpatients?day={day}','jed05-nurse')['appointments'])
    api.req('POST',f'/appointments/{aid}','jed05-nurse',{'action':'arrive'},403)
    with transaction() as s: assert s.get(Appointment,aid).status=='booked'

"""Small actual SQLite API smoke test independent of expensive full demo seeding.
Run from backend: python -m scripts.verify_v096_minimal
Never touches an existing application database. Uses real migrations and FastAPI handlers.
"""
import os,tempfile
from datetime import timedelta
from pathlib import Path
with tempfile.TemporaryDirectory(prefix='epiload-v096-') as tmp:
    os.environ['DATABASE_URL']='sqlite:///'+str(Path(tmp)/'smoke.sqlite3')
    os.environ['EPILOAD_RUNTIME_DIR']=tmp
    os.environ['EPILOAD_SCHEDULER']='0'
    os.environ['EPILOAD_HOSTED_DEMO']='0'
    from alembic import command
    from sqlalchemy import select,text
    from epiload.migrate import alembic_config,upgrade
    from epiload.db import transaction,utcnow,aware
    from epiload.tables import Account,AuthSession,Hospital,Department,Room,Staff,Patient,Bed,Allocation,Appointment,ClinicalOrder,Transfer,Audit
    from epiload.security import hash_password,digest
    from epiload import config
    from epiload.main import app
    from fastapi.testclient import TestClient
    command.upgrade(alembic_config(),'0009')
    with transaction() as s:
        s.execute(text("INSERT INTO account(username,display_name,role,password_hash,must_change_password,active,failed_attempts,created_at,approval_status) VALUES ('legacy','Legacy','admin','unused',0,1,0,CURRENT_TIMESTAMP,'approved')"))
        s.execute(text("INSERT INTO auth_session(token_hash,username,expires_at,created_at) VALUES ('legacy','legacy','2099-01-01 00:00:00',CURRENT_TIMESTAMP)"))
    command.upgrade(alembic_config(),'0010')
    upgrade()
    with transaction() as s:
        assert s.get(Account,'legacy') and not s.get(AuthSession,'legacy')
        assert s.execute(text('select version_num from alembic_version')).scalar()=='0011'
        print('PASS migration 0009 -> 0011; old account preserved and legacy session revoked',flush=True)
        now=utcnow()
        for hid in ['JED05','JED06']:
            s.add(Hospital(id=hid,name=hid,short_name=hid,latitude=21.5,longitude=39.2,created_at=now));s.flush()
            d=Department(hospital_id=hid,kind='general',name='General',beds_per_nurse=4,verified_at=now);s.add(d);s.flush()
            r=Room(department_id=d.id,label='G-01');s.add(r);s.flush()
            for role,job,position in [('nurse','Staff Nurse','staff_nurse'),('clinician','Consultant','consultant'),('bed_manager','Bed Manager',None),('manager','Hospital Manager',None),('coordinator','Transfer Coordinator',None),('dispatcher','Ambulance Dispatcher',None)]:
                st=Staff(hospital_id=hid,department_id=d.id,code=hid+role,display_name=job,role={'nurse':'nurse','clinician':'physician'}.get(role,'other'),job_title=job,position=position,on_shift=True)
                s.add(st);s.flush()
                name=hid.lower()+'-'+role
                s.add(Account(username=name,display_name=job,role=role,hospital_id=hid,staff_id=st.id,password_hash=hash_password('Synthetic-Only-2026'),must_change_password=False,created_at=now))
            p=Patient(id=hid+'-patient',mrn=hid+'-mrn',hospital_id=hid,age=40,sex='Male',status='admitted',department_kind='general',specialty='general_medicine',created_at=now,created_by='seed',full_name='Synthetic Patient');s.add(p);s.flush()
            bed=Bed(room_id=r.id,label=hid+'-bed',status='occupied',patient_id=p.id);s.add(bed);s.flush()
            s.add(Allocation(patient_id=p.id,hospital_id=hid,bed_id=bed.id,started_at=now,start_reason='admission'))
            if hid=='JED05': bid=bed.id
        a=Appointment(hospital_id='JED05',patient_id='JED06-patient',clinic='General',start_at=now,reason='Synthetic historical appointment',status='booked');s.add(a);s.flush();aid=a.id
    # Not entering lifespan deliberately: only the minimal migrated fixture is used.
    c=TestClient(app)
    def login(name):
        r=c.post('/api/auth/login',json={'username':name,'password':'Synthetic-Only-2026'});assert r.status_code==200,r.text
        return {'Authorization':'Bearer '+r.json()['token']}
    def req(method,path,h,status=200,body=None):
        r=c.request(method,'/api'+path,headers=h,json=body);assert r.status_code==status,(path,r.status_code,r.text);return r.json()
    nurse=login('jed05-nurse'); physician=login('jed05-clinician'); bm=login('jed05-bed_manager'); other=login('jed06-bed_manager')
    key=digest(nurse['Authorization'][7:])
    with transaction() as s:
        row=s.get(AuthSession,key);old=utcnow()-timedelta(minutes=2);row.last_activity_at=old;absolute=aware(row.expires_at)
    req('GET','/auth/me',nurse)
    with transaction() as s:
        assert aware(s.get(AuthSession,key).last_activity_at)==old
    req('POST','/auth/activity',nurse)
    with transaction() as s:
        row=s.get(AuthSession,key);assert aware(row.last_activity_at)>old and aware(row.expires_at)==absolute
        row.last_activity_at=utcnow()-timedelta(minutes=16)
    req('GET','/auth/me',nurse,401);req('GET','/auth/me',nurse,401)
    nurse=login('jed05-nurse')
    key=digest(nurse['Authorization'][7:])
    with transaction() as s: s.get(AuthSession,key).expires_at=utcnow()-timedelta(seconds=1)
    req('GET','/auth/me',nurse,401)
    print('PASS login, activity refresh, inactivity denial, repeated denial and absolute expiration',flush=True)
    nurse=login('jed05-nurse')
    pid='JED05-patient'
    req('GET',f'/patients/{pid}/chart',nurse,403)
    req('GET',f'/patients/{pid}',nurse,403)
    req('POST',f'/patients/{pid}/assign-me',nurse)
    req('GET',f'/patients/{pid}/chart',nurse)
    req('GET',f'/patients/{pid}',nurse)
    with transaction() as s:
        p=s.get(Patient,pid);p.national_id='1000000008';p.diagnosis='SYNTHETIC-PRIVATE-DIAGNOSIS';p.allergies='SYNTHETIC-PRIVATE-ALLERGY'
        s.add(Audit(at=utcnow(),actor='system',hospital_id='JED05',event='synthetic_test',entity=pid,detail='SYNTHETIC-PRIVATE-NARRATIVE'))
        o=ClinicalOrder(patient_id=pid,category='lab',description='Synthetic diagnostic order',status='new',ordered_by='jed05-clinician',ordered_at=utcnow());s.add(o);s.flush();oid=o.id
        t=Transfer(id='synthetic-transfer',patient_id=pid,origin='JED05',destination='JED06',assessment_id='synthetic',confirmed_level=3,state='requested',department_kind='general',specialty='general_medicine',needs_vent=False,needs_isolation=False,needs_advanced=False,requested_by='jed05-coordinator',created_at=utcnow(),updated_at=utcnow(),reason='SYNTHETIC-PRIVATE-REASON');s.add(t)
    manager=login('jed05-manager');coordinator=login('jed05-coordinator');dispatcher=login('jed05-dispatcher')
    for h in (manager,coordinator):
        row=req('GET',f'/patients/{pid}',h)
        assert row['full_name']==pid and 'national_id' not in row and not row['diagnosis'] and not row['allergies']
        assert 'SYNTHETIC-PRIVATE' not in str(row),row
        assert req('GET','/patients?q=1000000008',h)['total']==0
        req('GET',f'/patients/{pid}/chart',h,403)
    assert all('detail' not in r and r['entity'] is None for r in req('GET','/audit',manager))
    row=req('GET','/transfers',dispatcher)[0]
    assert row['patient_id'] is None and row['patient_name'] is None and row['reason'] is None and row['handover'] is None
    row=req('GET','/transfers',coordinator)[0]
    assert set(row['handover'])=={'name','mrn','confirmed_level'}
    req('POST',f'/orders/{oid}/acknowledge',nurse)
    req('POST',f'/orders/{oid}/complete',nurse,403)
    req('POST',f'/orders/{oid}/complete',physician,403)
    with transaction() as s:
        assert s.get(ClinicalOrder,oid).status=='acknowledged'
        s.delete(s.get(Transfer,'synthetic-transfer'))
    print('PASS assigned chart, operational patient redaction/search, audit minimization, transfer role disclosure and diagnostic completion denial',flush=True)
    req('POST','/patients/JED05-patient/discharge',physician)
    with transaction() as s:
        b=s.get(Bed,bid);assert (b.status,b.unavailable_reason,b.patient_id)==('out_of_service','cleaning',None)
        assert s.get(Patient,'JED05-patient').status=='discharged'
    req('PATCH',f'/beds/{bid}',bm,409,{'status':'available'})
    req('POST',f'/beds/{bid}/ready',other,403);req('POST',f'/beds/{bid}/ready',nurse,403)
    assert bid in [x['id'] for x in req('GET','/bed-board',bm)['cleaning']]
    req('POST',f'/beds/{bid}/ready',bm);req('POST',f'/beds/{bid}/ready',bm,409)
    with transaction() as s:
        b=s.get(Bed,bid);assert (b.status,b.unavailable_reason,b.patient_id)==('available',None,None)
    print('PASS discharge -> cleaning, generic bypass denied, wrong hospital and role denied, ready and duplicate denied',flush=True)
    day=now.astimezone(config.TIMEZONE).date().isoformat()
    assert all(x['id']!=aid for x in req('GET',f'/outpatients?day={day}',nurse)['appointments'])
    req('POST',f'/appointments/{aid}',nurse,403,{'action':'arrive'})
    with transaction() as s:
        assert s.get(Appointment,aid).status=='booked'
        assert not s.execute(text('PRAGMA foreign_key_check')).all()
    print('PASS previous hospital outpatient read and mutation denied; foreign keys intact',flush=True)
    # Exercise the actual recommendation feasibility rules under simulated pressure.
    from epiload.inventory import fit_reasons
    from epiload.tables import Capability
    with transaction() as s:
        d=s.scalar(select(Department).where(Department.hospital_id=='JED05',Department.kind=='general'))
        s.add(Capability(hospital_id='JED05',specialty='general_medicine'))
        s.flush()
        assert not fit_reasons(s,'JED05','general','general_medicine',False,False)
        assert 'No isolation bed' in fit_reasons(s,'JED05','general','general_medicine',False,True)
        assert 'No ventilator' in fit_reasons(s,'JED05','general','general_medicine',True,False)
        assert 'Specialty unavailable' in fit_reasons(s,'JED05','general','critical_care',False,False)
        nurse_staff=s.scalar(select(Staff).where(Staff.hospital_id=='JED05',Staff.role=='nurse'))
        nurse_staff.on_shift=False;s.flush()
        assert 'No staffed bed' in fit_reasons(s,'JED05','general','general_medicine',False,False)
        d.verified_at=utcnow()-timedelta(hours=25);s.flush()
        assert 'Stale capacity (verification required)' in fit_reasons(s,'JED05','general','general_medicine',False,False)
    print('PASS existing feasibility rules: isolation/ventilator/specialty shortages, zero staffed capacity, stale capacity',flush=True)
    command.downgrade(alembic_config(),'0009')
    with transaction() as s:
        assert s.execute(text('select version_num from alembic_version')).scalar()=='0009'
        assert 'last_activity_at' not in [r[1] for r in s.execute(text('PRAGMA table_info(auth_session)'))]
        assert s.execute(text('select count(*) from auth_session')).scalar()==0
        assert s.execute(text('select count(*) from patient')).scalar()==2
    print('PASS downgrade revokes sessions, preserves patients',flush=True)
    c.close()
    from epiload.db import engine
    engine.dispose()

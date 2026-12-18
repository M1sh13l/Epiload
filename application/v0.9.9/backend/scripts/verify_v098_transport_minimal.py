"""Real API + migration tests on a disposable minimal SQLite fixture, no model/data edits."""
import os, tempfile
from pathlib import Path
from datetime import timedelta
with tempfile.TemporaryDirectory(prefix='epiload-v098-') as tmp:
    os.environ.update(DATABASE_URL='sqlite:///'+str(Path(tmp)/'test.sqlite3'), EPILOAD_RUNTIME_DIR=tmp,
                      EPILOAD_SCHEDULER='0', EPILOAD_ROSTER_SYNC='0', EPILOAD_HOSTED_DEMO='0', EPILOAD_LOGIN_RATE_PER_MINUTE='1000')
    from sqlalchemy import select, text
    from alembic import command
    from epiload.migrate import alembic_config,upgrade
    from epiload.db import transaction,utcnow
    from epiload.tables import Hospital,Department,Room,Bed,Patient,Staff,Account,Transfer,Ambulance,AmbulanceTrip,TransportAssignment,Assessment,TransferEvent
    from epiload.security import hash_password
    from epiload.main import app
    from fastapi.testclient import TestClient
    command.upgrade(alembic_config(),'0010')
    now=utcnow(); password='Synthetic-Local-Only-2026'; hashed=hash_password(password); ids={}
    with transaction() as s:
        for hid in ('JED02','JED06'):
            s.add(Hospital(id=hid,name=hid,short_name=hid,latitude=21.5,longitude=39.2,created_at=now));s.flush()
            for kind in ('general','icu'):
                d=Department(hospital_id=hid,kind=kind,name=kind,beds_per_nurse=4,verified_at=now);s.add(d);s.flush()
                r=Room(department_id=d.id,label='01');s.add(r);s.flush()
                s.add(Bed(room_id=r.id,label='01',status='available'))
                if hid=='JED06' and kind=='general': dep=d.id
        for name,hid,role,title,staffrole,position in [('dispatch','JED06','dispatcher','Ambulance Dispatcher','other',None),('crew-one','JED06','transport','Transport Medical Team','other',None),('crew-two','JED06','transport','Transport Medical Team','other',None),('foreign','JED02','transport','Transport Medical Team','other',None),('doctor','JED06','clinician','Resident','physician','resident')]:
            st=Staff(hospital_id=hid,department_id=dep if name=='doctor' else None,code=name,display_name=name,role=staffrole,job_title=title,position=position,active=True,on_shift=True);s.add(st);s.flush();ids[name]=st.id
            s.add(Account(username=name,display_name=name,role=role,hospital_id=hid,staff_id=st.id,password_hash=hashed,must_change_password=False,active=True,approval_status='approved',created_at=now))
        p=Patient(id='SYN-P1',mrn='SYN-M1',hospital_id='JED06',age=40,sex='Male',status='waiting',full_name='Synthetic only',created_at=now,created_by='seed');s.add(p);s.flush()
        a=Ambulance(id='SYN-A1',hospital_id='JED06',call_sign='Synthetic vehicle',status='reserved');s.add(a);s.flush()
        t=Transfer(id='SYN-T1',patient_id=p.id,origin='JED06',destination='JED02',assessment_id='SYN-AS',confirmed_level=3,state='accepted',department_kind='general',specialty='general_medicine',needs_vent=False,needs_isolation=False,needs_advanced=False,requested_by='seed',created_at=now,updated_at=now,review_status='clinically_accepted',ambulance_id=a.id,reserved_until=now+timedelta(hours=1));s.add(t);s.flush()
        s.add(AmbulanceTrip(transfer_id=t.id,ambulance_id=a.id,crew='legacy free text',status='assigned',assigned_by='dispatch',assigned_at=now))
    upgrade()
    with transaction() as s:
        assert s.execute(text('select version_num from alembic_version')).scalar()=='0011'
        assert s.get(Transfer,'SYN-T1') and s.scalar(select(AmbulanceTrip)).crew=='legacy free text'
        assert s.scalar(select(TransportAssignment)) is None
    print('PASS migration 0010 -> 0011 preserves legacy trip, no invented crew assignment',flush=True)
    c=TestClient(app);headers={}
    for name in ids:
        r=c.post('/api/auth/login',json={'username':name,'password':password});assert r.status_code==200,(name,r.status_code);headers[name]={'Authorization':'Bearer '+r.json()['token']}
    def req(method,path,who,status=200,body=None):
        r=c.request(method,'/api'+path,headers=headers[who],json=body);assert r.status_code==status,(method,path,who,r.status_code,r.text);return r.json()
    def act(who,action,status=200,**kw):return req('POST','/transfers/SYN-T1/action',who,status,{'action':action,**kw})
    def queue(who):return req('GET','/transfer-center',who)['transfers']
    assert not queue('crew-one') and not queue('crew-two') and not queue('foreign')
    assert 'Authorised transport employee is not assigned' in queue('dispatch')[0]['blockers']
    act('crew-one','depart',403)
    act('dispatch','assign_crew',422,reason='Test ambiguity')
    act('dispatch','assign_crew',422,crew_staff_id=ids['foreign'],reason='Wrong hospital')
    act('dispatch','assign_crew',422,crew_staff_id=ids['doctor'],reason='Wrong role')
    act('dispatch','assign_crew',crew_staff_id=ids['crew-one'],reason='Assign legacy employee')
    assert queue('crew-one')[0]['handover']['name']=='Synthetic only'
    assert not queue('crew-two') and not req('GET','/transfers','crew-two')
    assert not req('GET','/transfer-center','crew-two')['ambulances']
    act('crew-two','depart',403);act('crew-two','transit_update',403,text='not allowed')
    act('crew-two','assign_crew',403,crew_staff_id=ids['crew-two'],reason='Not authorised')
    act('dispatch','assign_crew',crew_staff_id=ids['crew-two'],reason='Shift handover')
    assert not queue('crew-one') and queue('crew-two')
    act('crew-one','depart',403)
    with transaction() as s: s.get(Account,'crew-two').active=False
    req('GET','/transfer-center','crew-two',401)
    assert 'Authorised transport employee is not assigned' in queue('dispatch')[0]['blockers']
    act('dispatch','depart',409)
    act('dispatch','assign_crew',crew_staff_id=ids['crew-one'],reason='Replace inactive employee')
    assert queue('crew-one') and queue('dispatch')[0]['transport']['reporting_staff_id']==ids['crew-one']
    with transaction() as s:
        assert s.get(Transfer,'SYN-T1').state=='accepted' and s.get(Ambulance,'SYN-A1').status=='reserved'
        assert s.scalar(select(TransportAssignment)).staff_id==ids['crew-one']
        assert len(s.scalars(select(TransferEvent).where(TransferEvent.kind=='assign_crew')).all())==3
        assert not s.execute(text('PRAGMA foreign_key_check')).all()
    print('PASS actual login, legacy fail-closed, selection ambiguity, wrong role/hospital, same-hospital object denial, queue/list/fleet privacy, reassignment and deactivation, blocked departure and unchanged reservation, audit events',flush=True)
    # Cross-unit transfer review: a resident in general medicine may not access an admitted ICU patient.
    with transaction() as s:
        p=s.get(Patient,'SYN-P1');p.status='admitted';p.department_kind='icu'
    req('GET','/patients/SYN-P1/transfer-review','doctor',403)
    req('POST','/patients/SYN-P1/transfer-review','doctor',403,{'initiation':'outbreak','reason':'Synthetic'})
    req('POST','/patients/SYN-P1/transfer-review/decision','doctor',403,{'suitable':False,'rationale':'Synthetic'})
    req('POST','/patients/SYN-P1/transfer-review/cancel','doctor',403,{'reason':'Synthetic'})
    assert not queue('doctor')
    print('PASS cross-unit physician review reads, writes and referral queue denied',flush=True)
    command.downgrade(alembic_config(),'0010')
    with transaction() as s:
        assert s.execute(text('select version_num from alembic_version')).scalar()=='0010'
        assert s.get(Transfer,'SYN-T1') and s.scalar(select(AmbulanceTrip))
        assert not s.execute(text('PRAGMA foreign_key_check')).all()
    print('PASS migration rollback 0011 -> 0010 preserves trip and transfer; assignment table intentionally removed',flush=True)

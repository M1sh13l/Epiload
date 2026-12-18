"""Focused ED tests on isolated SQLite, no full network seed required."""
from datetime import datetime,timedelta,timezone
from contextlib import contextmanager
import pytest
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi.testclient import TestClient
from epiload import ed_flow,routes
from epiload.main import app
from epiload.security import current_user,User
from epiload.tables import Base,Hospital,EDFlowSnapshot,Alert,Department,ForecastRun

@pytest.fixture
def db(tmp_path):
    eng=create_engine(f'sqlite:///{tmp_path / "ed.db"}')
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        for hid in (*ed_flow.CAPACITY,'JED99'):
            s.add(Hospital(id=hid,name=hid,short_name=hid,latitude=0,longitude=0,active=True,created_at=ed_flow.utcnow()))
        s.commit()
        yield s
    eng.dispose()

def test_clock():
    t=datetime(2026,12,12,4,59,tzinfo=timezone.utc)
    assert ed_flow.observation_day(t).isoformat()=='2026-12-11'
    assert ed_flow.observation_day(t+timedelta(minutes=1)).isoformat()=='2026-12-12'

def test_seven_hospitals_and_conservation(db):
    assert ed_flow.ensure_history(db)==147
    assert ed_flow.ensure_history(db)==0
    for hid in ed_flow.CAPACITY:
        rows=db.scalars(select(EDFlowSnapshot).where(EDFlowSnapshot.hospital_id==hid).order_by(EDFlowSnapshot.day)).all()
        assert len(rows)==21
        for a,b in zip(rows,rows[1:]):
            assert (b.day-a.day).days==1
            assert a.occupied+a.waiting+b.arrivals-b.exits==b.occupied+b.waiting
            assert 0<=b.occupied<=b.staffed and 0<=b.left_before<=b.exits
            assert b.source==ed_flow.SOURCE
    assert db.scalar(select(func.count()).select_from(EDFlowSnapshot))==147

def test_rollover(db):
    end=ed_flow.observation_day()
    ed_flow.ensure_history(db,end-timedelta(days=1))
    before=ed_flow.view(db,'JED06')
    assert before['forecast']['status']=='Unavailable'
    assert ed_flow.ensure_history(db,end)==7
    after=ed_flow.view(db,'JED06')
    assert after['history'][:-1]==before['history'][1:]
    assert after['forecast']['status']=='research_forecast'

def test_real_frozen_inference(db):
    from epiload.selected_adapter import verify_selected
    assert verify_selected()['ok']
    ed_flow.ensure_history(db)
    hashes=set()
    for hid in ed_flow.CAPACITY:
        v=ed_flow.view(db,hid); f=v['forecast']
        assert f['status']=='research_forecast',f
        assert f['hospital_id']==hid and f['as_of']==v['current']['date']
        assert len(f['days'])==7 and not v['automatic_notifications'] and not v['transfer_eligible']
        assert not f['overload_warning']['notification_enabled']
        assert all(0<=r['occupancy_or_demand_pct']<=100.000001 for r in f['days'])
        assert all(r['date']==(ed_flow.observation_day()+timedelta(days=i)).isoformat() for i,r in enumerate(f['days'],1))
        assert f['input_hash']==ed_flow.view(db,hid)['forecast']['input_hash']
        hashes.add(f['input_hash'])
    assert len(hashes)==7
    assert ed_flow.view(db,'JED99')['forecast']['status']=='Unavailable'
    for cls in (Alert,Department,ForecastRun):
        assert db.scalar(select(func.count()).select_from(cls))==0

def test_invalid_flow_and_gap(db):
    ed_flow.ensure_history(db)
    row=db.get(EDFlowSnapshot,('JED06',ed_flow.observation_day()))
    row.arrivals+=1;db.flush()
    assert 'flow-balance' in ed_flow.view(db,'JED06')['forecast']['reason']
    row.arrivals-=1
    db.delete(db.get(EDFlowSnapshot,('JED06',ed_flow.observation_day()-timedelta(days=2))))
    db.flush()
    assert ed_flow.view(db,'JED06')['forecast']['status']=='Unavailable'

def test_constraints(db):
    ed_flow.ensure_history(db)
    r=db.get(EDFlowSnapshot,('JED06',ed_flow.observation_day()));r.occupied=r.staffed+1
    with pytest.raises(IntegrityError):db.flush()
    db.rollback()

def test_endpoint_scope(db,monkeypatch):
    ed_flow.ensure_history(db)
    @contextmanager
    def transaction():yield db
    monkeypatch.setattr(routes,'transaction',transaction)
    client=TestClient(app)
    try:
        assert client.get('/api/forecasts/JED06/ed').status_code==401
        app.dependency_overrides[current_user]=lambda:User('manager','Manager','manager','JED06',False)
        assert client.get('/api/forecasts/JED02/ed').status_code==403
        r=client.get('/api/forecasts/JED06/ed')
        assert r.status_code==200 and len(r.json()['forecast']['days'])==7
        app.dependency_overrides[current_user]=lambda:User('regional','Regional','regional',None,False)
        assert client.get('/api/forecasts/JED02/ed').status_code==200
        assert client.get('/api/forecasts/JED98/ed').status_code==404
    finally:
        app.dependency_overrides.pop(current_user,None)
        client.close()

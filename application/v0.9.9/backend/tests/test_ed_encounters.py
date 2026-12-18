from datetime import timedelta
from sqlalchemy import select,func
from fastapi import HTTPException
import pytest
from epiload import ed_flow, ed_encounters as ed
from epiload.tables import Patient,EDEncounter,EDEncounterEvent,EDFlowSnapshot,EDReconciliation
from test_ed_flow import db


def patient(s,pid,hid='JED06'):
    p=Patient(id=pid,mrn=pid,hospital_id=hid,age=40,sex='Male',status='waiting',created_at=ed.utcnow(),created_by='test')
    s.add(p);s.flush();return p


def test_live_encounter_lifecycle(db):
    ed_flow.ensure_history(db); initial=ed.live(db,'JED06');p=patient(db,'P1')
    e=ed.open_encounter(db,p,'nurse');assert ed.live(db,'JED06')['waiting']==initial['waiting']+1
    with pytest.raises(HTTPException):ed.open_encounter(db,p,'nurse')
    if initial['available']:
        ed.assign(db,p,'nurse');assert ed.live(db,'JED06')['occupied']==initial['occupied']+1
        with pytest.raises(HTTPException):ed.assign(db,p,'nurse')
        ed.release(db,p,'nurse');assert not ed.describe(db,e)['can_leave_before']
        with pytest.raises(HTTPException):ed.close(db,p,'nurse','left_before')
        ed.assign(db,p,'nurse')
    ed.close(db,p,'physician','admit');assert ed.active(db,p.id) is None
    assert ed.live(db,'JED06')==initial
    assert ed.close(db,p,'physician','admit') is None
    assert e.disposition=='admit'


def test_cutoff_reconciliation_and_no_double_count(db,monkeypatch):
    day=ed_flow.observation_day();prev=day-timedelta(days=1)
    ed_flow.ensure_history(db,prev)
    p=patient(db,'P1');q=patient(db,'P2')
    when=ed.cutoff(day)-timedelta(hours=1)
    monkeypatch.setattr(ed,'utcnow',lambda:when)
    monkeypatch.setattr(ed_flow,'observation_day',lambda:prev)
    ed.open_encounter(db,p,'nurse');ed.open_encounter(db,q,'nurse')
    if ed.live(db,'JED06')['available']>0: ed.assign(db,p,'nurse')
    ed.close(db,q,'nurse','left_before');q.status='discharged'
    before=ed.live(db,'JED06');monkeypatch.setattr(ed_flow,'observation_day',lambda:day)
    assert ed_flow.ensure_history(db,day)==7
    r=db.get(EDReconciliation,('JED06',day));assert (r.tracked_occupied,r.tracked_waiting)==(before['tracked_occupied'],before['tracked_waiting'])
    a=db.get(EDFlowSnapshot,('JED06',prev));b=db.get(EDFlowSnapshot,('JED06',day))
    assert a.occupied+a.waiting+b.arrivals-b.exits==b.occupied+b.waiting
    live=ed.live(db,'JED06');assert live['occupied']==b.occupied and live['waiting']==b.waiting
    assert ed_flow.view(db,'JED06')['forecast']['status']=='research_forecast'
    assert ed_flow.ensure_history(db,day)==0


def test_full_capacity_and_unique_slots(db):
    ed_flow.ensure_history(db);initial=ed.live(db,'JED06');slots=[]
    for i in range(initial['available']+1):
        p=patient(db,f'P{i}');ed.open_encounter(db,p,'nurse')
        if i==initial['available']:
            with pytest.raises(HTTPException) as ex:ed.assign(db,p,'nurse')
            assert ex.value.status_code==409
        else:slots.append(ed.assign(db,p,'nurse').slot)
    assert len(slots)==len(set(slots));assert ed.live(db,'JED06')['available']==0


def test_cutover_idempotent(db):
    ed_flow.ensure_history(db);p=patient(db,'P1');assert ed.backfill(db)==1;assert ed.backfill(db)==0
    assert db.scalar(select(func.count()).select_from(EDEncounterEvent))==1
    assert ed.active(db,p.id).state=='waiting'

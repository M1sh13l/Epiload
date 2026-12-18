"""Integration and provenance checks for selected research models, synthetic use only."""
import copy
from datetime import date, timedelta
from unittest.mock import patch
import pytest
from conftest import SAMPLE
from epiload import frozen_models as fm
from epiload.selected_adapter import M1,M2,forecast,ed_demo,run_triage

def test_selected_artifact_manifest():
    assert fm.verify_artifacts()['ok']

def test_direct_inpatient_selected():
    for dep in ['general','icu']:
        history=[dict(day=str(date.today()-timedelta(days=13-i)),staffed=40,occupied=30) for i in range(14)]
        result=forecast(dep,history,'JED06')
        assert result['model_version']==M2 and 'ensemble' in result['daily_model'] and len(result['daily'])==7
        assert all(x['predicted_interval'] for x in result['daily'])
        assert forecast(dep,history[:-1])['status']=='Unavailable'

def test_selected_triage_and_no_automatic_confirmation(api):
    pid,aid,r=api.patient()
    assert r['primary_source']==M1 and r['suggested_level'] in range(1,6)
    assert api.req('GET',f'/patients/{pid}','jed06-nurse')['confirmed_level'] is None
    api.confirm(pid,aid)
    assert api.req('GET',f'/patients/{pid}','jed06-nurse')['confirmed_level']==3

def test_selected_triage_safety_precheck():
    s=copy.deepcopy(SAMPLE);s.update(synthetic=True,patient_id='DEMO-P',assessor_id='DEMO-N',age=50,sex='Female')
    s['observations']['severe_bleeding']='yes'
    with patch('epiload.selected_adapter.triage_model',side_effect=AssertionError('must not call classifier')):
        r=run_triage(s)
    assert r['screen']['action']=='immediate_escalation' and r['suggested_level'] is None

def test_ed_research_endpoint_not_live_or_transfer_eligible(api):
    api.req('GET','/research/ed-forecast',status=401)
    r=api.req('GET','/research/ed-forecast','jed06-manager')
    assert r['model_version']==M2 and not r['transfer_eligible'] and len(r['history'])==14
    f=r['forecast'];assert len(f['days'])==7 and f['actual_today']['simulated'] and not f['overload_warning']['notification_enabled']
    api.req('GET','/research/ed-forecast?episode_id=missing','jed06-manager',status=422)
    assert forecast('ed',[])['status']=='Unavailable'

def test_api_forecast_is_selected_and_scope_explicit(api):
    f=api.req('GET','/forecasts/JED06','jed06-manager')
    for k in ['general','icu']:
        assert f[k]['forecast']['model_version']==M2
        assert len(f[k]['forecast']['daily'])==7
    assert 'proxy' in f['general']['forecast']['scope']

def test_cleaning_beds_are_not_eligible(api):
    from sqlalchemy import select, update
    from epiload.db import transaction
    from epiload.inventory import department, dept_state, fit_reasons
    from epiload.tables import Bed, Room
    with transaction() as s:
        d=department(s,'JED03','general')
        before=dept_state(s,d)
        assert before['available']>0
        ids=s.execute(select(Bed.id).join(Room,Room.id==Bed.room_id).where(Room.department_id==d.id,Bed.status=='available')).scalars().all()
        s.execute(update(Bed).where(Bed.id.in_(ids)).values(status='out_of_service', unavailable_reason='cleaning'))
        try:
            assert dept_state(s,d)['available']==0
            assert 'No staffed bed' in fit_reasons(s,'JED03','general','general_medicine',False,False)
        finally:
            s.execute(update(Bed).where(Bed.id.in_(ids)).values(status='available', unavailable_reason=None))

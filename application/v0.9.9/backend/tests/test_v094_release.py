"""Regression evidence for the release-readiness changes; synthetic data only."""
import copy
from datetime import timedelta
import numpy as np
import pandas as pd
from sqlalchemy import select
from conftest import SAMPLE, NEEDS
from epiload import forecasting, scheduler, ed_flow
from epiload.db import transaction, today
from epiload.tables import Snapshot, EDFlowSnapshot, Transfer, Patient, Assessment
from selected_models.triage.model import TriageModel
from selected_models.load.model import forecast as reference_forecast
from test_v08_transfers import _ready, _dest, _request


def test_admission_requires_physician_and_human_review(api):
    pid, aid, _ = api.patient()
    api.req('POST', f'/patients/{pid}/admit', 'jed06-clinician', NEEDS, 409)
    api.confirm(pid, aid)
    api.req('POST', f'/patients/{pid}/admit', 'jed06-nurse', NEEDS, 403)
    with transaction() as s:
        a = s.get(Assessment, aid); reviewer = a.reviewed_by; a.reviewed_by = 'Model 1 (automatic)'
    try:
        api.req('POST', f'/patients/{pid}/admit', 'jed06-clinician', NEEDS, 409)
    finally:
        with transaction() as s: s.get(Assessment, aid).reviewed_by = reviewer
    assert api.req('GET', f'/patients/{pid}', 'jed06-clinician')['status'] == 'waiting'
    api.req('POST', f'/patients/{pid}/ed-action', 'jed06-clinician', {'action':'discharge'})


def test_network_transfer_views_minimise_clinical_data(api):
    pid, _ = _ready(api); dest = _dest(api, pid); tid = _request(api, pid, dest)
    marker = 'SYNTHETIC PRIVATE CLINICAL MESSAGE'
    api.act(tid, 'request_info', dest.lower()+'-clinician', reason=marker)
    for who in ('regional','admin'):
        for rows in (api.req('GET','/transfers',who), api.req('GET','/transfer-center',who)['transfers']):
            t=next(x for x in rows if x['id']==tid)
            assert t['patient_id'] is None and t['patient_name'] is None and t['handover'] is None
            assert t['info_request'] is None and t['info_response'] is None and t['reason'] is None
            assert marker not in str(t) and pid not in str(t)
    assert api.act_view(tid,'jed06-coordinator')['info_request']==marker
    api.act(tid,'cancel','jed06-coordinator',reason=marker)
    assert api.act_view(tid,'jed06-coordinator')['handover'] is None
    assert marker not in str(next(t for t in api.req('GET','/transfers','regional') if t['id']==tid))


def test_dashboard_rejects_stale_inputs_before_scheduler(api):
    scheduler.tick()
    with transaction() as s:
        # Query instead of relying on PK order.
        snap=s.scalar(select(Snapshot).where(Snapshot.hospital_id=='JED06',Snapshot.kind=='general',Snapshot.day==today()))
        old=snap.occupied; snap.occupied=old+1
    try:
        r=api.req('GET','/forecasts/JED06','jed06-manager')['general']['forecast']
        assert r['status']=='Unavailable' and 'inputs changed' in r['reason'] and 'daily' not in r
    finally:
        with transaction() as s:
            s.scalar(select(Snapshot).where(Snapshot.hospital_id=='JED06',Snapshot.kind=='general',Snapshot.day==today())).occupied=old


def test_model1_integrated_reference_parity(api):
    reference=TriageModel()
    for unit,temp in [('C',37),('F',98.6)]:
        sample=copy.deepcopy(SAMPLE);sample['temperature_unit']=unit;sample['measurements']['temp']=temp
        pid,aid,r=api.patient(sample=sample)
        with transaction() as s: age,sex=s.get(Patient,pid).age,s.get(Patient,pid).sex
        m=sample['measurements']; row={'age':min(age,94),'pain_score':sample['pain'],'temp':98.6,'heart_rate':m['hr'],'resp_rate':m['rr'],'sys_bp':m['sbp'],'dias_bp':m['dbp'],'spo2':m['spo2'],'sex':sex,'ems_arrival':sample['ems'],'seen_last_72h':None,'chief_complaint_text':sample['complaint']}
        np.testing.assert_allclose(r['prediction']['five_level_scores'], reference.scores(pd.DataFrame([row]))[0],atol=1e-10,rtol=0)
        assert r['suggested_level']==reference.predict(row)
        api.confirm(pid,aid);api.req('POST',f'/patients/{pid}/ed-action','jed06-clinician',{'action':'discharge'})


def test_model2_reference_parity_all_hospitals(api):
    scheduler.tick()
    for hid in ed_flow.CAPACITY:
        who=hid.lower()+'-manager'
        f=api.req('GET',f'/forecasts/{hid}',who)
        for dep in ('general','icu'):
            rows=[{'date':r['day'],'staffed':r['staffed'],'occupied':r['occupied'],'hospital_id':hid,'department':dep} for r in f[dep]['history'][-14:]]
            ref=reference_forecast(rows,hospital_id=hid,department=dep,as_of=rows[-1]['date'])
            assert [d['day'] for d in f[dep]['forecast']['daily']]==[d['date'] for d in ref['days']]
            np.testing.assert_allclose([d['rate'] for d in f[dep]['forecast']['daily']],[round(d['occupancy_or_demand_pct'],2) for d in ref['days']],atol=1e-10,rtol=0)
        with transaction() as s:
            rows=[ed_flow.model_record(r) for r in s.scalars(select(EDFlowSnapshot).where(EDFlowSnapshot.hospital_id==hid).order_by(EDFlowSnapshot.day.desc()).limit(14)).all()[::-1]]
        ref=reference_forecast(rows,hospital_id=hid,department='ed',as_of=rows[-1]['date'],episode_id=rows[-1]['episode_id'])
        f=api.req('GET',f'/forecasts/{hid}/ed',who)['forecast']
        assert f['days']==ref['days'] and not f['overload_warning']['notification_enabled']


def test_hosted_demo_rejects_direct_identity_and_generates_alias(api,monkeypatch):
    from epiload import config
    monkeypatch.setattr(config,'HOSTED_DEMO',True)
    api.req('POST','/patients','jed06-nurse',api.reg(full_name='Real-looking Name'),422)
    b=api.reg(full_name='Demo Patient',id_type='unidentified')
    api.req('POST','/patients','jed06-nurse',{**b,'phone':'0501234567'},422)
    pid=api.req('POST','/patients','jed06-nurse',b)['id']
    p=api.req('GET',f'/patients/{pid}','jed06-nurse')
    assert p['full_name'].startswith('Demo Patient ') and not p['id_number'] and not p['phone']
    api.req('POST',f'/patients/{pid}/ed-action','jed06-nurse',{'action':'left_before'})


def test_hosted_configuration_guard(monkeypatch):
    import pytest
    from epiload import config
    monkeypatch.setattr(config,'HOSTED_DEMO',True)
    monkeypatch.setattr(config,'DATABASE_URL','sqlite:///dummy')
    with pytest.raises(RuntimeError,match='PostgreSQL'): config.validate_hosted_demo()
    monkeypatch.setattr(config,'DATABASE_URL','postgresql+psycopg://dummy')
    monkeypatch.setattr(config,'SECURE_COOKIES_HTTPS',False)
    with pytest.raises(RuntimeError,match='HTTPS'): config.validate_hosted_demo()
    monkeypatch.setattr(config,'SECURE_COOKIES_HTTPS',True)
    monkeypatch.setattr(config,'ADMIN_PASSWORD','test-short')
    with pytest.raises(RuntimeError,match='distinct'): config.validate_hosted_demo()
    monkeypatch.setattr(config,'ADMIN_PASSWORD','A'*24)
    monkeypatch.setattr(config,'DEMO_PASSWORD','B'*24)
    config.validate_hosted_demo()

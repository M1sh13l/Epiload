"""Bridge between the selected research artifacts and the existing prototype.
No clinical authority, training or hidden substitutions. ED is scenario-only.
"""
from dataclasses import asdict, replace
from functools import lru_cache
from uuid import uuid4
from pathlib import Path
import hashlib, json, math
import pandas as pd
import numpy as np
from selected_models.triage.model import TriageModel
from selected_models.load.model import forecast as selected_forecast

ROOT=Path(__file__).resolve().parents[1]/'selected_models'
M1='nhamcs_catboost_nlp_2018_2022'
M2='ny_ensemble_ed_simulation_2026_12_07'

@lru_cache(maxsize=1)
def triage_model():
    return TriageModel(ROOT/'triage'/'models')

def run_triage(payload, previous=None, review=None):
    # Reuse only the existing input schema and deterministic safety/review rules.
    from api import Intake, decode_screen, decode_review, now
    from clinical_safety import Assessment, ModelSuggestion, screen
    from workflow import raw_frame
    from clinical_nlp import parse
    inp=Intake.model_validate(payload)
    ps=decode_screen(previous['screen']) if previous else None
    pr=decode_review(review,ps) if review else None
    ts=now(pr.reviewed_at if pr else ps.assessment.assessed_at if ps else None)
    a=Assessment(inp.patient_id,str(uuid4()),ts,inp.assessor_id,ps.assessment.assessment_id if ps else None,**inp.observations.model_dump())
    sc=screen(a,None,ps,pr)
    out={'suggested_level':None,'prediction':None,'primary_source':M1,'version':M1,'research_only':True,'intake':inp.model_dump(),
         'history_used_by_ml':False,'history':inp.history,'emergency_review':{'status':'not_run','flag':None},'disagreement':False,
         'warning':'Academic prototype. Clinician confirmation required. Free-text intake and Saudi deployment are not independently validated.'}
    if sc.action=='immediate_escalation':
        out.update(status='clinical_escalation_before_ml',screen=asdict(sc));return out
    # raw_frame supplies established unit validation and review flags only; no legacy model inference.
    d,flags=raw_frame(inp.age,inp.sex,inp.ems,inp.complaint,inp.pain,inp.measurements.model_dump(),inp.temperature_unit)
    notes=parse(inp.complaint); a=replace(a,measurement_review_flags=tuple(flags),nlp_review_flags=tuple(notes['review_flags']))
    out['notes']=notes
    if not inp.complaint.strip() or inp.sex=='Unknown' or 'arabic_or_mixed_language_not_validated' in notes['review_flags'] or 'temp:verify_units_or_measurement' in flags or sum(v is None for v in inp.measurements.model_dump().values())>=5:
        out.update(status='unsupported_or_incomplete_input',screen=asdict(screen(a,None,ps,pr)));return out
    m=inp.measurements; temp=m.temp
    if temp is not None and inp.temperature_unit=='C': temp=temp*9/5+32
    if temp is not None and inp.temperature_unit is None:
        out.update(status='unverified_temperature_unit',screen=asdict(screen(a,None,ps,pr)));return out
    row={'age':min(inp.age,94),'pain_score':inp.pain,'temp':temp,'heart_rate':m.hr,'resp_rate':m.rr,'sys_bp':m.sbp,'dias_bp':m.dbp,'spo2':m.spo2,
         'sex':inp.sex,'ems_arrival':inp.ems,'seen_last_72h':None,'chief_complaint_text':inp.complaint}
    # No assumed previous visit, no invented measurements. Model's preprocessing handles missing values.
    try:
        tm=triage_model(); q=tm.scores(pd.DataFrame([row]))[0]
        if len(q)!=5 or not np.isfinite(q).all(): raise RuntimeError('Invalid selected model scores')
        lev=int(tm.predict(row))
        if lev not in (1,2,3,4,5): raise RuntimeError('Invalid selected model level')
    except Exception:
        # Only the learned inference stage is caught. Input validation and deterministic
        # safety screening remain mandatory; no score or class is synthesized.
        import logging
        logging.getLogger("epiload").exception("Selected triage inference unavailable")
        out.update(status='model_unavailable_manual_review',screen=asdict(screen(a,None,ps,pr)),
                   warning='Model 1 unavailable. No AI prediction; authorized clinician must independently review and confirm urgency.')
        return out
    sc=screen(a,ModelSuggestion(lev,M1,a.assessment_id,True),ps,pr)
    out.update(status='research_suggestion_only',suggested_level=lev,screen=asdict(sc),
               prediction={'suggestion':lev,'source':M1,'five_level_scores':q.tolist(),'score_calibrated':False,'uncertain':True},
               model_input={'seen_last_72h':'unknown; field not collected by current UI','complaint_representation':'free-text; not validated against standardized NHAMCS intake'})
    return out

def forecast(dep,records,hospital_id=None):
    if dep not in ('general','icu'): return {'status':'Unavailable','reason':'ED requires verified simulation flow inputs; use research scenario endpoint','model_version':M2}
    if len(records)!=14:return {'status':'Unavailable','reason':'14 consecutive daily observations required','model_version':M2}
    hid=hospital_id or 'research_example'
    history=[{'date':r['day'],'staffed':r['staffed'],'occupied':r['occupied'],'hospital_id':hid,'department':dep} for r in records]
    try: r=selected_forecast(history,hospital_id=hid,department=dep,as_of=records[-1]['day'])
    except ValueError as e:return {'status':'Unavailable','reason':str(e),'model_version':M2}
    if len(r.get('days',[]))!=7: raise RuntimeError('Selected model did not return seven days')
    w=r['overload_warning']; cap=float(records[-1]['staffed']); cur=100*records[-1]['occupied']/cap
    daily=[{'day':x['date'],'rate':round(x['occupancy_or_demand_pct'],2),'estimated_occupied':round(x['forecast_bed_count'],1),'estimated_free':round(x['available_beds'],1),'predicted_interval':x['predicted_interval']} for x in r['days']]
    peak=100*r['dedicated_peak']['count']/cap
    if not all(math.isfinite(x) for x in [peak,*[d['rate'] for d in daily]]):raise RuntimeError('Invalid forecast output')
    status='Critical actual' if cur>=100 else 'High pressure actual' if cur>=90 else {'warning':'Warning','watch':'Watch','normal':'Normal'}[w['status']]
    return {'status':status,'model_version':M2,'date':records[-1]['day'],'peak':round(peak,2),'max_daily':max(d['rate'] for d in daily),
            'score':round(w['score'],4) if cur<90 else None,'score_type':w['policy'],'daily_model':r['sources']['occupancy'],'peak_model':r['dedicated_peak']['model'],
            'assumed_staffed':int(cap),'daily':daily,'provisional':True,'admissions_forecast':None,'discharges_forecast':None,'scope':r['scope'],
            'limitations':r['limitations'],'training_source':r['training_source']}

@lru_cache(maxsize=1)
def ed_demo_data():
    return pd.read_csv(ROOT/'load'/'ed_demo.csv')

def ed_demo(episode_id='E001',hospital_id='JED01'):
    d=ed_demo_data(); g=d[(d.episode_id==episode_id)&(d.hospital_id==hospital_id)&(d.phase=='history')].sort_values('date').head(14)
    if len(g)!=14:raise ValueError('No complete archived ED simulation history for this scenario')
    history=g.to_dict('records')
    r=selected_forecast(history,hospital_id=hospital_id,department='ed',as_of=history[-1]['date'],episode_id=episode_id)
    return {'model_version':M2,'context':'archived simulated ED episode, not the live platform hospital inventory','history':history,'forecast':r,'transfer_eligible':False}

def verify_selected():
    manifest=json.loads((ROOT/'manifest.json').read_text());bad=[]
    for k,v in manifest.items():
        p=ROOT/k
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=v:bad.append(k)
    return {'checked':len(manifest),'mismatched':bad,'ok':not bad}

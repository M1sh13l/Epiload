"""Adapters to the original, frozen research models. No fitting or silent fallback."""
import os,sys,json,logging
from pathlib import Path
from functools import lru_cache
from dataclasses import asdict
from uuid import uuid4
from datetime import datetime,timezone
os.environ.setdefault('OMP_NUM_THREADS','1');os.environ.setdefault('OPENBLAS_NUM_THREADS','1');os.environ.setdefault('MKL_NUM_THREADS','1')
import numpy as np,pandas as pd,joblib
BASE=Path(__file__).resolve().parent; T=BASE/'vendor/triage'; C=BASE/'vendor/coordination'; DATA=C/'dataset/epiload_model3_dataset_v1'
sys.path[:0]=[str(T/'epiload_final'),str(C/'models'),str(C/'warning')]
from api import Intake, decode_screen, decode_review, now, health as triage_health
from workflow import assess, Assessment, confirm
from unified import augment
from train_departments import features,predict
from refine import inputs

def run_triage(payload,previous=None,review=None):
    inp=Intake.model_validate(payload);ps=decode_screen(previous['screen']) if previous else None;pr=decode_review(review,ps) if review else None
    ts=now(pr.reviewed_at if pr else ps.assessment.assessed_at if ps else None)
    a=Assessment(inp.patient_id,str(uuid4()),ts,inp.assessor_id,ps.assessment.assessment_id if ps else None,**inp.observations.model_dump())
    r=assess(a,age=inp.age,sex=inp.sex,ems=inp.ems,complaint=inp.complaint,pain=inp.pain,measurements=inp.measurements.model_dump(),temperature_unit=inp.temperature_unit,history=inp.history,previous=ps,previous_review=pr)
    r=augment(r,inp,ps,pr);r['screen']=asdict(r['screen']);r['intake']=inp.model_dump();return r

def review_triage(result,reviewer,level,rationale,flags,escalation):
    s=decode_screen(result['screen']);return asdict(confirm(s,reviewer_id=reviewer,reviewed_at=now(s.assessment.assessed_at),confirmed_level=level,rationale=rationale,flags_acknowledged=flags,escalation_addressed=escalation))

@lru_cache(maxsize=2)
def bundles(dep):
    return (joblib.load(C/'models/results'/f'{dep}_forecast.joblib'),joblib.load(C/'models/results'/f'{dep}_warnings.joblib'),joblib.load(C/'warning/results'/f'{dep}_90_refinement.joblib'))

def forecast(dep,records):
    if len(records)<14:return {'status':'Unavailable','reason':'14 consecutive days required'}
    records=records[-14:];dates=pd.DatetimeIndex([r['day'] for r in records]);h=np.array([[[r['staffed'],r['occupied']] for r in records]],float)
    if not np.all(np.diff(dates.values).astype('timedelta64[D]').astype(int)==1) or not np.isfinite(h).all() or (h[:,:,0]<=0).any() or (h[:,:,1]<0).any():return {'status':'Unavailable','reason':'Invalid or incomplete capacity history'}
    b,w,ref=bundles(dep);d=dates[-1:];daily=predict(b['daily_name'],b['daily_model'],h,d)[0];peak=float(predict(b['peak_name'],b['peak_model'],h,d,True)[0]);base=w[90][1].predict_proba(features(h,d))[:,1];z=inputs(h,base,daily[None,:],np.array([peak]),90);kind=ref['score'];score=float((base if kind=='raw' else ref['calibrator'].predict_proba(z[:,:1] if kind=='platt' else z)[:,1] if kind in ('fusion_logistic','fusion_boost','platt') else np.array([peak-90 if kind=='peak_margin' else daily.max()-90]))[0]);cap,occ=h[0,-1];cur=100*occ/cap
    if not np.isfinite(np.r_[daily,peak,score]).all():return {'status':'Unavailable','reason':'Nonfinite model output'}
    status='Critical actual' if cur>=100 else 'High pressure actual' if cur>=90 else 'Warning' if score>=ref['notify'] else 'Watch' if score>=ref['watch'] else 'Normal'
    return {'status':status,'date':str(d[0].date()),'peak':round(peak,2),'max_daily':round(float(daily.max()),2),'score':round(score,4) if cur<90 else None,'score_type':kind,'daily_model':b['daily_name'],'peak_model':b['peak_name'],'assumed_staffed':int(cap),'daily':[{'day':str((d[0]+pd.Timedelta(days=i+1)).date()),'rate':round(float(v),2),'estimated_occupied':round(float(cap*v/100),1),'estimated_free':round(max(0,float(cap*(1-v/100))),1)} for i,v in enumerate(daily)],'provisional':True,'admissions_forecast':None,'discharges_forecast':None}

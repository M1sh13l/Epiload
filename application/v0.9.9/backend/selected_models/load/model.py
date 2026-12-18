"""Unified Model 2 prototype; inference only. Not clinical/operational authority.
Authentication, hospital ownership and authorized data provenance must be enforced by caller.
"""
from datetime import date,timedelta
from functools import lru_cache
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from .inpatient import forecast as inpatient_forecast
from .capacity_outputs import capacity_forecast
ROOT=Path(__file__).resolve().parent
FLOW=('arrivals_since_previous_snapshot','ed_exits_since_previous_snapshot','waiting','left_before_simulated_treatment')
ORIGIN='synthetic_nhamcs_informed_fcfs_finite_patience'

def ed_features(h):
    """Exact feature order used by the stress-trained Ridge experiment."""
    r=h.occupancy_pct.to_numpy(float); cap=h.staffed.to_numpy(float)
    x=np.r_[r,r[-7:].mean(),r.mean(),r[-7:].std(),r[-1]-r[-7]]
    f=[]
    for col in FLOW:
        a=h[col].to_numpy(float)/cap
        f.extend([a[-1],a[-3:].mean(),a[-7:].mean(),a.mean(),a[-7:].std(),a[-3:].mean()-a[-7:].mean(),a[-7:].max()])
    return np.r_[x,cap[-1],r[-3:].mean(),r[-7:].max(),r[-3:].max(),f]

@lru_cache(maxsize=1)
def load_ed():
    return joblib.load(ROOT/'results/ed_ridge.joblib')

def forecast(history,*,hospital_id,department,as_of,threshold=90,episode_id=None):
    if department not in ('general','ward','icu','ed'): raise ValueError('unsupported department')
    if not hospital_id: raise ValueError('hospital_id required')
    if isinstance(threshold,bool) or threshold not in (80,90,95,100): raise ValueError('invalid planning threshold')
    if department!='ed':
        # Ward is a UI alias only; never conceal proxy provenance.
        if department=='ward':
            if any(r.get('department','ward') not in ('ward','general') for r in history): raise ValueError('mixed department')
            result=inpatient_forecast([{**r,'department':'general'} for r in history],hospital_id=hospital_id,department='general',as_of=as_of,threshold=threshold)
            result['department']='ward';result['scope']='general acute-care proxy; not verified non-ICU ward occupancy';result['training_department']='general'
        else: result=inpatient_forecast(history,hospital_id=hospital_id,department=department,as_of=as_of,threshold=threshold)
        result['status']='research_forecast';result['training_source']='NYSDOH adult staffed bed capacity';return result
    if not episode_id: raise ValueError('ED requires simulation episode_id')
    if len(history)!=14: raise ValueError('ED requires exactly 14 consecutive daily simulation snapshots')
    rows=sorted(history,key=lambda x:x['date']); dates=[date.fromisoformat(r['date']) for r in rows]
    if dates[-1]!=date.fromisoformat(as_of) or any(b-a!=timedelta(days=1) for a,b in zip(dates,dates[1:])):raise ValueError('stale, duplicate or nonconsecutive dates')
    for r in rows:
        if (r.get('hospital_id'),r.get('episode_id'),r.get('department'))!=(hospital_id,episode_id,'ed'):raise ValueError('mixed hospital, scenario or department')
        if r.get('phase')!='history' or r.get('data_origin')!=ORIGIN:raise ValueError('ED supports simulation histories only')
        for k in ('staffed','occupied',*FLOW):
            v=r.get(k)
            if isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.integer,np.floating)) or not np.isfinite(v) or v<0:raise ValueError('invalid or missing '+k)
        if r['staffed']<=0 or r['occupied']>r['staffed']:raise ValueError('invalid simulated capacity')
    h=pd.DataFrame(rows);h['occupancy_pct']=100*h.occupied/h.staffed
    p=np.clip(load_ed().predict(ed_features(h)[None,:])[0],0,100);c=float(h.staffed.iloc[-1]);o=float(h.occupied.iloc[-1]);
    out=capacity_forecast(as_of=as_of,occupied_now=o,staffed_now=c,occupancy_forecast=(p*c/100).tolist(),hospital_id=hospital_id,department='ed',pressure_threshold=threshold/100)
    # A threshold marker is descriptive; never send automatic ED alerts.
    for row in out['days']:
        row['forecast_threshold_reached']=row.pop('pressure_warning');row['predicted_interval']=None
    out.update(status='research_forecast',episode_id=episode_id,training_source='NHAMCS-informed synthetic ED episodes including simulated surge/boarding delays',scope='08:00 occupied treatment spaces; simulation only',requires_review=True,validation_status='simulation_only',actual_today={'staffed':c,'occupied':o,'available':c-o,'simulated':True},sources={'occupancy':'stress_trained_flow_aware_ridge','admissions':'unavailable','discharges':'unavailable'},dedicated_peak=None,overload_warning={'status':'disabled','notification_enabled':False,'threshold_pct':threshold,'reason':'No reliable automatic ED warning policy established'})
    out['limitations']+=['ED automatic notifications disabled; threshold markers are descriptive only.','No validated ED uncertainty interval for selected candidate.','Simulated occupancy capped at 100%; waiting patients are separate, not forecast by this model.','Peak is maximum daily snapshot forecast, not intraday peak.','No real ED validation; not for transfer decisions.']
    return out

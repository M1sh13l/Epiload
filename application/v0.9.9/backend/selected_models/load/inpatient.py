"""Model 2 backend adapter. Research prototype, not operational capacity authority."""
from pathlib import Path
from datetime import date, timedelta
from functools import lru_cache
import json, joblib, numpy as np, pandas as pd
from . import train_departments as base
from . import refine
from .experiment import extra, warning_score
from .hospital_engine import forecast_hospital

ROOT=Path(__file__).resolve().parent
@lru_cache(maxsize=2)
def load_bundle(dep):
    # Only load the trusted artifacts shipped in this research package.
    b=joblib.load(ROOT/'results'/f'{dep}_bundle.joblib')
    if b['department']!=dep:raise ValueError('Department mismatch')
    return b

def predict_array(b,h,dt):
    old=b['original'];od=base.predict(old['daily_name'],old['daily_model'],h,dt);op=base.predict(old['peak_name'],old['peak_model'],h,dt,True)
    x=extra(h,dt,base)
    def boost(k):return np.maximum(0,np.column_stack([m.booster_.predict(x,num_threads=2) for m in b['models'][k]]))
    name=b['daily'];p=od if name=='original' else .5*od+.25*boost('boost_mae')+.25*boost('boost_mean') if name=='blend' else boost(name)
    pk=b['peak'];v=op if pk=='original' else np.maximum(0,b['peak_model'].booster_.predict(x,num_threads=2));peak=(v+op)/2 if pk=='blend_peak' else v
    return p,peak,od,op

def forecast(history,*,hospital_id,department,as_of,threshold=90):
    """14 consecutive dated snapshots, occupied/staffed beds. No future observed data.
    Returns the existing seven-day occupancy, dedicated peak, warning and actual inventory fields.
    'general' means source acute-care proxy, not separately verified ward or ED.
    For unsupported ED/ward, no learned estimate is returned. Threshold 90/95/100 uses archived
    refined policy, 80 uses original policy. Dates supplied by caller; no silent stale fallback.
    """
    if not hospital_id:raise ValueError('hospital_id required')
    if department not in ('general','icu','ed','ward'):raise ValueError('unknown department')
    if isinstance(threshold,bool) or threshold not in (80,90,95,100):raise ValueError('threshold must be one of 80,90,95,100')
    if not isinstance(as_of,str):raise ValueError('as_of ISO date required')
    today=date.fromisoformat(as_of)
    if not history:raise ValueError('history required')
    rows=sorted(history,key=lambda x:x['date']);dates=[date.fromisoformat(x['date']) for x in rows]
    if dates[-1]!=today:raise ValueError('stale or future history: latest date must equal as_of')
    if any(b-a!=timedelta(days=1) for a,b in zip(dates,dates[1:])):raise ValueError('history must be consecutive, unique dates')
    for x in rows:
        if x.get('hospital_id',hospital_id)!=hospital_id or x.get('department',department)!=department:raise ValueError('mixed hospital or department')
    def count(x,name,positive=False):
        if isinstance(x,bool) or not isinstance(x,(int,float)) or not np.isfinite(x) or x<0 or (positive and x<=0):raise ValueError(f'invalid or missing {name}')
        return float(x)
    c0=count(rows[-1].get('staffed'),'staffed',True);o0=count(rows[-1].get('occupied'),'occupied')
    if department in ('ed','ward'):
        return dict(hospital_id=hospital_id,department=department,as_of=as_of,status='forecast_unavailable',research_only=True,actual_today={'staffed':c0,'occupied':o0,'available':max(0,c0-o0)},days=[],reason='No separately validated department-specific target in the source data; cannot substitute acute-care data.')
    if len(rows)<14:raise ValueError('trained forecast requires 14 complete days; no automatic persistence fallback')
    h=np.array([[[count(x.get('staffed'),'staffed',True),count(x.get('occupied'),'occupied')] for x in rows[-14:]]]);dt=pd.DatetimeIndex([as_of]);b=load_bundle(department);p,pk,od,op=predict_array(b,h,dt)
    model_name='ensemble_50_original_25_LGBM_MAE_25_LGBM_mean' if b['daily']=='blend' else b['daily']
    peak_name='ensemble_50_original_RF_50_LGBM_MAE' if b['peak']=='blend_peak' else b['peak']
    ext={'hospital_id':hospital_id,'department':department,'as_of':as_of,'occupancy':(p[0]*c0/100).tolist(),'occupancy_model':model_name,'peak_beds':float(pk[0]*c0/100),'peak_model':peak_name}
    # Keep the existing hospital interface; inputs not present in source remain null, not guessed.
    hist=[{'date':x['date'],'staffed':x['staffed'],'occupied':x['occupied'],'admissions':x.get('admissions'),'discharges':x.get('discharges')} for x in rows[-14:]]
    result=forecast_hospital(hist,hospital_id=hospital_id,department=department,external=ext,pressure_threshold=threshold/100)
    for k,row in enumerate(result['days']):
        row['predicted_interval']={level:{'lower_pct':float(max(0,p[0,k]-q[k])),'upper_pct':float(p[0,k]+q[k])} for level,q in b['intervals'].items()}
    if threshold in b['refinements']:
        ref=b['refinements'][threshold];score=float(warning_score(b['original_warnings'],ref,h,dt,base,refine,threshold,od,op)[0]);w,n=ref['watch'],ref['notify'];policy='original_refined'
    else:
        policy_data=json.loads((ROOT/'results/original_warning_policy.json').read_text())[department][str(threshold)];score=float(b['original_warnings'][threshold][1].predict_proba(base.features(h,dt))[0,1]);w,n=policy_data['watch'],policy_data['notify'];policy='original_two_tier'
    status='current_threshold_reached' if 100*o0/c0>=threshold else 'warning' if score>=n else 'watch' if score>=w else 'normal'
    result['overload_warning']={'status':status,'threshold_pct':threshold,'horizon_days':7,'policy':policy,'score':score,'score_is_not_validated_probability':True}
    result['scope']='acute-care proxy (not verified non-ICU)' if department=='general' else 'ICU';result['requires_review']=True
    result['limitations']+=['Empirical intervals calibrated on August 2026; marginal per-day coverage, not guaranteed on new hospitals or during outbreaks.','Counts assume current staffed capacity remains constant; do not treat predicted available beds as live inventory.','Warning policy uses original frozen forecast features, not the newly blended forecasts.','Dedicated peak and daily maximum are separate estimates.','Acute-care source is not a separately verified non-ICU ward target.']
    return result

"""Single research-prototype interface for EpiLoad's seven-day dashboard.
Uses local aggregate daily history; no patient-level data or fabricated admissions.
Optional external predictions must be verified for the same hospital/department/date.
Local fallbacks are descriptive baselines, not independently validated AI models.
"""
from datetime import date, timedelta
from math import isfinite
from statistics import mean
from .capacity_outputs import capacity_forecast

FIELDS=('occupied','staffed','admissions','discharges')

def _count(x, name, positive=False):
    if x is None:return None
    if isinstance(x,bool) or not isinstance(x,(float,int)) or not isfinite(x) or x<0 or (positive and x==0):raise ValueError(f'{name}: invalid count')
    return float(x)

def _status(rate):
    return 'capacity_reached' if rate>=100 else 'critical' if rate>=95 else 'high' if rate>=85 else 'elevated' if rate>=75 else 'normal'

def forecast_hospital(history, *, hospital_id, department, future_staffed=None, external=None, pressure_threshold=.85):
    if not hospital_id or not department:raise ValueError('hospital_id and department required')
    if len(history)<1:raise ValueError('daily history required')
    h=sorted(history,key=lambda x:x['date']); dates=[date.fromisoformat(r['date']) for r in h]
    if any(b-a!=timedelta(days=1) for a,b in zip(dates,dates[1:])):raise ValueError('daily dates must be consecutive and unique')
    for r in h:
        if r.get('hospital_id',hospital_id)!=hospital_id or r.get('department',department)!=department:raise ValueError('mixed hospital/department history')
    h=[{**r,**{k:_count(r.get(k),k,k=='staffed') for k in FIELDS}} for r in h]; last=h[-1]
    if last['occupied'] is None or last['staffed'] is None:raise ValueError('current census and staffed capacity are required; never impute current availability')
    def recent(k):
        if len(h)<7:return None
        vals=[r[k] for r in h[-7:]]; observed=[v for v in vals if v is not None]
        return [mean(observed)]*7 if len(observed)>=5 and vals[-1] is not None else None
    a=recent('admissions');d=recent('discharges');o=[last['occupied']]*7
    sources={'occupancy':'local_persistence_baseline','admissions':'local_7day_mean_baseline' if a is not None else 'unavailable','discharges':'local_7day_mean_baseline' if d is not None else 'unavailable'}
    ext=external or {}; peak=None
    if ext:
        if (ext.get('hospital_id'),ext.get('department'),ext.get('as_of'))!=(hospital_id,department,last['date']):raise ValueError('external predictions do not match local snapshot')
        for k in ['occupancy','admissions','discharges']:
            if ext.get(k) is not None:
                if not ext.get(k+'_model'):raise ValueError('external forecast must identify model')
                sources[k]=ext[k+'_model']
        o=ext.get('occupancy') if ext.get('occupancy') is not None else o
        a=ext.get('admissions') if ext.get('admissions') is not None else a
        d=ext.get('discharges') if ext.get('discharges') is not None else d
        if ext.get('peak_beds') is not None:
            if not ext.get('peak_model'):raise ValueError('dedicated peak model name required')
            peak={'count':_count(ext['peak_beds'],'peak_beds'),'model':ext['peak_model']}
    result=capacity_forecast(as_of=last['date'],occupied_now=last['occupied'],staffed_now=last['staffed'],occupancy_forecast=o,admissions=a,discharges=d,future_staffed=future_staffed,pressure_threshold=pressure_threshold,hospital_id=hospital_id,department=department)
    result['actual_today']={k:last[k] for k in FIELDS};result['actual_today']['status']=_status(100*last['occupied']/last['staffed']);result['sources']=sources;result['dedicated_peak']=peak;result['validation_status']='research_prototype_not_locally_validated'
    result['requires_review']=any(s=='unavailable' or 'baseline' in s for s in sources.values()) or last['occupied']>last['staffed']
    for row in result['days']:row['status']=_status(row['occupancy_or_demand_pct']);row['planning_horizon']='near_term' if row['horizon']<=3 else 'provisional';row['predicted_interval']=None
    result['limitations']+=['Local baselines are fallback estimates; do not treat as validated all-cause predictions.','The latest date is an end-of-day snapshot; no intraday admission forecast.','External forecasts must be verified by the integration owner.','Dedicated peak estimates, if supplied, are separate from daily curve maxima.','No Saudi holiday/outbreak effect has been learned by this fallback.']
    return result

def planning_scenario(base, *, admission_factor=1, discharge_factor=1, other_net_flow):
    """Explicit hypothetical demand scenario, not a learned forecast or predicted physical census."""
    for v in [admission_factor,discharge_factor]:
        if _count(v,'scenario multiplier') is None:raise ValueError('scenario multiplier required')
    if any(r['admissions'] is None or r['discharges'] is None for r in base['days']):raise ValueError('admission and discharge estimates required')
    r=capacity_forecast(as_of=base['as_of'],occupied_now=base['occupied_now'],staffed_now=base['operational_beds_now'],admissions=[x['admissions']*admission_factor for x in base['days']],discharges=[x['discharges']*discharge_factor for x in base['days']],other_net_flow=other_net_flow,future_staffed=[x['operational_beds'] for x in base['days']],occupancy_kind='demand',pressure_threshold=base['pressure_threshold'],hospital_id=base['hospital_id'],department=base['department'])
    r['scenario_only']=True;r['assumptions']={'admission_factor':admission_factor,'discharge_factor':discharge_factor,'other_net_flow':list(other_net_flow),'note':'Hypothetical uncapped demand; does not model rejected admissions or capacity-constrained discharges. Net transfers, deaths, and other flows must not be double-counted.'}
    return r

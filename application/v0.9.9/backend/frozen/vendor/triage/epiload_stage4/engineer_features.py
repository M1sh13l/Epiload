"""EpiLoad research feature engineering. No fitting, no triage decisions."""
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

# Order: HR, RR, SBP, DBP. Reference values are inclusive research intervals.
HEALTHY = [(1,3,[(80,125),(20,30),(90,105),(55,70)]),
 (3,6,[(70,115),(20,25),(95,110),(60,75)]),
 (6,12,[(60,100),(14,22),(100,120),(60,75)]),
 (12,18,[(60,100),(12,18),(100,120),(70,80)]),
 (18,95,[(60,100),(12,18),(90,120),(60,80)])]
# RCH anchors: HR, RR, SBP. Linear interpolation is a project choice, not a clinical rule.
RCH = {1:[105,150,20,45,70,105],2:[95,150,20,40,70,105],4:[80,150,17,30,75,110],6:[75,140,16,30,80,115],8:[70,130,16,30,80,115],10:[60,130,15,25,85,120],12:[65,120,15,25,90,120],14:[60,115,14,25,90,125],16:[60,115,14,25,90,130],17:[60,115,14,25,90,135]}
COLS = {'hr':'heart_rate','rr':'resp_rate','sbp':'sys_bp','dbp':'dias_bp','spo2':'spo2','temp':'temp_c'}
TARGET='target_triage_acuity'
PATTERNS={
 'chest_pain':r'\bchest pain\b|\bchest discomfort\b',
 'cardiac':r'\bchest pain\b|\bchest discomfort\b|\bpalpitation\w*\b|\bheart attack\b|\bmyocardial infarct\w*\b',
 'neurological':r'\bstroke\b|\bcerebrovascular\b|\bweakness \(neurologic\)|\b(?:speech disturbance\w*|disorders? of speech|slurr\w*|disorders? of motor function\w*|facial droop)\b',
 'seizure':r'\b(?:seizure\w*|convulsion\w*)\b',
 'respiratory':r'\b(?:shortness of breath|dyspnea|dyspnoea|difficulty breathing|respiratory distress|wheez\w*)\b',
 'trauma':r'\b(?:injur\w*|fracture\w*|trauma|fall|falls|accident\w*)\b',
 'gastrointestinal':r'\b(?:abdominal pain|vomit\w*|nausea|diarrh\w*)\b',
 'infection_related':r'\b(?:fever|chills|infection\w*)\b'}

def features(d):
    age=d.age; assert age.between(0,94).all()
    f=pd.DataFrame(index=d.index)
    f['age_group']=pd.cut(age,[-1,0,2,5,12,17,64,94],labels=['infant_unknown','1-2','3-5','6-12','13-17','18-64','65+']).astype(str)
    f['infant_age_unknown']=age.eq(0).astype(int)
    for short,col in COLS.items():
        raw=pd.to_numeric(d[col],errors='coerce')
        uncertain=(raw.eq(0) if short!='temp' else pd.Series(False,index=d.index)) | ~np.isfinite(raw) & raw.notna()
        if short in ['hr','dbp']: uncertain |= raw.eq(998)
        if short=='spo2': uncertain |= ~raw.between(0,100) & raw.notna()
        if short in ['hr','rr','sbp','dbp']: uncertain |= raw.lt(0)
        if short in ['sbp','dbp']: uncertain |= d.dias_bp.gt(d.sys_bp) & d.dias_bp.ne(998) & d.sys_bp.gt(0)
        f[f'{short}_value']=raw.mask(uncertain)
        f[f'{short}_unresolved']=uncertain.astype(int)
        f[f'{short}_unavailable']=f[f'{short}_value'].isna().astype(int)
    def add_range(prefix,short,lo,hi):
        x=f[f'{short}_value']; lo=pd.Series(lo,index=d.index,dtype=float); hi=pd.Series(hi,index=d.index,dtype=float)
        valid=x.notna() & lo.notna() & hi.notna()
        f[f'{prefix}_{short}_low_dev']=(lo-x).clip(lower=0).where(valid)
        f[f'{prefix}_{short}_high_dev']=(x-hi).clip(lower=0).where(valid)
        f[f'{prefix}_{short}_outside']=(x.lt(lo)|x.gt(hi)).astype(float).where(valid)
    for k,short in enumerate(['hr','rr','sbp','dbp']):
        lo=pd.Series(np.nan,index=d.index); hi=lo.copy()
        for a,b,v in HEALTHY:
            mask=age.ge(a)&age.lt(b);lo.loc[mask],hi.loc[mask]=v[k]
        add_range('healthy',short,lo,hi)
    # General healthy oxygen reference; omit infants (unknown neonatal context).
    add_range('healthy','spo2',pd.Series(95.,index=d.index).where(age.ge(1)),pd.Series(100.,index=d.index).where(age.ge(1)))
    add_range('healthy','temp',pd.Series(36.5,index=d.index).where(age.ge(18)),pd.Series(37.3,index=d.index).where(age.ge(18)))
    anchors=np.array(list(RCH)); vals=np.array(list(RCH.values())); pediatric=age.between(1,17)
    for k,short in enumerate(['hr','rr','sbp']):
        lo=pd.Series(np.interp(age,anchors,vals[:,2*k]),index=d.index).where(pediatric)
        hi=pd.Series(np.interp(age,anchors,vals[:,2*k+1]),index=d.index).where(pediatric)
        add_range('rch',short,lo,hi)
    for prefix in ['healthy','rch']:
        cols=[c for c in f if c.startswith(prefix+'_') and c.endswith('_outside')]
        n=f[cols].notna().sum(axis=1); count=f[cols].sum(axis=1,min_count=1)
        f[prefix+'_evaluated_count']=n;f[prefix+'_abnormal_count']=count;f[prefix+'_abnormal_fraction']=count/n.replace(0,np.nan)
    f['measured_vital_count']=f[[s+'_value' for s in COLS]].notna().sum(axis=1)
    f['shock_index']=f.hr_value/f.sbp_value.where(f.sbp_value.gt(0))
    f['mean_arterial_pressure']=(f.sbp_value+2*f.dbp_value)/3
    f['pulse_pressure']=f.sbp_value-f.dbp_value
    text=d.chief_complaint_text.astype('string').str.strip().str.lower()
    missing=text.isna()|text.isin(['','blank/unknown','unknown','blank','nan'])
    f['complaint_missing']=missing.astype(int)
    for name,pat in PATTERNS.items():
        f['complaint_'+name]=text.str.contains(pat,regex=True,na=False).astype(float).where(~missing)
    return f

def run(source,dest):
    d=pd.read_csv(source); assert d[TARGET].isin([1,2,3,4,5]).all(); assert d.year.between(2018,2022).all()
    f=features(d); out=pd.concat([d,f],axis=1)
    out['target_high_emergency']=d[TARGET].isin([1,2]).astype(int)
    out['split']=d.year.map({2018:'train',2019:'train',2020:'train',2021:'validation',2022:'test'})
    assert out[TARGET].equals(d[TARGET]);assert len(out)==len(d);assert not np.isinf(f.select_dtypes('number')).any().any()
    assert f.loc[d.age.eq(0),'healthy_evaluated_count'].eq(0).all();assert f.loc[d.age.eq(0),'rch_evaluated_count'].eq(0).all()
    assert f.loc[d.age.ge(18),'rch_evaluated_count'].eq(0).all()
    for prefix in ['healthy','rch']:
        assert (f[prefix+'_abnormal_count'].fillna(0)<=f[prefix+'_evaluated_count']).all()
    dest=Path(dest);dest.mkdir(exist_ok=True,parents=True); assert (dest/'nhamcs_engineered.csv').resolve()!=Path(source).resolve()
    out.to_csv(dest/'nhamcs_engineered.csv',index=False)
    base=['age','sex']+[s+'_value' for s in COLS]+[s+'_unresolved' for s in COLS]+[s+'_unavailable' for s in COLS]
    v2=base+['age_group','infant_age_unknown']+[c for c in f if c.startswith(('healthy_','rch_')) and not c.endswith(('_count','_fraction'))]
    v3=v2+[c for c in f if c.startswith(('healthy_','rch_')) and c.endswith(('_count','_fraction'))]+['measured_vital_count','shock_index','mean_arterial_pressure','pulse_pressure']
    v4=v3+['chief_complaint_text']+[c for c in f if c.startswith('complaint_')]
    configs={'V1':base,'V2':v2,'V3':v3,'V4':v4,'V5_candidate':v4+['pain_score','ems_arrival']+[c for c in d if c.startswith('hist_')]}
    (dest/'feature_sets.json').write_text(json.dumps(configs,indent=2))
    for name,cols in configs.items(): assert len(cols)==len(set(cols)) and set(cols)<=set(out)
    summary={'rows':len(out),'input_columns':len(d.columns),'engineered_features':len(f.columns),'output_columns':len(out.columns),'infants_unknown':int(d.age.eq(0).sum()),'children_1_17':int(d.age.between(1,17).sum()),'adults':int(d.age.ge(18).sum()),'splits':out.split.value_counts().to_dict(),'feature_sets':{k:len(v) for k,v in configs.items()},'development_only':{}}
    dev=out[out.year.lt(2022)]
    summary['development_only']={'healthy_any_evaluated':int(dev.healthy_evaluated_count.gt(0).sum()),'rch_any_evaluated':int(dev.rch_evaluated_count.gt(0).sum()),'unresolved_vital_rows':int(dev[[s+'_unresolved' for s in COLS]].any(axis=1).sum()),'complaint_flag_counts':{c:int(dev[c].sum()) for c in f if c.startswith('complaint_') and c!='complaint_missing'}}
    (dest/'audit_summary.json').write_text(json.dumps(summary,indent=2))
    pd.DataFrame({'feature':f.columns,'dtype':f.dtypes.astype(str).values,'development_nonmissing':f.loc[d.year.lt(2022)].notna().sum().values}).to_csv(dest/'feature_dictionary.csv',index=False)
    print(json.dumps(summary,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('destination');a=p.parse_args();run(a.source,a.destination)

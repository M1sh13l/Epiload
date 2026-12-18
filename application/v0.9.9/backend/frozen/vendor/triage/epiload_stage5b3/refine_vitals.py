"""EpiLoad Stage 5B.2: research features, not clinical decision rules."""
from pathlib import Path
import argparse, json, math, hashlib, platform
import numpy as np
import pandas as pd
import scipy.sparse as sp
import joblib, sklearn
from prepare_training import make_preprocessor, select_inputs, finite, BLOCKED, TARGET

RAW={'hr':'heart_rate','rr':'resp_rate','sbp':'sys_bp','dbp':'dias_bp','spo2':'spo2','temp':'temp_c'}
# RCH term, 3mo, 6mo, 1yr anchors: outer envelope only, NOT normality.
INFANT={'hr':(105,170),'rr':(20,60),'sbp':(60,105)}
AGE_BANDS=[-1,0,2,5,12,17,39,64,79, float('inf')]
AGE_LABELS=['infant','1-2','3-5','6-12','13-17','18-39','40-64','65-79','80+']

def features(d, retain_zeros=False):
    """Use the existing Stage 4 values and add features without touching labels."""
    x=d.copy()
    age=x.age
    for name in AGE_LABELS:
        bands=pd.cut(age,AGE_BANDS,labels=AGE_LABELS)
        x['refine_age_'+name]=(bands==name).astype(int)
    x['refine_age_topcoded']=age.eq(94).astype(int)
    for s,col in RAW.items():
        raw=pd.to_numeric(x[col],errors='coerce')
        if s=='temp': continue
        zero=raw.eq(0)
        x['refine_'+s+'_recorded_zero']=zero.astype(int)
        if retain_zeros:
            # Alternative only; keep all physiological derivatives and availability flags conservative.
            x.loc[zero,s+'_value']=0.
    x['refine_any_recorded_zero']=x[[f'refine_{s}_recorded_zero' for s in RAW if s!='temp']].any(axis=1).astype(int)
    for s,(lo,hi) in INFANT.items():
        v=d[s+'_value'] # conservative measurement even for zero-retaining variant
        valid=age.eq(0)&v.notna()
        x[f'infant_{s}_envelope_low_dev']=(lo-v).clip(lower=0).where(valid)
        x[f'infant_{s}_envelope_high_dev']=(v-hi).clip(lower=0).where(valid)
        x[f'infant_{s}_envelope_outside']=(v.lt(lo)|v.gt(hi)).astype(float).where(valid)
    flags=[f'infant_{s}_envelope_outside' for s in INFANT]
    x['infant_envelope_evaluated_count']=x[flags].notna().sum(axis=1).where(age.eq(0))
    x['infant_envelope_outside_count']=x[flags].sum(axis=1,min_count=1)
    return x

def validate_measurements(values, temperature_unit=None):
    """Prototype input contract. Reject malformed values; flag uncertain values. Not clinical validation."""
    unknown=set(values)-set(RAW)
    if unknown: raise ValueError(f'Unexpected fields: {sorted(unknown)}')
    out={}; flags=[]
    for s in RAW:
        v=values.get(s)
        if v is None: out[s]=None; flags.append(s+':missing'); continue
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v): raise ValueError(s+': finite numeric value required')
        v=float(v)
        if s=='temp':
            if temperature_unit not in ('C','F'): raise ValueError('Explicit temperature unit C or F required')
            v=(v-32)*5/9 if temperature_unit=='F' else v
            if v<=-273.15: raise ValueError('Temperature at or below absolute zero')
            # Review-only software guard against likely unit errors; not a clinical threshold.
            if not 25<=v<=45: flags.append('temp:verify_units_or_measurement')
        else:
            if v<0 or (s=='spo2' and v>100): raise ValueError(s+': outside mathematical domain')
            if v==0: flags.append(s+':zero_requires_review')
            if s in ('hr','dbp') and v==998: flags.append(s+':nonnumeric_source_code_or_entry_error'); out[s]=None; continue
            # No deletion or clipping for other positive extremes.
        out[s]=v
    if out['sbp'] is not None and out['dbp'] is not None and out['dbp']>out['sbp']: flags.append('bp:inverted_requires_review')
    return {'normalized':out,'review_flags':flags,'research_only':True}

def self_test(d):
    assert validate_measurements({'temp':98.6},'F')['normalized']['temp']==37.
    assert validate_measurements({'hr':0})['normalized']['hr']==0
    assert 'hr:zero_requires_review' in validate_measurements({'hr':0})['review_flags']
    assert validate_measurements({'hr':998})['normalized']['hr'] is None
    assert 'bp:inverted_requires_review' in validate_measurements({'sbp':60,'dbp':80})['review_flags']
    assert 'temp:verify_units_or_measurement' in validate_measurements({'temp':32},'F')['review_flags']
    for v,u in [({'spo2':101},None),({'rr':-1},None),({'temp':37},None),({'hr':float('inf')},None),({'hr':True},None)]:
        try: validate_measurements(v,u); raise AssertionError('invalid value accepted')
        except ValueError: pass
    x=features(d); y=features(d,True)
    assert x[TARGET].equals(d[TARGET]) and y[TARGET].equals(d[TARGET])
    assert x.source_row_index.equals(d.source_row_index)
    for s in RAW:
        if s=='temp': continue
        z=d[RAW[s]].eq(0)
        assert x.loc[z,s+'_value'].isna().all() and y.loc[z,s+'_value'].eq(0).all()
        assert x.loc[~z,s+'_value'].equals(y.loc[~z,s+'_value'])
    for col in ['shock_index','mean_arterial_pressure','pulse_pressure','healthy_abnormal_count','rch_abnormal_count']:
        assert x[col].equals(y[col])
    for s,(lo,hi) in INFANT.items():
        col=f'infant_{s}_envelope_outside';v=d[s+'_value'];valid=d.age.eq(0)&v.notna()
        assert x.loc[~valid,col].isna().all()
        assert x.loc[valid,col].eq((v.lt(lo)|v.gt(hi)).loc[valid]).all()
    assert x[[c for c in x if c.startswith('refine_age_') and c!='refine_age_topcoded']].sum(axis=1).eq(1).all()
    assert not np.isinf(x.select_dtypes('number')).any().any()
    return x,y

def run(dataset, raw, output):
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    d=pd.read_csv(dataset); d=d[d.year<2022].copy()
    source=pd.read_csv(raw,usecols=['year','age',TARGET]);source=source[source.year<2022]
    assert d.source_row_index.tolist()==source.index.tolist()
    assert d[['year','age',TARGET]].reset_index(drop=True).equals(source[['year','age',TARGET]].reset_index(drop=True))
    x,y=self_test(d)
    base=json.loads(Path(__file__).with_name('feature_sets_stage5.json').read_text())['V5_intake']
    extra=[c for c in x if c not in d]; assert len(extra)==27
    configs={'V9_refined_masked':base+extra,'V10_refined_zero_retained':base+extra}
    results=[]
    for name,cols in configs.items():
        assert not set(cols)&BLOCKED and not any(c.startswith(('target_','audit_','hist_')) for c in cols)
        data=y if name.startswith('V10') else x
        a=select_inputs(data[data.year<=2020],cols);b=select_inputs(data[data.year==2021],cols)
        pre=make_preprocessor(cols); t=pre.fit_transform(a);v=pre.transform(b);finite(t);finite(v)
        assert t.shape[1]==v.shape[1]
        joblib.dump(pre,out/(name+'_preprocessor.joblib'),compress=3)
        restored=joblib.load(out/(name+'_preprocessor.joblib')); np.testing.assert_allclose(restored.transform(b.iloc[:10]).toarray(),pre.transform(b.iloc[:10]).toarray())
        results.append(dict(configuration=name,inputs=len(cols),processed=t.shape[1],train_rows=t.shape[0],validation_rows=v.shape[0],finite=True,reload_verified=True))
    pd.DataFrame(results).to_csv(out/'pipeline_validation.csv',index=False)
    (out/'feature_sets_5b2.json').write_text(json.dumps(configs,indent=2))
    pd.DataFrame({'feature':extra,'development_nonmissing':[x[c].notna().sum() for c in extra]}).to_csv(out/'feature_dictionary.csv',index=False)
    z=d.groupby(TARGET).audit_any_zero_vital.agg(['sum','count']);z.columns=['zero_rows','encounters'];z.to_csv(out/'zero_by_triage.csv')
    infant=d.age.eq(0);inf=[]
    for s in INFANT:
        col=x.loc[infant,f'infant_{s}_envelope_outside'];inf.append(dict(vital=s,evaluable=int(col.notna().sum()),outside=int(col.eq(1).sum()),inside_envelope_uncertain=int(col.eq(0).sum()),unavailable=int(col.isna().sum())))
    pd.DataFrame(inf).to_csv(out/'infant_envelope_audit.csv',index=False)
    summary=dict(development_rows=len(d),infants=int(infant.sum()),infants_any_evaluable=int(x.infant_envelope_evaluated_count.gt(0).sum()),infants_any_outside=int(x.infant_envelope_outside_count.gt(0).sum()),zero_rows=int(d.audit_any_zero_vital.sum()),zero_high_emergency=int(d.loc[d[TARGET].le(2),'audit_any_zero_vital'].sum()),additional_features=len(extra),self_tests_passed=True,raw_label_alignment=True,test_transformed=False,classifier_trained=False,python=platform.python_version(),sklearn=sklearn.__version__,pandas=pd.__version__,numpy=np.__version__,joblib=joblib.__version__)
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(summary);print(pd.DataFrame(results));print(pd.DataFrame(inf));print(z)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('dataset');p.add_argument('raw');p.add_argument('output');a=p.parse_args();run(a.dataset,a.raw,a.output)

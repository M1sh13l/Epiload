"""Stage 5 research preprocessing: no classifier training or final-test scoring."""
import argparse, json, hashlib, platform
from pathlib import Path
import numpy as np
import pandas as pd
import scipy.sparse as sp
import sklearn, joblib
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.feature_extraction.text import TfidfVectorizer
TARGET='target_triage_acuity'
TEXT='chief_complaint_text'
CATS={'sex','age_group','ems_arrival'}
BLOCKED={'year','split','source_row_index',TARGET,'target_high_emergency','wait_time_minutes','vitals_during_visit','intervention_iv_fluids','insurance','no_payment','region','race'}
def configurations(path):
    old=json.loads(Path(path).read_text())
    cfg={k:old[k] for k in ['V1','V2','V3','V4']}
    cfg['V4_keywords']=[c for c in cfg['V4'] if c!=TEXT]
    cfg['V5_intake']=cfg['V4']+['pain_score','ems_arrival']
    for cols in cfg.values():
        assert len(set(cols))==len(cols) and not set(cols)&BLOCKED
        assert not any(c.startswith(('target_','audit_','hist_')) for c in cols)
    return cfg
def select_inputs(d,cols):
    x=d.loc[:,cols].copy()
    if TEXT in cols:
        x[TEXT]=x[TEXT].fillna('').astype(str)
        x.loc[x.complaint_missing.eq(1),TEXT]=''
    if 'ems_arrival' in cols:
        x['ems_arrival']=x['ems_arrival'].replace({'Blank':'Unknown'}).fillna('Unknown')
    for c in set(cols)&CATS:
        x[c]=x[c].astype(object).where(x[c].notna(),np.nan)
    return x
def make_preprocessor(cols,scaled=True):
    cats=[c for c in cols if c in CATS]; nums=[c for c in cols if c not in CATS and c!=TEXT]
    steps=[('impute',SimpleImputer(strategy='median',add_indicator=True,keep_empty_features=True))]
    if scaled: steps.append(('scale',StandardScaler()))
    blocks=[('numeric',Pipeline(steps),nums)]
    if cats: blocks.append(('categorical',Pipeline([('impute',SimpleImputer(strategy='constant',fill_value='Unknown')),('encode',OneHotEncoder(handle_unknown='ignore'))]),cats))
    if TEXT in cols: blocks.append(('complaint',TfidfVectorizer(ngram_range=(1,2),min_df=3,max_features=6000,sublinear_tf=True),TEXT))
    return ColumnTransformer(blocks,sparse_threshold=1.0)
def finite(a):
    assert np.isfinite(a.data if sp.issparse(a) else a).all()
def run(data_path,sets_path,out,raw_path=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    d=pd.read_csv(data_path);cfg=configurations(sets_path)
    assert d[TARGET].isin(range(1,6)).all() and d.year.isin(range(2018,2023)).all() and d.source_row_index.is_unique
    assert d.target_high_emergency.eq(d[TARGET].le(2).astype(int)).all()
    assert d.split.eq(d.year.map({2018:'train',2019:'train',2020:'train',2021:'validation',2022:'test'})).all()
    if raw_path:
        raw=pd.read_csv(raw_path,usecols=[TARGET,'year','age'])
        assert d.source_row_index.tolist()==list(range(len(raw)))
        for c in raw: assert d[c].equals(raw[c]),c
    tr=d[d.year.le(2020)].copy();va=d[d.year.eq(2021)].copy();dev=pd.concat([tr,va])
    # No test rows are fit or transformed.
    missing_cols=['hr_value','rr_value','sbp_value','dbp_value','spo2_value','temp_value','pain_score']
    missing=dev.groupby(TARGET)[missing_cols].agg(lambda s:s.isna().sum()).T
    missing.to_csv(out/'missing_counts_by_level.csv');missing.div(dev[TARGET].value_counts().sort_index(),axis=1).mul(100).to_csv(out/'missing_percent_by_level.csv')
    pd.crosstab(dev.year,dev[TARGET]).to_csv(out/'development_class_counts.csv')
    rows=[];details={}
    for name,cols in cfg.items():
        a,b=select_inputs(tr,cols),select_inputs(va,cols)
        pre=make_preprocessor(cols);xt=pre.fit_transform(a);xv=pre.transform(b)
        assert xt.shape[1]==xv.shape[1] and len(pre.get_feature_names_out())==xt.shape[1]
        finite(xt);finite(xv)
        med=pre.named_transformers_['numeric'].named_steps['impute'];nums=[c for c in cols if c not in CATS and c!=TEXT]
        assert np.allclose(med.statistics_,a[nums].median().fillna(0).to_numpy())
        sample=b.iloc[:2].copy();sample.loc[:,'sex']='UNSEEN_CATEGORY'
        if TEXT in cols: sample.loc[:,TEXT]='zzzepiloadvalidationonlytokenzzz'
        finite(pre.transform(sample))
        if TEXT in cols: assert 'zzzepiloadvalidationonlytokenzzz' not in pre.named_transformers_['complaint'].vocabulary_
        joblib.dump(pre,out/f'{name}_preprocessor.joblib',compress=3)
        restored=joblib.load(out/f'{name}_preprocessor.joblib');z=restored.transform(b.iloc[:5]);orig=pre.transform(b.iloc[:5]);assert np.allclose(z.toarray() if sp.issparse(z) else z,orig.toarray() if sp.issparse(orig) else orig)
        pd.Series(pre.get_feature_names_out(),name='transformed_feature').to_csv(out/f'{name}_transformed_features.csv',index=False)
        ha=pd.util.hash_pandas_object(a,index=False);hb=pd.util.hash_pandas_object(b,index=False)
        rows.append(dict(configuration=name,input_columns=len(cols),transformed_columns=xt.shape[1],train_rows=xt.shape[0],validation_rows=xv.shape[0],text_vocabulary=len(pre.named_transformers_['complaint'].vocabulary_) if TEXT in cols else 0,validation_rows_matching_train_predictor_hash=int(hb.isin(ha).sum()),finite_train_validation=True,training_medians_verified=True,serialization_verified=True))
        details[name]={'all_missing_training_numeric_columns':[c for c in nums if a[c].isna().all()]}
        print(rows[-1],flush=True)
    pd.DataFrame(rows).to_csv(out/'pipeline_validation.csv',index=False)
    (out/'feature_sets_final.json').write_text(json.dumps(cfg,indent=2));(out/'pipeline_details.json').write_text(json.dumps(details,indent=2))
    report=dict(rows=len(d),train=len(tr),validation=len(va),reserved_test=int(d.year.eq(2022).sum()),train_high_emergency=int(tr[TARGET].le(2).sum()),validation_high_emergency=int(va[TARGET].le(2).sum()),development_identical_row_flags=int(dev.audit_identical_row.sum()),raw_alignment_checked=bool(raw_path),input_sha256=hashlib.sha256(Path(data_path).read_bytes()).hexdigest(),versions=dict(python=platform.python_version(),pandas=pd.__version__,numpy=np.__version__,sklearn=sklearn.__version__,joblib=joblib.__version__),test_transformed=False,classifier_trained=False)
    (out/'run_summary.json').write_text(json.dumps(report,indent=2));print(report,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('dataset');p.add_argument('stage4_feature_sets');p.add_argument('output');p.add_argument('--raw');a=p.parse_args();run(a.dataset,a.stage4_feature_sets,a.output,a.raw)

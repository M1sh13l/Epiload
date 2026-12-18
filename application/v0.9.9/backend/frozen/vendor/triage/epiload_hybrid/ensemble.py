from pathlib import Path
import sys, numpy as np,pandas as pd, scipy.sparse as sp,joblib
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold,cross_val_predict
from sklearn.metrics import average_precision_score,roc_auc_score,brier_score_loss
O=Path(__file__).resolve().parent; R=O.parent; H=R/'epiload_hierarchy'; F=R/'epiload_refinement'
sys.path.insert(0,str(R/'epiload_stage5b3'))
from prepare_training import select_inputs
from refine_vitals import features as refine
from clinical_nlp import features as nlp
GATES=[(F/'gate__full__lr_rare2.joblib','full'),(H/'gate__compact__LightGBM.joblib','compact'),(H/'gate__compact__RandomForest.joblib','compact'),(H/'gate__full__LogisticRegression.joblib','full')]
def logit(p):
 p=np.clip(p,1e-6,1-1e-6);return np.log(p/(1-p))
def transform(d):
 f=nlp(refine(d));out={}
 for k in ('compact','full'):
  pp=joblib.load(H/f'{k}_preprocessor.joblib'); x=sp.csr_matrix(pp['preprocessor'].transform(select_inputs(f if k=='full' else d,pp['columns'])),dtype=np.float32)
  if pp['clip'] is not None:x.data=np.clip(x.data,-pp['clip'],pp['clip'])
  out[k]=x.toarray() if k=='compact' else x
 return out
def scores(x):return np.column_stack([logit(joblib.load(path).predict_proba(x[k])[:,1]) for path,k in GATES])
def run():
 d=pd.read_csv(R/'epiload_stage4/nhamcs_engineered.csv');m=pd.read_csv(R/'epiload_stage5b6/results/split_manifest.csv');d=d.merge(m[['source_row','partition']],left_on='source_row_index',right_on='source_row',validate='one_to_one');d=d[d.partition.isin(['calibration','threshold_selection'])].reset_index(drop=True);assert d.year.eq(2021).all();y=d.target_triage_acuity.to_numpy();cal=d.partition.eq('calibration').to_numpy();th=~cal;assert cal.sum()==th.sum()==2624
 x=transform(d);z=scores(x);b=(y<=2).astype(int);model=LogisticRegression(C=.1,max_iter=500);cv=StratifiedKFold(5,shuffle=True,random_state=4176);oof=cross_val_predict(model,z[cal],b[cal],cv=cv,method='predict_proba')[:,1];t=float(np.median(oof));model.fit(z[cal],b[cal]);g=model.predict_proba(z)[:,1];joblib.dump({'model':model,'threshold':t},O/'ensemble.joblib');old=joblib.load(F/'no_history_gate_calibrators.joblib')[0].predict_proba(z[:,0,None])[:,1];old_t=float(np.median(old[cal]));rows=[]
 for name,p,thr in [('previous_no_history',old,old_t),('new_ensemble',g,t)]:
  for mode,flag in [('calibration_threshold',p[th]>=thr),('top_half_diagnostic',np.isin(np.arange(th.sum()),np.argsort(-p[th],kind='stable')[:th.sum()//2]))]:
   yy=y[th];pos=yy<=2;rows.append(dict(model=name,mode=mode,threshold=thr if mode=='calibration_threshold' else None,ap=average_precision_score(pos,p[th]),auc=roc_auc_score(pos,p[th]),brier=brier_score_loss(pos,p[th]),high_recall=flag[pos].mean(),l1_capture=flag[yy==1].mean(),alert_rate=flag.mean(),precision=pos[flag].mean()))
 pd.DataFrame(rows).to_csv(O/'comparison.csv',index=False);print(pd.DataFrame(rows).to_string(index=False));pd.DataFrame({'source_row':d.loc[th,'source_row_index'],'actual':y[th],'ensemble_probability':g[th]}).to_csv(O/'ensemble_predictions.csv',index=False)
if __name__=='__main__':run()

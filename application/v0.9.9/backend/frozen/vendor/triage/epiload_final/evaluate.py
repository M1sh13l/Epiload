"""Frozen NHAMCS temporal evaluation. No fit or threshold search. Research only."""
import sys,json,hashlib,math,time
from pathlib import Path
P=Path(__file__).resolve().parent;R=P.parent
sys.path.insert(0,str(R/'epiload_hybrid'))
from workflow import infer,RAW
import pandas as pd,numpy as np
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support, confusion_matrix, average_precision_score, roc_auc_score,brier_score_loss,log_loss
FILES=['epiload_hybrid/ensemble.joblib','epiload_hybrid/workflow.py','epiload_hybrid/ensemble.py','epiload_stage4/engineer_features.py','epiload_stage5b3/prepare_training.py','epiload_stage5b3/refine_vitals.py','epiload_stage5b3/clinical_nlp.py','epiload_stage5b4/clinical_safety.py','epiload_hierarchy/compact_preprocessor.joblib','epiload_hierarchy/full_preprocessor.joblib','epiload_hierarchy/gate__compact__LightGBM.joblib','epiload_hierarchy/gate__compact__RandomForest.joblib','epiload_hierarchy/gate__full__LogisticRegression.joblib','epiload_hierarchy/upper__full__LogisticRegression.joblib','epiload_hierarchy/lower__full__SGD.joblib','epiload_refinement/gate__full__lr_rare2.joblib','epiload_refinement/no_history_upper_calibrators.joblib','epiload_refinement/no_history_lower_calibrators.joblib']
def hashes():return {f:hashlib.sha256((R/f).read_bytes()).hexdigest() for f in FILES}
def freeze():
 f=P/'freeze.json'
 if f.exists():raise RuntimeError('Freeze already exists')
 f.write_text(json.dumps({'version':'model1-research-1.0','threshold':0.10883799825406225,'upper_threshold':0.5,'lower':'argmax','confidence_review_cutoff':0.6,'partition':'final_test','targets':{'high_recall':0.90,'l1_capture':0.95,'alert_rate_max':0.50},'hashes':hashes()},indent=2))
def ratio(a,b):return float(a/b) if b else None
def wilson(k,n):
 if not n:return [None,None]
 p=k/n;z=1.95996398454;den=1+z*z/n;c=(p+z*z/(2*n))/den;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den;return [max(0,c-h),min(1,c+h)]
def stats(y,q,g):
 h=y<=2;f=q<=2;l=y==1;tp=int((h&f).sum());return dict(n=len(y),high_n=int(h.sum()),l1_n=int(l.sum()),accuracy=float(accuracy_score(y,q)),macro_f1=float(f1_score(y,q,labels=[1,2,3,4,5],average='macro',zero_division=0)),high_recall=ratio(tp,h.sum()),high_recall_ci=wilson(tp,int(h.sum())),l1_capture=ratio((l&f).sum(),l.sum()),l1_capture_ci=wilson(int((l&f).sum()),int(l.sum())),high_precision=ratio(tp,f.sum()),alert_rate=float(f.mean()),undertriage_high=ratio((h&~f).sum(),h.sum()),undertriage_any=float((q>y).mean()),overtriage_any=float((q<y).mean()),ap=float(average_precision_score(h,g)) if h.any() else None,auc=float(roc_auc_score(h,g)) if h.any() and (~h).any() else None,brier=float(brier_score_loss(h,g)))
def main():
 config=json.loads((P/'freeze.json').read_text());assert hashes()==config['hashes']; d=pd.read_csv(R/'epiload_stage4/nhamcs_engineered.csv',low_memory=False);m=pd.read_csv(R/'epiload_stage5b6/results/split_manifest.csv');assert np.array_equal(d.source_row_index,m.source_row) and np.array_equal(d.year,m.year);d=d.loc[m.partition.eq('final_test')].reset_index(drop=True);assert len(d)==10207 and d.year.eq(2022).all();y=d.target_triage_acuity.to_numpy();start=time.perf_counter();g,u,l,p,t=infer(d);assert t==config['threshold'] and np.isfinite(p).all() and np.allclose(p.sum(1),1);q=np.where(g>=t,np.where(u>=.5,1,2),l.argmax(1)+3);elapsed=time.perf_counter()-start
 s=stats(y,q,g);s.update(threshold=t,elapsed_batch_seconds=elapsed,majority_baseline=float((y==3).mean()),multiclass_log_loss=float(log_loss(y,p,labels=[1,2,3,4,5])),meets_targets=bool(s['high_recall']>=.9 and s['l1_capture']>=.95 and s['alert_rate']<=.5),scope='ML only; clinical observations unavailable');(P/'final_metrics.json').write_text(json.dumps(s,indent=2));pr,re,f1,n=precision_recall_fscore_support(y,q,labels=[1,2,3,4,5],zero_division=0);pd.DataFrame({'level':range(1,6),'precision':pr,'recall':re,'f1':f1,'support':n}).to_csv(P/'per_level.csv',index=False);pd.DataFrame(confusion_matrix(y,q,labels=[1,2,3,4,5]),index=range(1,6),columns=range(1,6)).to_csv(P/'confusion_matrix.csv',index_label='actual');sub=[]
 ages=pd.cut(d.age,[-1,0,17,39,64,79,120],labels=['infant','1-17','18-39','40-64','65-79','80+']);missing=d[list(RAW.values())].apply(pd.to_numeric,errors='coerce');missing=(missing.isna()|missing.le(0)|missing.ge(998)).sum(axis=1);miss=pd.cut(missing,[-1,0,2,6],labels=['none','1-2','3-6']);
 for col,group in [('age',ages),('sex',d.sex.fillna('Unknown')),('missing_vitals',miss)]:
  for k in group.unique():
   mask=(group==k).to_numpy();sub.append({'group':col,'value':str(k),**stats(y[mask],q[mask],g[mask])})
 pd.DataFrame(sub).to_csv(P/'subgroups.csv',index=False);bins=np.minimum((g*10).astype(int),9);cal=[]
 for b in range(10):
  z=bins==b
  if z.any():cal.append(dict(bin=b,n=int(z.sum()),mean_probability=float(g[z].mean()),observed_fraction=float((y[z]<=2).mean())))
 pd.DataFrame(cal).to_csv(P/'calibration.csv',index=False);print(json.dumps(s,indent=2),flush=True);print(pd.read_csv(P/'per_level.csv').to_string(index=False),flush=True)
if __name__=='__main__':
 if '--freeze' in sys.argv:freeze()
 else:main()

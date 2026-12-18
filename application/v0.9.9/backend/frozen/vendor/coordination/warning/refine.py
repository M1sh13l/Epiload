"""Retrospective warning calibration; original forecast models remain unchanged."""
import sys,json,argparse
from pathlib import Path
import numpy as np,pandas as pd,joblib
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import brier_score_loss,average_precision_score,roc_auc_score

def inputs(h,q,daily,peak,target):
 c=h[:,:,0];o=h[:,:,1];r=100*o/c;q=np.clip(q,1e-6,1-1e-6)
 return np.column_stack([np.log(q/(1-q)),peak-target,daily.max(1)-target,daily[:,:3].max(1)-target,r[:,-1]-target,r[:,-1]-r[:,-4],r[:,-1]-r[:,-8],r[:,-7:].std(1),c[:,-1],c[:,-1]-o[:,-1],(target-r[:,-1])*c[:,-1]/100,c[:,-1]-c[:,-8],(daily>=target).sum(1)])

def metrics(y,p,lead):
 tp=int((y&p).sum());fp=int((~y&p).sum());fn=int((y&~p).sum());tn=int((~y&~p).sum())
 return dict(n=len(y),tp=tp,fp=fp,fn=fn,tn=tn,accuracy=(tp+tn)/len(y),precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn),lead=float(lead[y&p].mean()) if tp else np.nan)

def choose(y,s,lead,mode,minimum=.9):
 order=np.argsort(-s,kind='stable');ss=s[order];yy=y[order];k=np.r_[np.flatnonzero(ss[:-1]!=ss[1:]),len(ss)-1];tp=np.cumsum(yy)[k];n=k+1;recall=tp/max(1,y.sum());prec=tp/n;f1=2*tp/(n+y.sum());f2=5*tp/(n+4*y.sum())
 if mode=='watch':
  valid=np.flatnonzero(recall>=minimum);j=max(valid,key=lambda i:(prec[i],recall[i])) if len(valid) else int(np.argmax(f2))
 else:j=int(np.argmax(f1))
 t=float(ss[k[j]]);return t,metrics(y,s>=t,lead)

def episodes(df,w,a,reset=2):
 d=df.assign(level=np.where(a,2,np.where(w,1,0)),watch=w,action=a).sort_values(['hospital','date']);notes=[]
 for hos,g in d.groupby('hospital',sort=False):
  last=None;level=0;quiet=0
  for x in g.itertuples():
   if last is None or (x.date-last).days!=1:level=0;quiet=0
   last=x.date
   if x.level==0:
    quiet+=1
    if quiet>=reset:level=0
   else:
    quiet=0
    if x.level>level:notes.append((hos,x.date,x.level,bool(x.label),x.crossdate))
    level=max(level,x.level)
 n=pd.DataFrame(notes,columns=['hospital','date','level','true','crossdate']);a2=n[n.level==2]
 def ev(g):return set(zip(g.hospital,g.crossdate))
 return dict(eligible_crossings=len(ev(d[d.label])),watch_crossings=len(ev(d[d.label&d.watch])),action_crossings=len(ev(d[d.label&d.action])),notified_crossings=len(ev(a2[a2.true.astype(bool)])),action_windows=int(a.sum()),notifications=len(a2),false_notifications=int((~a2.true.astype(bool)).sum()),watch_onsets=int((n.level==1).sum()),reset_quiet_days=reset),n

def main():
 p=argparse.ArgumentParser();p.add_argument('csv');p.add_argument('--base',required=True);p.add_argument('--out',required=True);args=p.parse_args();base=Path(args.base);sys.path.insert(0,str(base));from train_departments import load,build,features,predict
 out=Path(args.out);out.mkdir(parents=True,exist_ok=True);d=load(args.csv);rows=[];cal=[];epis=[];scores=[];chosen={}
 for dep in ['general','icu']:
  print('Building',dep,flush=True);h,y,c,dt,hos=build(d,dep);r=100*y/c;cur=100*h[:,-1,1]/h[:,-1,0];X=features(h,dt);end=dt+pd.Timedelta(days=7)
  b=joblib.load(base/'results'/f'{dep}_forecast.joblib');warn=joblib.load(base/'results'/f'{dep}_warnings.joblib');daily=predict(b['daily_name'],b['daily_model'],h,dt);peak=predict(b['peak_name'],b['peak_model'],h,dt,True)
  for target in [90,95,100]:
   label=r.max(1)>=target;eligible=cur<target;lead=np.argmax(r>=target,axis=1)+1
   ca=np.flatnonzero(eligible&(dt>=pd.Timestamp('2026-06-01'))&(end<pd.Timestamp('2026-08-01')));va=np.flatnonzero(eligible&(dt>=pd.Timestamp('2026-08-01'))&(end<pd.Timestamp('2026-09-01')));te=np.flatnonzero(eligible&(dt>=pd.Timestamp('2026-09-01')))
   name,m,oldwatch=warn[target];q=m.predict_proba(X)[:,1];Z=inputs(h,q,daily,peak,target)
   models={'platt':LogisticRegression(C=1),'fusion_logistic':make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=400)),'fusion_boost':HistGradientBoostingClassifier(max_iter=70,max_leaf_nodes=7,min_samples_leaf=60,l2_regularization=5,random_state=42)}
   pred={'raw':q,'peak_margin':peak-target,'daily_margin':daily.max(1)-target}
   for key,model in models.items():
    z=Z[:,:1] if key=='platt' else Z;model.fit(z[ca],label[ca]);pred[key]=model.predict_proba(z)[:,1]
   cand=[]
   for key,s in pred.items():
    t,met=choose(label[va],s[va],lead[va],'watch');a,am=choose(label[va],s[va],lead[va],'action');a=max(a,t);cand.append((key,t,a,met))
    for split,ix in [('selection',va),('test_reused',te)]:
     for pol,cut in [('watch',t),('notify',a)]:rows.append(dict(department=dep,target=target,model=key,policy=pol,split=split,cutoff=cut,**metrics(label[ix],s[ix]>=cut,lead[ix])))
     if key not in ('peak_margin','daily_margin'):cal.append(dict(department=dep,target=target,model=key,split=split,n=len(ix),brier=brier_score_loss(label[ix],s[ix]),ap=average_precision_score(label[ix],s[ix]),auc=roc_auc_score(label[ix],s[ix])))
   feasible=[x for x in cand if x[3]['recall']>=.9];key,t,a,_=max(feasible or cand,key=lambda x:(x[3]['precision'],x[3]['recall']));chosen[f'{dep}_{target}']={'score':key,'watch':t,'notify':a,'calibration_n':len(ca),'selection_n':len(va),'test_n':len(te)}
   joblib.dump(dict(department=dep,target=target,score=key,watch=t,notify=a,calibrator=models.get(key),feature_order=['logit','peak_margin','daily_margin','near_margin','current_margin','trend3','trend7','std7','capacity','free_beds','beds_to_threshold','capacity_change','days_over_threshold']),out/f'{dep}_{target}_refinement.joblib')
   df=pd.DataFrame(dict(hospital=hos[te],date=dt[te],label=label[te],crossdate=dt[te]+pd.to_timedelta(lead[te],unit='D')));s=pred[key];old=q[te]>=oldwatch;w=s[te]>=t;act=s[te]>=a
   for split,ix in [('selection',va),('test_reused',te)]:rows.append(dict(department=dep,target=target,model='original',policy='watch',split=split,cutoff=oldwatch,**metrics(label[ix],q[ix]>=oldwatch,lead[ix])))
   for pol,pw,pa in [('original_deduplicated',old,old),('refined_two_tier',w,act)]:
    e,n=episodes(df,pw,pa);epis.append(dict(department=dep,target=target,policy=pol,**e));n.assign(department=dep,target=target,policy=pol).to_csv(out/f'{dep}_{target}_{pol}_notifications.csv',index=False)
   scores.append(df.assign(department=dep,target=target,original_score=q[te],selected_score=s[te],watch=w,notify=act));print(dep,target,chosen[f'{dep}_{target}'],metrics(label[te],w,lead[te]),metrics(label[te],act,lead[te]),flush=True)
 pd.DataFrame(rows).to_csv(out/'warning_metrics.csv',index=False);pd.DataFrame(cal).to_csv(out/'calibration_metrics.csv',index=False);pd.DataFrame(epis).to_csv(out/'notification_metrics.csv',index=False);pd.concat(scores).to_csv(out/'test_predictions.csv.gz',index=False,compression='gzip');(out/'selected.json').write_text(json.dumps(chosen,indent=2))
if __name__=='__main__':main()

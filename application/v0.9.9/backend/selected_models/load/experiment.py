"""Chronological comparison and empirical interval calibration; research only."""
from pathlib import Path
import argparse, sys, json, hashlib
import numpy as np, pandas as pd, joblib
from lightgbm import LGBMRegressor, LGBMClassifier
from sklearn.metrics import average_precision_score

def extra(h,dt,base):
    c=h[:,:,0]; o=h[:,:,1]; r=100*o/c
    return np.column_stack([base.features(h,dt),r,o,c,np.diff(r,axis=1),r[:,-7:].min(1),r[:,-7:].max(1)])

def warning_score(bundle,ref,h,dt,base,refine,target,daily,peak):
    q=bundle[target][1].predict_proba(base.features(h,dt))[:,1]; name=ref['score']
    if name=='raw':return q
    if name=='peak_margin':return peak-target
    if name=='daily_margin':return daily.max(1)-target
    z=refine.inputs(h,q,daily,peak,target)
    return ref['calibrator'].predict_proba(z[:,:1] if name=='platt' else z)[:,1]

def main():
    pa=argparse.ArgumentParser();pa.add_argument('original',type=Path);pa.add_argument('--out',type=Path,default=Path(__file__).parent/'results');args=pa.parse_args();orig=args.original.resolve();out=args.out;out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(orig/'models'));sys.path.insert(0,str(orig/'warning'));import train_departments as base;import refine
    src=next((orig/'data').glob('*.csv'));d=base.load(src);print(d.attrs['audit'],flush=True)
    scores=[];intervals=[];alerts=[];selections={}
    for dep in ['icu','general']:
        h,y,c,dt,hos=base.build(d,dep);r=100*y/c;end=dt+pd.Timedelta(days=7);cur=100*h[:,-1,1]/h[:,-1,0]
        a,b,z=map(pd.Timestamp,['2026-06-01','2026-08-01','2026-09-01'])
        ix={'train':np.flatnonzero(end<a),'select':np.flatnonzero((dt>=a)&(end<b)),'calibrate':np.flatnonzero((dt>=b)&(end<z)),'test_reused':np.flatnonzero(dt>=z)};tr,va,ca,te=ix.values();print(dep,{k:len(v) for k,v in ix.items()},flush=True)
        old=joblib.load(orig/'models/results'/f'{dep}_forecast.joblib');ow=joblib.load(orig/'models/results'/f'{dep}_warnings.joblib');refs={t:joblib.load(orig/'warning/results'/f'{dep}_{t}_refinement.joblib') for t in [90,95,100]}
        od=base.predict(old['daily_name'],old['daily_model'],h,dt);op=base.predict(old['peak_name'],old['peak_model'],h,dt,True);X=extra(h,dt,base)
        pred={'original':od,'mean7':base.predict('mean7',None,h,dt),'persistence':base.predict('persistence',None,h,dt),'weekly':base.predict('weekly',None,h,dt)};pp={'original':op};models={}
        for name,obj in [('boost_mae','regression_l1'),('boost_mean','regression')]:
            ms=[];ps=[]
            for k in range(7):
                m=LGBMRegressor(objective=obj,n_estimators=70,num_leaves=19,min_child_samples=70,learning_rate=.08,reg_lambda=5,verbosity=-1,n_jobs=4,random_state=42);m.fit(X[tr],r[tr,k]);ms.append(m);ps.append(m.booster_.predict(X,num_threads=4))
            models[name]=ms;pred[name]=np.maximum(0,np.column_stack(ps));print(dep,name,flush=True)
        pred['blend']=.5*od+.25*pred['boost_mae']+.25*pred['boost_mean']
        pk=LGBMRegressor(objective='regression_l1',n_estimators=90,num_leaves=19,min_child_samples=70,learning_rate=.08,reg_lambda=5,verbosity=-1,n_jobs=4,random_state=42);pk.fit(X[tr],r[tr].max(1));pp['boost_peak']=np.maximum(0,pk.booster_.predict(X,num_threads=4));pp['blend_peak']=(op+pp['boost_peak'])/2
        def metrics(p,j):return base.daily_metrics(y[j],c[j],p[j],h[j,-1,0])
        chosen=min(['original','boost_mae','boost_mean','blend'],key=lambda name:metrics(pred[name],va)['weighted']);peakchosen=min(pp,key=lambda name:np.abs(pp[name][va]-r[va].max(1)).mean());p=pred[chosen]
        for split,j in ix.items():
            if split=='train':continue
            for name,v in pred.items():scores.append(dict(department=dep,target='daily',model=name,split=split,selected=name==chosen,n=len(j),**metrics(v,j)))
            for name,v in pp.items():scores.append(dict(department=dep,target='peak',model=name,split=split,selected=name==peakchosen,n=len(j),mae=np.abs(v[j]-r[j].max(1)).mean()))
        qs={str(l):np.quantile(np.abs(r[ca]-p[ca]),l,axis=0,method='higher') for l in [.8,.95]}
        for level,q in qs.items():
            lo=np.maximum(0,p[te]-q);hi=p[te]+q;inside=(r[te]>=lo)&(r[te]<=hi)
            for k in range(7):intervals.append(dict(department=dep,nominal=float(level),horizon=k+1,coverage=inside[:,k].mean(),mean_width=(hi-lo)[:,k].mean(),n=len(te),half_width_pp=q[k]))
        label=r.max(1)>=90;eligible=cur<90;lead=np.argmax(r>=90,axis=1)+1;eti=tr[eligible[tr]];evi=va[eligible[va]];eci=ca[eligible[ca]];ete=te[eligible[te]]
        wm=LGBMClassifier(n_estimators=100,num_leaves=19,min_child_samples=70,learning_rate=.06,reg_lambda=5,verbosity=-1,n_jobs=4,random_state=42);wm.fit(X[eti],label[eti]);nq=wm.predict_proba(X)[:,1];oq=warning_score(ow,refs[90],h,dt,base,refine,90,od,op)
        w,_=refine.choose(label[evi],nq[evi],lead[evi],'watch');n,_=refine.choose(label[evi],nq[evi],lead[evi],'action');n=max(w,n)
        for name,(q,watch,notify) in {'original':(oq,refs[90]['watch'],refs[90]['notify']),'boost_trial':(nq,w,n)}.items():
            for split,j in [('select',evi),('calibrate',eci),('test_reused',ete)]:
                for tier,t in [('watch',watch),('notify',notify)]:alerts.append(dict(department=dep,model=name,split=split,tier=tier,threshold=t,ap=average_precision_score(label[j],q[j]),**refine.metrics(label[j],q[j]>=t,lead[j])))
        selections[dep]={'daily':chosen,'peak':peakchosen,'warning':'original_refinement','counts':{k:len(v) for k,v in ix.items()}}
        joblib.dump(dict(department=dep,daily=chosen,peak=peakchosen,models={k:v for k,v in models.items() if k==chosen or chosen=='blend'},peak_model=pk if peakchosen!='original' else None,intervals=qs,original=old,original_warnings=ow,refinements=refs,warning_trial=wm,warning_trial_cuts=(w,n)),out/f'{dep}_bundle.joblib',compress=3)
        print(dep,'selected',chosen,peakchosen,'test',metrics(p,te),flush=True)
        for f,rows in [('forecast_metrics',scores),('interval_metrics',intervals),('warning_metrics',alerts)]:pd.DataFrame(rows).to_csv(out/(f+'.csv'),index=False)
        (out/'selection.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),audit=d.attrs['audit'],departments=selections),indent=2))
if __name__=='__main__':main()

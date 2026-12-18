"""EpiLoad: separate adult acute and ICU forecast benchmark (research only).
Input: original NYSDOH CSV export, or normalized CSV with date,hospital,
general_capacity,general_occupied,icu_capacity,icu_occupied.
Never use future actual capacity as a feature. Dates are shared across facilities.
"""
import argparse, re, json, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor, HistGradientBoostingClassifier
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import average_precision_score

ALIASES = {
'date':['as_of_date','date'],'hospital':['facility_pfi','hospital'],
'general_capacity':['total_staffed_acute_care_beds','total_staffed_acute_care','general_capacity'],
'general_occupied':['total_staffed_acute_care_beds_occupied','total_staffed_acute_care_1','general_occupied'],
'icu_capacity':['total_staffed_icu_beds','icu_capacity'],
'icu_occupied':['total_staffed_icu_beds_currently_occupied','total_staffed_icu_beds_1','icu_occupied']}

def load(path):
    d=pd.read_csv(path,dtype=str); d.columns=[re.sub(r'[^a-z0-9]+','_',s.lower()).strip('_') for s in d.columns]
    cols={k:next((a for a in v if a in d),None) for k,v in ALIASES.items()}
    if None in cols.values(): raise ValueError(f'Unrecognized CSV fields: {cols}. Columns: {list(d)}')
    d=d[list(cols.values())].rename(columns={v:k for k,v in cols.items()})
    d.date=pd.to_datetime(d.date,errors='coerce',format='mixed').dt.normalize()
    d=d.dropna(subset=['date','hospital']).copy()
    d.hospital=d.hospital.str.strip().str.lstrip('0')
    for k in list(ALIASES)[2:]: d[k]=pd.to_numeric(d[k],errors='coerce')
    raw=len(d);d=d.drop_duplicates();duplicates=raw-len(d)
    conflict=d.duplicated(['hospital','date'],keep=False);groups=d.loc[conflict,['hospital','date']].drop_duplicates().shape[0];removed=int(conflict.sum());d=d.loc[~conflict].copy()
    audit={'raw_rows':raw,'exact_normalized_duplicates_removed':duplicates,'conflicting_groups_quarantined':groups,'conflicting_rows_quarantined':removed,'clean_rows':len(d),'facilities':d.hospital.nunique()}
    for k in ['general','icu']:
        c=d[k+'_capacity'];o=d[k+'_occupied'];audit[k]={'missing':int((c.isna()|o.isna()).sum()),'zero_capacity':int((c==0).sum()),'above_capacity_retained':int(((c>0)&(o>c)).sum()),'above_200_pct_retained':int(((c>0)&(o>2*c)).sum())}
    d.attrs['audit']=audit;return d

# Histories are exactly 14 calendar days; no interpolation of future targets.
def build(d,department):
    data=[]
    for hospital,g in d.groupby('hospital'):
        g=g.set_index('date').sort_index().asfreq('D')
        cap=g[department+'_capacity'].to_numpy(float); occ=g[department+'_occupied'].to_numpy(float)
        bad=~np.isfinite(cap)|~np.isfinite(occ)|(cap<=0)|(occ<0)
        for i in range(13,len(g)-7):
            if bad[i-13:i+8].any():continue
            data.append((hospital,g.index[i],np.stack([cap[i-13:i+1],occ[i-13:i+1]],axis=1),occ[i+1:i+8].copy(),cap[i+1:i+8].copy()))
    if not data: raise ValueError(f'No complete windows for {department}')
    h=np.stack([x[2] for x in data]); y=np.stack([x[3] for x in data]); c=np.stack([x[4] for x in data]); dates=pd.DatetimeIndex([x[1] for x in data]); hos=np.array([x[0] for x in data]);return h,y,c,dates,hos

def features(h,dates):
    cap=h[:,:,0]; occ=h[:,:,1]; rate=100*occ/cap
    vals=[]
    for a in [cap,occ,rate,cap-occ]:
        vals += [a[:,-1],a[:,-2],a[:,-4],a[:,-7],a[:,-8],a[:,0],a[:,-3:].mean(1),a[:,-7:].mean(1),a.mean(1),a[:,-7:].std(1),a[:,-1]-a[:,-8]]
    vals += [np.sin(2*np.pi*dates.dayofweek/7),np.cos(2*np.pi*dates.dayofweek/7),np.sin(2*np.pi*dates.dayofyear/365.25),np.cos(2*np.pi*dates.dayofyear/365.25)]
    return np.column_stack(vals)

def reg(name):
    if name=='ridge':return make_pipeline(StandardScaler(),Ridge(alpha=30))
    if name=='extra_trees':return ExtraTreesRegressor(n_estimators=24,max_depth=12,min_samples_leaf=12,max_features=.55,n_jobs=4,random_state=42)
    if name=='random_forest':return RandomForestRegressor(n_estimators=18,max_depth=12,min_samples_leaf=15,max_features=.55,n_jobs=4,random_state=42)
    return None

def predict(name,model,h,dates,peak=False):
    rate=100*h[:,:,1]/h[:,:,0]
    if name=='persistence':p=np.tile(rate[:,-1,None],(1,7))
    elif name=='weekly':p=rate[:,-7:]
    elif name=='mean7':p=np.tile(rate[:,-7:].mean(1)[:,None],(1,7))
    else:return np.maximum(model.predict(features(h,dates)),0)
    return p.max(1) if peak else p

def daily_metrics(y,c,p,cap):
    r=100*y/c; e=np.abs(r-p); n=cap[:,None]*p/100; ae=np.abs(n-y); free_err=np.abs((cap[:,None]-n)-(c-y))
    return dict(mae=e.mean(),rmse=np.sqrt(np.mean((r-p)**2)),days1_3=e[:,:3].mean(),days4_7=e[:,3:].mean(),weighted=(2*e[:,:3].sum()+e[:,3:].sum())/(10*len(e)),count_mae=ae.mean(),available_mae=free_err.mean(),peak_mae=np.abs(r.max(1)-p.max(1)).mean())

def cls_metrics(y,p):
    tp=int((y&p).sum()); fp=int((~y&p).sum()); fn=int((y&~p).sum()); tn=int((~y&~p).sum())
    return dict(n=len(y),tp=tp,fp=fp,fn=fn,tn=tn,accuracy=(tp+tn)/max(1,len(y)),precision=tp/max(1,tp+fp),recall=tp/max(1,tp+fn),f1=2*tp/max(1,2*tp+fp+fn))

def thresholds(y,q):
    # Validation only. If no setting reaches 90% recall, pick highest F2.
    rows=[]
    for t in np.unique(np.r_[0,np.linspace(.02,.98,49),1.000001]):
        m=cls_metrics(y,q>=t); r=m['recall'];p=m['precision'];f2=5*p*r/max(1e-12,4*p+r);rows.append((float(t),m,f2))
    ok=[r for r in rows if r[1]['recall']>=.9]
    return max(ok,key=lambda a:(a[1]['precision'],a[1]['recall'])) if ok else max(rows,key=lambda a:a[2])

def perturb(h,kind,seed):
    x=h.copy();rng=np.random.default_rng(seed)
    if kind=='noise10':x[:,:,1]=np.maximum(x[:,:,1]*(1+rng.normal(0,.1,x.shape[:2])),0)
    if kind=='missing10':
        mask=rng.random(x.shape[:2])<.1;mask[:,0]=False
        for j in range(1,x.shape[1]):x[mask[:,j],j]=x[mask[:,j],j-1]
    if kind in ['delay3','delay7']:
        k=int(kind[-1]);x=np.concatenate([np.repeat(x[:,:1],k,axis=1),x[:,:-k]],axis=1)
    return x

def run(d,dept,out,train_end,val_end):
    h,y,c,dt,hos=build(d,dept);r=100*y/c;end=dt+pd.Timedelta(days=7)
    ix={'train':np.where(end<train_end)[0],'validation':np.where((dt>=train_end)&(end<val_end))[0],'test':np.where(dt>=val_end)[0]}
    if any(len(i)<30 for i in ix.values()):raise ValueError(f'Insufficient {dept} windows: '+str({k:len(v) for k,v in ix.items()}))
    tr,va,te=ix.values(); X=features(h,dt); results=[]; models={}; preds={}; names=['persistence','weekly','mean7','ridge','extra_trees','random_forest']
    for peak in [False,True]:
        for name in names:
            m=reg(name)
            if m is not None:m.fit(X[tr],r[tr].max(1) if peak else r[tr])
            print(dept, 'peak' if peak else 'daily', name, 'fit complete',flush=True)
            models[(peak,name)]=m
            for s,j in [('validation',va),('test',te)]:
                p=predict(name,m,h[j],dt[j],peak);preds[peak,name,s]=p
                metrics={'peak_mae':np.abs(r[j].max(1)-p).mean()} if peak else daily_metrics(y[j],c[j],p,h[j,-1,0])
                results.append(dict(department=dept,target='peak' if peak else 'daily',model=name,split=s,n=len(j),**metrics))
    result=pd.DataFrame(results);result.to_csv(out/f'{dept}_benchmark.csv',index=False)
    v=result[result.split=='validation']; daily=v[v.target=='daily'].sort_values('weighted').iloc[0].model; peak=v[v.target=='peak'].sort_values('peak_mae').iloc[0].model
    joblib.dump(dict(daily_name=daily,daily_model=models[False,daily],peak_name=peak,peak_model=models[True,peak],department=dept),out/f'{dept}_forecast.joblib')
    alerts=[]; bundles={}; audit=[]
    for threshold in [80,90,95,100]:
        curr=100*h[:,-1,1]/h[:,-1,0]; label=r.max(1)>=threshold
        # New crossing only; current threshold exceedances handled by live monitoring.
        ti=tr[curr[tr]<threshold]; vi=va[curr[va]<threshold]; ei=te[curr[te]<threshold]
        if min(len(ti),len(vi),len(ei))==0 or len(np.unique(label[ti]))<2 or len(np.unique(label[vi]))<2:
            audit.append({'threshold':threshold,'status':'insufficient training/validation positives or negatives','train':len(ti),'validation':len(vi),'test':len(ei)});continue
        variants={'logistic':make_pipeline(StandardScaler(),LogisticRegression(max_iter=500,class_weight='balanced')),'hist_gradient':HistGradientBoostingClassifier(max_iter=120,min_samples_leaf=30,random_state=42)}
        opts=[]
        for name,m in variants.items():
            m.fit(X[ti],label[ti]);q=m.predict_proba(X[vi])[:,1];t,metric,f2=thresholds(label[vi],q);opts.append((name,m,t,metric,f2))
        feasible=[a for a in opts if a[3]['recall']>=.9];winner=max(feasible,key=lambda a:a[3]['precision']) if feasible else max(opts,key=lambda a:a[4]);bundles[threshold]=(winner[0],winner[1],winner[2])
        for name,m,t,_,_ in opts:
            for split,j in [('validation',vi),('test',ei)]:
                q=m.predict_proba(X[j])[:,1];p=q>=t;metrics=cls_metrics(label[j],p)
                crossed=np.argmax(r[j]>=threshold,axis=1)+1; hit=label[j]&p
                alerts.append(dict(department=dept,threshold=threshold,method=name,selected=name==winner[0],prob_threshold=t,split=split,mean_days_until_crossing=float(crossed[hit].mean()) if hit.any() else np.nan,**metrics))
        for split,j in [('validation',vi),('test',ei)]:
            p=predict(peak,models[True,peak],h[j],dt[j],True)>=threshold;hit=label[j]&p; crossed=np.argmax(r[j]>=threshold,axis=1)+1;alerts.append(dict(department=dept,threshold=threshold,method='peak_baseline',selected=False,split=split,mean_days_until_crossing=float(crossed[hit].mean()) if hit.any() else np.nan,**cls_metrics(label[j],p)))
    pd.DataFrame(alerts).to_csv(out/f'{dept}_warnings.csv',index=False);pd.DataFrame(audit).to_csv(out/f'{dept}_warning_skips.csv',index=False);joblib.dump(bundles,out/f'{dept}_warnings.joblib')
    # Stress forecasts: delayed history padded with earliest observation, not a real reporting archive.
    stress=[]
    for s in ['clean','noise10','missing10','delay3','delay7']:
        for seed in ([17,42,83] if s in ['noise10','missing10'] else [17]):
            x=perturb(h[te],s,seed);p=predict(daily,models[False,daily],x,dt[te]);stress.append(dict(department=dept,scenario=s,seed=seed,**daily_metrics(y[te],c[te],p,x[:,-1,0])))
    pd.DataFrame(stress).to_csv(out/f'{dept}_stress.csv',index=False)
    p=preds[False,daily,'test'];season=[]
    for name,mask in [('winter',np.isin(dt[te].month,[12,1,2])),('other',~np.isin(dt[te].month,[12,1,2])),('rising_occupancy',h[te,-1,1]/h[te,-1,0]>h[te,-8,1]/h[te,-8,0]+.05)]:
        j=te[mask]
        if len(j):season.append(dict(department=dept,segment=name,n=len(j),**daily_metrics(y[j],c[j],p[mask],h[j,-1,0])))
    pd.DataFrame(season).to_csv(out/f'{dept}_segments.csv',index=False)
    print(dept, 'windows', {k:len(v) for k,v in ix.items()}, 'selected daily:',daily,'peak:',peak,flush=True)
    return dict(department=dept,windows={k:len(v) for k,v in ix.items()},hospitals=len(set(hos)),daily=daily,peak=peak,selected_daily_test=result[(result.split=='test')&(result.target=='daily')&(result.model==daily)].iloc[0].to_dict())

def main():
    p=argparse.ArgumentParser();p.add_argument('csv');p.add_argument('--out',default='department_results');p.add_argument('--train-end');p.add_argument('--val-end');args=p.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=True);d=load(args.csv)
    dates=sorted(d.date.unique());a=pd.Timestamp(args.train_end) if args.train_end else pd.Timestamp(dates[int(len(dates)*.6)]);b=pd.Timestamp(args.val_end) if args.val_end else pd.Timestamp(dates[int(len(dates)*.8)])
    if a>=b:raise ValueError('Invalid split dates')
    report={'input':str(args.csv),'rows':len(d),'train_end':str(a.date()),'val_end':str(b.date()),'date_min':str(d.date.min().date()),'date_max':str(d.date.max().date()),'departments':[],'audit':d.attrs['audit']}
    for dept in ['general','icu']:report['departments'].append(run(d,dept,out,a,b))
    (out/'summary.json').write_text(json.dumps(report,indent=2,default=str))
if __name__=='__main__':main()

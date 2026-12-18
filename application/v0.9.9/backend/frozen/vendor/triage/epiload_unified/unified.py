"""Research-only v3 assessment. The emergency flag never changes the primary level."""
from pathlib import Path
from dataclasses import replace
import json,hashlib,joblib,re
import numpy as np,pandas as pd
from scipy.special import expit
from workflow import raw_frame,ModelSuggestion,screen
P=Path(__file__).resolve().parent
FILES=['unified.py','ktas_adult_word_char_candidate.joblib','screen_models.joblib','screen_training.json','candidate_manifest.json']
def hashes():return {f:hashlib.sha256((P/f).read_bytes()).hexdigest() for f in FILES}
def verified():
 try:return hashes()==json.loads((P/'manifest.json').read_text())['hashes']
 except (OSError,ValueError,KeyError):return False
AVPU={'alert':1,'voice':2,'pain':3,'unresponsive':4}
ARRIVAL={'walking':1,'public_ambulance':2,'private_car':3,'private_ambulance':4,'public_transport':5,'wheelchair':6,'other':7}
def positive(m,x):
 if hasattr(m,'predict_proba'):return m.predict_proba(x)[:,1]
 return expit(m.decision_function(x))
def frames(inp):
 d,_=raw_frame(inp.age,inp.sex,inp.ems,inp.complaint,inp.pain,inp.measurements.model_dump(),inp.temperature_unit);r=d.iloc[0]
 # No inferred Korean arrival code or pain flag; optional exact fields preserve unknowns.
 a=ARRIVAL.get(inp.arrival_mode);m=AVPU.get(inp.observations.consciousness);sex={'Female':1,'Male':2}.get(inp.sex);inj={'No':1,'Yes':2}.get(inp.injury);painflag={'yes':1,'no':0}.get(inp.pain_present)
 cat=lambda v:str(v) if v is not None else 'unknown'
 text=inp.complaint;normalized=re.sub(r'\s+',' ',re.sub(r'[^a-z0-9\s]+',' ',text.lower()))
 x=pd.DataFrame([dict(Age=inp.age,SBP=r.sys_bp,DBP=r.dias_bp,HR=r.heart_rate,RR=r.resp_rate,BT=r.temp_c,NRS_pain=r.pain_score,Sex=cat(sex),**{'Arrival mode':cat(a)},Injury=cat(inj),Pain=cat(painflag),Mental=cat(m),Chief_complain=text,normalized=normalized)])
 z=pd.DataFrame([dict(age=inp.age,hr=r.heart_rate,rr=r.resp_rate,sbp=r.sys_bp,dbp=r.dias_bp,temp_c=r.temp_c,pain=r.pain_score,sex=inp.sex,ems=inp.ems,injury=inp.injury,mental={'alert':'Alert','voice':'Voice','pain':'Pain','unresponsive':'Unconscious'}.get(inp.observations.consciousness,'Unknown'),text=text)])
 # Treat zero/invalid physiology as missing, not a literal measurement. Zero handling differs from original direct fit; review flagged upstream.
 for frame,h,s,b,rr,t in [(x,'HR','SBP','DBP','RR','BT'),(z,'hr','sbp','dbp','rr','temp_c')]:
  for c in [h,s,b,rr,t]:frame.loc[frame[c]<=0,c]=np.nan
  frame['map']=(frame[s]+2*frame[b])/3;frame['pulse_pressure']=frame[s]-frame[b];frame['shock_index']=frame[h]/frame[s]
 return x,z

def direct_scores(x):
 m=joblib.load(P/'ktas_adult_word_char_candidate.joblib');p=m.predict_proba(x)[0];assert list(m.classes_)==[1,2,3,4,5] and np.isfinite(p).all() and np.isclose(p.sum(),1);return dict(source='ktas_adult_word_char',suggestion=int(np.argmax(p)+1),five_level_scores=p.tolist(),score_calibrated=False,uncertain=bool(p.max()<.6))
def screen_scores(z):
 m=joblib.load(P/'screen_models.joblib');s=positive(m['source'],m['source_prep'].transform(z));x=m['ktas_prep'].transform(z);t=np.c_[x,np.log(np.clip(np.c_[1-s,s],1e-6,1))];local=np.mean([positive(a,x) for a in m['local']],axis=0);transfer=np.mean([positive(a,t) for a in m['transfer']],axis=0);raw=(s+local+transfer)/3;g=float(m['calibrator'].predict_proba(np.log(np.clip(raw,1e-6,1-1e-6)/np.clip(1-raw,1e-6,1-1e-6))[:,None])[0,1]);assert np.isfinite(g);return dict(source='nhamcs_ktas_pooled_screen',score=g,threshold=float(m['threshold']),flag=bool(g>=m['threshold']),scope='internal calibration; not independently validated')

def augment(r,inp,previous=None,previous_review=None):
 old=r['prediction'];r['prediction']=None;r['suggested_level']=None;r['emergency_review']={'status':'not_run','flag':None};r['primary_source']=None;r['disagreement']=False;r['version']='3.0-research';s=r['screen'];a=s.assessment
 # Critical/invalid/unsupported/model failure conditions never result in a new class prediction.
 if r['status']!='research_suggestion_only' or s.action=='immediate_escalation':return r
 prelim=screen(a,None,previous,previous_review)
 if prelim.action=='immediate_escalation':r['screen']=prelim;r['status']='clinical_escalation_before_ml';return r
 missing_vitals=sum(v is None or v<=0 for v in inp.measurements.model_dump().values())
 if missing_vitals>=5:
  r['screen']=replace(prelim,action='priority_review' if prelim.action=='priority_review' else 'review_required',reasons=prelim.reasons+('essential_measurements_incomplete',));r['status']='incomplete_assessment';return r
 fallback=inp.age<18 or inp.observations.consciousness not in AVPU
 reasons=[];primary=None;emergency=None
 if not verified():
  r['screen']=replace(prelim,action='priority_review' if prelim.action=='priority_review' else 'review_required',reasons=prelim.reasons+('v3_artifacts_unverified',));r['status']='model_unavailable';return r
 if fallback:
  primary=dict(source='nhamcs_research_fallback',suggestion=old['suggestion'],five_level_scores=old['five_level_probabilities'],score_calibrated=False,calibration_note='component-calibrated NHAMCS; joint distribution not independently calibrated',uncertain=True)
  emergency=dict(status='fallback',source='nhamcs_research_fallback',score=old['p_high'],flag=bool(old['suggestion']<=2));reasons.append('adult_ktas_not_applicable')
 else:
  try:
   x,z=frames(inp);primary=direct_scores(x)
  except Exception as e:
   r['status']='primary_model_unavailable';r['screen']=replace(prelim,action='priority_review' if prelim.action=='priority_review' else 'review_required',reasons=prelim.reasons+('ktas_primary_unavailable',));r['error_type']=type(e).__name__;return r
  try:emergency=screen_scores(z)|{'status':'available'}
  except Exception as e:
   emergency=dict(status='unavailable',flag=None,reason=type(e).__name__);reasons.append('emergency_screen_unavailable')
  if inp.arrival_mode=='unknown' or inp.injury=='Unknown' or inp.pain_present=='unknown':reasons.append('ktas_category_unknown')
  if inp.pain_present=='no' and inp.pain is not None and inp.pain>0:reasons.append('pain_input_conflict')
  if inp.arrival_mode in ('public_ambulance','private_ambulance') and inp.ems=='No' or inp.arrival_mode in ('walking','private_car','public_transport') and inp.ems=='Yes':reasons.append('arrival_input_conflict')
 # Rebuild safety from the same clinical observations and new primary suggestion; no NH routing override.
 lev=primary['suggestion'];uncertain=bool(primary['uncertain'] or reasons or a.measurement_review_flags or a.nlp_review_flags);primary['uncertain']=uncertain
 s=screen(a,ModelSuggestion(lev,'epiload-v3-'+primary['source'],a.assessment_id,uncertain),previous,previous_review)
 flag=emergency['flag'];disagree=bool(flag is not None and bool(flag)!=bool(lev<=2));priority=bool(flag or lev<=2)
 if flag:reasons.append('additional_emergency_screen_flag')
 if disagree:reasons.append('primary_screen_disagreement')
 action=s.action
 if priority and action!='immediate_escalation':action='priority_review'
 elif reasons and action=='routine_clinician_review':action='review_required'
 r.update(prediction=primary,suggested_level=lev,primary_source=primary['source'],emergency_review=emergency|{'combined_priority_review':priority},disagreement=disagree,screen=replace(s,action=action,reasons=s.reasons+tuple(reasons)))
 return r

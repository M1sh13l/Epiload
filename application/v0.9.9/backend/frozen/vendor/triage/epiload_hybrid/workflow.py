"""Synthetic demo/research only. Never a clinically validated triage decision."""
from ensemble import *
from dataclasses import replace
sys.path[:0]=[str(R/'epiload_stage4'),str(R/'epiload_stage5b4')]
from engineer_features import features as engineer
from refine_vitals import validate_measurements
from clinical_nlp import parse
from clinical_safety import Assessment,ModelSuggestion,screen,confirm,BINARY
import math
RAW={'hr':'heart_rate','rr':'resp_rate','sbp':'sys_bp','dbp':'dias_bp','spo2':'spo2','temp':'temp_c'}
def raw_frame(age,sex,ems,complaint,pain,measurements,temperature_unit):
 if type(age) is not int or not 0<=age<=120:raise ValueError('Age in completed years required')
 if sex not in ('Male','Female','Unknown') or ems not in ('Yes','No','Unknown'):raise ValueError('Invalid category')
 if pain is not None and (isinstance(pain,bool) or not isinstance(pain,(float,int)) or not math.isfinite(pain) or not 0<=pain<=10):raise ValueError('Invalid pain score')
 if not isinstance(complaint,str) or len(complaint)>4000:raise ValueError('Invalid complaint')
 checked=validate_measurements(measurements,temperature_unit);raw={v:checked['normalized'][k] for k,v in RAW.items()};flags=list(checked['review_flags'])
 if age>=94:flags.append('age_topcoded')
 if age==0:flags.append('infant_reference_uncertain')
 d=pd.DataFrame([dict(age=min(age,94),sex=sex,ems_arrival=ems,chief_complaint_text=complaint,pain_score=pain,**raw)])
 for c in list(RAW.values())+['pain_score']:d[c]=pd.to_numeric(d[c],errors='coerce')
 return pd.concat([d,engineer(d)],axis=1),flags

def infer(d):
 x=transform(d);meta=joblib.load(O/'ensemble.joblib');g=meta['model'].predict_proba(scores(x))[:,1];u=joblib.load(H/'upper__full__LogisticRegression.joblib').predict_proba(x['full']);l=joblib.load(H/'lower__full__SGD.joblib').predict_proba(x['full']);uc=joblib.load(F/'no_history_upper_calibrators.joblib')[0];lc=joblib.load(F/'no_history_lower_calibrators.joblib');u=uc.predict_proba(logit(u[:,1])[:,None])[:,1];l=np.column_stack([c.predict_proba(logit(l[:,i])[:,None])[:,1] for i,c in enumerate(lc)]);l/=l.sum(axis=1,keepdims=True);p=np.column_stack([g*u,g*(1-u),(1-g)[:,None]*l]);return g,u,l,p,meta['threshold']

def assess(a,*,age,sex,ems,complaint,pain,measurements,temperature_unit,history=None,previous=None,previous_review=None):
 # Do not run model before examining clinician-reported critical findings.
 prelim=screen(a,None,previous,previous_review)
 def result(s,status,pred=None,notes=None):return {'screen':s,'status':status,'prediction':pred,'notes':notes,'history':history,'history_used_by_ml':False}
 if prelim.action=='immediate_escalation':return result(prelim,'clinical_escalation_before_ml')
 try:d,flags=raw_frame(age,sex,ems,complaint,pain,measurements,temperature_unit);notes=parse(complaint)
 except (ValueError,TypeError) as e:
  a=replace(a,measurement_review_flags=a.measurement_review_flags+('invalid_input:'+str(e),));return result(screen(a,None,previous,previous_review),'invalid_input')
 a=replace(a,measurement_review_flags=a.measurement_review_flags+tuple(flags),nlp_review_flags=a.nlp_review_flags+tuple(notes['review_flags']))
 if not complaint.strip() or sex=='Unknown' or 'arabic_or_mixed_language_not_validated' in notes['review_flags'] or 'temp:verify_units_or_measurement' in flags:return result(screen(a,None,previous,previous_review),'unsupported_or_unverified_input',notes=notes)
 try:
  g,u,l,p,t=infer(d);g=float(g[0]);u=float(u[0]);l=l[0];p=p[0];lev=(1 if u>=.5 else 2) if g>=t else int(l.argmax()+3)
  uncertain=bool(p.max()<.6 or flags or notes['review_flags'] or (g>=t and max(u,1-u)<.8));s=screen(a,ModelSuggestion(lev,'hybrid-research-v1',a.assessment_id,uncertain),previous,previous_review)
  return result(s,'research_suggestion_only',{'p_high':g,'five_level_probabilities':p.tolist(),'suggestion':lev,'uncertain':uncertain},notes)
 except Exception as e:
  a=replace(a,measurement_review_flags=a.measurement_review_flags+('model_pipeline_unavailable',));r=result(screen(a,None,previous,previous_review),'model_unavailable',notes=notes);r['error_type']=type(e).__name__;return r

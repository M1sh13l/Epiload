"""Local, synthetic-only EpiLoad research API. No clinical use or public deployment."""
import os,sys,json,sqlite3,secrets
from pathlib import Path
from datetime import datetime,timezone,timedelta
from uuid import uuid4
from dataclasses import asdict
from typing import Literal,Annotated
from fastapi import FastAPI,HTTPException,Depends,Header
from pydantic import BaseModel,Field,ConfigDict,StrictFloat,StrictInt
P=Path(__file__).resolve().parent;R=P.parent
sys.path.insert(0,str(R/'epiload_hybrid'))
from workflow import assess,Assessment,ModelSuggestion,confirm,BINARY
from clinical_safety import Screen,Review
from evaluate import hashes
sys.path.insert(0,str(R/'epiload_unified'))
from unified import augment,verified
app=FastAPI(title='EpiLoad — synthetic research API',version='3.0.0',description='Research demonstration only. Do not enter real patient information. Not validated for clinical decisions.')
Tri=Literal['yes','no','unknown']; Num=StrictFloat|StrictInt
class Strict(BaseModel):
 model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
class Observations(Strict):
 consciousness:Literal['alert','voice','pain','unresponsive','unknown']='unknown'
 stability:Literal['stable','unstable','unknown']='unknown'
 change:Literal['improving','unchanged','worsening','unknown','not_applicable']='unknown'
 airway_compromise:Tri='unknown';severe_respiratory_distress:Tri='unknown';circulatory_instability:Tri='unknown';active_seizure:Tri='unknown';severe_bleeding:Tri='unknown';new_neurological_symptoms:Tri='unknown';immediate_intervention_needed:Tri='unknown';high_risk_deterioration:Tri='unknown'
class Measurements(Strict):
 hr:Num|None=None;rr:Num|None=None;sbp:Num|None=None;dbp:Num|None=None;spo2:Num|None=None;temp:Num|None=None
DemoID=Annotated[str,Field(pattern=r'^DEMO-[A-Za-z0-9_-]{1,40}$')]
class Intake(Strict):
 synthetic:Literal[True]
 patient_id:DemoID
 assessor_id:DemoID
 age:Annotated[StrictInt,Field(ge=0,le=120)]
 sex:Literal['Male','Female','Unknown']
 ems:Literal['Yes','No','Unknown']
 injury:Literal['Yes','No','Unknown']='Unknown'
 arrival_mode:Literal['walking','public_ambulance','private_car','private_ambulance','public_transport','wheelchair','other','unknown']='unknown'
 pain_present:Tri='unknown'
 complaint:Annotated[str,Field(max_length=4000)]
 pain:Num|None=None
 measurements:Measurements
 temperature_unit:Literal['C','F']|None=None
 history:dict[str,Tri]=Field(default_factory=dict,max_length=50)
 observations:Observations=Field(default_factory=Observations)
class Reassessment(Intake):
 previous_assessment_id:str
class Confirmation(Strict):
 synthetic:Literal[True]
 patient_id:DemoID
 assessment_id:str
 reviewer_id:DemoID
 confirmed_level:Annotated[StrictInt,Field(ge=1,le=5)]
 rationale:Annotated[str,Field(min_length=1,max_length=1000)]
 flags_acknowledged:bool=Field(strict=True)
 escalation_addressed:bool=Field(default=False,strict=True)
def auth(x_demo_key:Annotated[str|None,Header()]=None):
 key=os.environ.get('EPILOAD_DEMO_KEY','');
 if not key:raise HTTPException(503,'Set EPILOAD_DEMO_KEY before using the local demo')
 if not x_demo_key or not secrets.compare_digest(x_demo_key,key):raise HTTPException(401,'Invalid demo key')
def db():
 path=os.environ.get('EPILOAD_DEMO_DB',str(P/'demo.sqlite3'));c=sqlite3.connect(path,timeout=15);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('CREATE TABLE IF NOT EXISTS assessments (id TEXT PRIMARY KEY, patient TEXT NOT NULL, seq INTEGER NOT NULL, data TEXT NOT NULL, review TEXT, UNIQUE(patient,seq))');c.commit();return c
def decode_screen(x):
 return Screen(Assessment(**x['assessment']),ModelSuggestion(**x['model']) if x['model'] else None,x['action'],tuple(x['reasons']),tuple(x['missing']),tuple(x['conflicts']),x['research_only'],x['version'])
def decode_review(x,s):return Review(s,**{k:v for k,v in x.items() if k!='screen'}) if x else None
def now(after=None):
 t=datetime.now(timezone.utc)
 if after:t=max(t,datetime.fromisoformat(after)+timedelta(microseconds=1))
 return t.isoformat()
def latest(c,patient):return c.execute('SELECT * FROM assessments WHERE patient=? ORDER BY seq DESC LIMIT 1',(patient,)).fetchone()
def perform(inp,reassess=False):
 c=db()
 try:
  c.execute('BEGIN IMMEDIATE');old=latest(c,inp.patient_id)
  if not reassess and old:raise HTTPException(409,'Existing encounter; use reassess')
  if reassess and (not old or old['id']!=inp.previous_assessment_id):raise HTTPException(409,'Reassessment must reference latest assessment')
  ps=decode_screen(json.loads(old['data'])['screen']) if old else None;pr=decode_review(json.loads(old['review']),ps) if old and old['review'] else None
  ts=now(pr.reviewed_at if pr else ps.assessment.assessed_at if ps else None);aid=str(uuid4());obs=inp.observations.model_dump()
  a=Assessment(inp.patient_id,aid,ts,inp.assessor_id,old['id'] if old else None,**obs)
  r=assess(a,age=inp.age,sex=inp.sex,ems=inp.ems,complaint=inp.complaint,pain=inp.pain,measurements=inp.measurements.model_dump(),temperature_unit=inp.temperature_unit,history=inp.history,previous=ps,previous_review=pr)
  r=augment(r,inp,ps,pr)
  r['screen']=asdict(r['screen']);r['intake']=inp.model_dump();r['confirmed_level']=None;r['research_only']=True;r['warning']='Unvalidated research scores; not a clinical triage recommendation. Clinician confirmation required; synthetic data only.'
  c.execute('INSERT INTO assessments(id,patient,seq,data) VALUES(?,?,?,?)',(aid,inp.patient_id,old['seq']+1 if old else 1,json.dumps(r,allow_nan=False)));c.commit();return r
 except ValueError as e:raise HTTPException(422,str(e))
 finally:c.close()
@app.get('/health')
def health():
 try:ok=hashes()==json.loads((P/'freeze.json').read_text())['hashes'] and verified()
 except (OSError,ValueError,KeyError):ok=False
 return {'status':'artifacts_verified' if ok else 'artifact_check_failed','research_only':True,'clinical_use':False}
@app.get('/api/triage/model-info',dependencies=[Depends(auth)])
def info():
 return {'freeze':json.loads((P/'freeze.json').read_text()),'nhamcs_v1_temporal_metrics':json.loads((P/'final_metrics.json').read_text()),'clinical_use':False,'ktas':'Adult direct word+character classifier; uncalibrated scores','version':'3.0-research','emergency_screen':json.loads((R/'epiload_unified'/'screen_training.json').read_text()),'primary_evaluation':'See epiload_unified/adult_site_results.csv; historical development folds, not validation of full-data refit','history_used_by_ml':False}
@app.post('/api/triage/assess',dependencies=[Depends(auth)])
def initial(inp:Intake):return perform(inp)
@app.post('/api/triage/reassess',dependencies=[Depends(auth)])
def reassess(inp:Reassessment):return perform(inp,True)
@app.post('/api/triage/confirm',dependencies=[Depends(auth)])
def record_confirmation(inp:Confirmation):
 c=db()
 try:
  c.execute('BEGIN IMMEDIATE');row=latest(c,inp.patient_id)
  if not row or row['id']!=inp.assessment_id:raise HTTPException(409,'Only latest assessment can be confirmed')
  if row['review']:raise HTTPException(409,'Confirmation already recorded; reassess instead')
  s=decode_screen(json.loads(row['data'])['screen']);r=confirm(s,reviewer_id=inp.reviewer_id,reviewed_at=now(s.assessment.assessed_at),confirmed_level=inp.confirmed_level,rationale=inp.rationale,flags_acknowledged=inp.flags_acknowledged,escalation_addressed=inp.escalation_addressed);value=asdict(r);c.execute('UPDATE assessments SET review=? WHERE id=?',(json.dumps(value),row['id']));c.commit();return value
 except ValueError as e:raise HTTPException(422,str(e))
 finally:c.close()
@app.get('/api/triage/history/{patient_id}',dependencies=[Depends(auth)])
def history(patient_id:DemoID):
 c=db()
 try:
  rows=c.execute('SELECT * FROM assessments WHERE patient=? ORDER BY seq',(patient_id,)).fetchall()
  if not rows:raise HTTPException(404,'Synthetic encounter not found')
  return {'patient_id':patient_id,'research_only':True,'assessments':[{'sequence':r['seq'],'assessment':json.loads(r['data']),'confirmation':json.loads(r['review']) if r['review'] else None} for r in rows]}
 finally:c.close()

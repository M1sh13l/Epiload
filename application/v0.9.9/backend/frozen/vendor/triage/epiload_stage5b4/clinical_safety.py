"""Research/demo-only review workflow. Not a validated triage algorithm."""
from dataclasses import dataclass, asdict, fields
from datetime import datetime
from typing import Optional
import math

VERSION='5B.4.1'
TRI={'yes','no','unknown'}
BINARY=('airway_compromise','severe_respiratory_distress','circulatory_instability','active_seizure','severe_bleeding','new_neurological_symptoms','immediate_intervention_needed','high_risk_deterioration')
CRITICAL=BINARY[:5]+('immediate_intervention_needed',)

def ident(x):
    if not isinstance(x,str) or not x.strip(): raise ValueError('Nonempty identifier required')
    return x

def stamp(x):
    if not isinstance(x,str): raise ValueError('ISO timestamp required')
    d=datetime.fromisoformat(x.replace('Z','+00:00'))
    if d.utcoffset() is None: raise ValueError('Timezone required')
    return d

def level(x):
    if type(x) is not int or x not in range(1,6): raise ValueError('Level must be integer 1–5')
    return x

@dataclass(frozen=True)
class Assessment:
    encounter_id:str
    assessment_id:str
    assessed_at:str
    assessor_id:str
    previous_assessment_id:Optional[str]=None
    consciousness:str='unknown'
    stability:str='unknown'
    change:str='unknown'
    airway_compromise:str='unknown'
    severe_respiratory_distress:str='unknown'
    circulatory_instability:str='unknown'
    active_seizure:str='unknown'
    severe_bleeding:str='unknown'
    new_neurological_symptoms:str='unknown'
    immediate_intervention_needed:str='unknown'
    high_risk_deterioration:str='unknown'
    measurement_review_flags:tuple[str,...]=()
    nlp_review_flags:tuple[str,...]=()
    def __post_init__(self):
        for x in (self.encounter_id,self.assessment_id,self.assessor_id): ident(x)
        stamp(self.assessed_at)
        if self.previous_assessment_id is not None:
            ident(self.previous_assessment_id)
            if self.previous_assessment_id==self.assessment_id: raise ValueError('Self link')
        if self.consciousness not in {'alert','voice','pain','unresponsive','unknown'}: raise ValueError('Invalid AVPU')
        if self.stability not in {'stable','unstable','unknown'}: raise ValueError('Invalid stability')
        if self.change not in {'improving','unchanged','worsening','unknown','not_applicable'}: raise ValueError('Invalid change')
        for k in BINARY:
            if getattr(self,k) not in TRI: raise ValueError(k+' invalid')
        for k in ('measurement_review_flags','nlp_review_flags'):
            v=getattr(self,k)
            if not isinstance(v,(list,tuple)) or any(not isinstance(s,str) or not s.strip() for s in v): raise ValueError(k+' invalid')
            object.__setattr__(self,k,tuple(v))

@dataclass(frozen=True)
class ModelSuggestion:
    level:int
    model_version:str
    assessment_id:str
    uncertain:bool
    def __post_init__(self):
        level(self.level);ident(self.model_version);ident(self.assessment_id)
        if type(self.uncertain) is not bool: raise ValueError('Explicit uncertainty boolean required')

@dataclass(frozen=True)
class Screen:
    assessment:Assessment
    model:Optional[ModelSuggestion]
    action:str
    reasons:tuple[str,...]
    missing:tuple[str,...]
    conflicts:tuple[str,...]
    research_only:bool=True
    version:str=VERSION

@dataclass(frozen=True)
class Review:
    screen:Screen
    reviewer_id:str
    reviewed_at:str
    confirmed_level:int
    rationale:str
    flags_acknowledged:bool
    escalation_addressed:bool
    research_only:bool=True

def screen(a:Assessment, model:Optional[ModelSuggestion]=None, previous:Optional[Screen]=None, previous_review:Optional[Review]=None)->Screen:
    if model is not None and model.assessment_id!=a.assessment_id: raise ValueError('Stale model result')
    if previous is None and (a.previous_assessment_id is not None or previous_review is not None): raise ValueError('Previous assessment required')
    if previous is not None:
        p=previous.assessment
        if a.encounter_id!=p.encounter_id or a.previous_assessment_id!=p.assessment_id or stamp(a.assessed_at)<=stamp(p.assessed_at): raise ValueError('Invalid reassessment link or chronology')
        if a.change=='not_applicable': raise ValueError('Change must be assessed on reassessment')
        if previous_review is not None and (previous_review.screen!=previous or stamp(previous_review.reviewed_at)>stamp(a.assessed_at)): raise ValueError('Invalid previous review')
    elif a.change not in {'unknown','not_applicable'}: raise ValueError('Change requires linked prior assessment')
    immediate=[k for k in CRITICAL if getattr(a,k)=='yes']
    if a.consciousness=='unresponsive': immediate.append('unresponsive')
    if a.stability=='unstable': immediate.append('clinician_reported_instability')
    priority=[k for k in ('new_neurological_symptoms','high_risk_deterioration') if getattr(a,k)=='yes']
    if a.consciousness in {'voice','pain'}: priority.append('reduced_responsiveness')
    if a.change=='worsening': priority.append('clinician_reported_worsening')
    missing=[k for k in BINARY+('consciousness','stability') if getattr(a,k)=='unknown']
    if previous is not None and a.change=='unknown': missing.append('change')
    conflicts=[]
    if a.stability=='stable' and immediate: conflicts.append('stable_with_critical_findings')
    if a.immediate_intervention_needed=='no' and any(k!='immediate_intervention_needed' for k in immediate): conflicts.append('intervention_no_with_critical_findings')
    if model is not None and model.level>=3 and (immediate or priority): conflicts.append('lower_model_urgency_with_clinical_concern')
    if previous is not None and previous.action in {'immediate_escalation','priority_review'} and (previous_review is None or not previous_review.escalation_addressed):
        immediate.append('unresolved_prior_escalation') if previous.action=='immediate_escalation' else priority.append('unresolved_prior_priority_review')
    reasons=immediate+priority+list(a.measurement_review_flags)+list(a.nlp_review_flags)
    if model is None: reasons.append('model_unavailable')
    else:
        if model.uncertain: reasons.append('model_uncertain')
        if model.level<=2: priority.append('model_high_urgency_suggestion');reasons.append('model_high_urgency_suggestion')
    if missing: reasons.append('unknown_clinical_findings')
    if immediate: action='immediate_escalation'
    elif priority: action='priority_review'
    elif missing or reasons or conflicts: action='review_required'
    else: action='routine_clinician_review'
    return Screen(a,model,action,tuple(reasons),tuple(missing),tuple(conflicts))

def confirm(s:Screen,*,reviewer_id:str,reviewed_at:str,confirmed_level:int,rationale:str,flags_acknowledged:bool,escalation_addressed:bool=False)->Review:
    ident(reviewer_id); level(confirmed_level); ident(rationale)
    if stamp(reviewed_at)<stamp(s.assessment.assessed_at): raise ValueError('Review precedes assessment')
    if type(flags_acknowledged) is not bool or not flags_acknowledged: raise ValueError('Explicit acknowledgment required')
    if type(escalation_addressed) is not bool: raise ValueError('Explicit escalation state required')
    if s.action in {'immediate_escalation','priority_review'} and not escalation_addressed: raise ValueError('Escalation must be addressed before recording final assessment')
    # Deliberate human authority: clinician supplies level and rationale, never assigned by software.
    return Review(s,reviewer_id,reviewed_at,confirmed_level,rationale,flags_acknowledged,escalation_addressed)

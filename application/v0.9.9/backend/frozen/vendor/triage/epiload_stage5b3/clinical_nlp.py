"""Research-only English complaint parser. No diagnosis or clinical decision rules."""
import re, unicodedata
from collections import defaultdict
import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.compose import ColumnTransformer
from prepare_training import make_preprocessor, TEXT
TERMS={
'chest_pain':r'chest pain|retrosternal pain|chest tightness|chest pressure',
'dyspnea':r'shortness of breath|dyspnea|difficulty breathing|breathlessness|respiratory distress',
'seizure':r'seizures?|convulsions?|epileptic fits?',
'stroke_related':r'stroke|cerebrovascular disease|facial droop|slurred speech|speech disturbances?|disorders of speech|neurologic(?:al)? weakness|weakness\s*\(neurologic\)|one.sided weakness|disorders of motor functions',
'altered_consciousness':r'unresponsive|unconscious|altered (?:mental status|consciousness)|loss of consciousness|confusion',
'syncope':r'syncope|fainting|passed out', 'palpitations':r'palpitations?|racing heart',
'abdominal_pain':r'abdominal pain|stomach pain|belly pain','vomiting':r'vomiting|emesis|throwing up',
'fever':r'fever|febrile|chills','cough':r'cough(?:ing)?','bleeding':r'bleeding|hemorrhage',
 'trauma':r'injury|injuries|trauma|fracture|laceration|fall|fell','headache':r'headache|pain in head','rash':r'rash|hives',
'hypertension':r'hypertension|high blood pressure','diabetes':r'diabetes(?: mellitus)?','asthma':r'asthma','copd':r'copd|chronic obstructive pulmonary disease','heart_failure':r'congestive heart failure|heart failure','coronary_disease':r'coronary artery disease','pulmonary_embolism':r'pulmonary embolism','allergic_reaction':r'allergic reaction|anaphylaxis','psychiatric':r'suicidal ideation|suicidal thoughts|psychiatric problems|self harm','urinary':r'dysuria|painful urination|urinary symptoms','poisoning':r'overdose|poisoning'}
ALIASES={'sob':'shortness of breath','dyspnoea':'dyspnea','dyspena':'dyspnea','sezuire':'seizure','seziure':'seizure','vomitting':'vomiting','vommiting':'vomiting','abd pain':'abdominal pain','abdo pain':'abdominal pain','htn':'hypertension','dm':'diabetes','chf':'congestive heart failure','haemorrhage':'hemorrhage','unresponsve':'unresponsive','chset pain':'chest pain','fvr':'fever','n/v':'nausea and vomiting','ams':'altered mental status','c/o':'reports','h/o':'history of','hx':'history of','pmh':'past medical history','pt':'patient','s/p':'status post','r/o':'rule out','fhx':'family history of'}
AMBIG={'cp':'chest_pain','cva':'stroke_related','fits':'seizure','pe':'pulmonary_embolism','cad':'coronary_disease','loc':'altered_consciousness','sz':'seizure','ha':'headache'}
PATTERNS={k:re.compile(r'\b(?:'+v+r')\b') for k,v in TERMS.items()}
REPLACER=re.compile(r'(?<!\w)(?:'+ '|'.join(re.escape(k) for k in sorted(ALIASES,key=len,reverse=True))+r')(?!\w)')
AMBIG_RE=re.compile(r'\b(?:'+'|'.join(AMBIG)+r')\b')
STATUS=['current','negated','historical','suspected','other_person','ambiguous']
CUES=re.compile(r'\b(?P<other_person>family history of|mother(?: has| had| with)?|father(?: has| had| with)?|sister(?: has| had| with)?|brother(?: has| had| with)?)\b|\b(?P<suspected>possible|suspected|concern for|rule out|cannot rule out|question of|if)\b|\b(?P<negated>denies|denied|negative for|no evidence of|no|without|not experiencing)\b|\b(?P<historical>past medical history(?: of)?|history of|status post|previous|prior|remote|resolved)\b|\b(?P<current>now|currently|reports|patient has|patient is experiencing|presenting with|complains of|today with)\b')
BOUNDARY=re.compile(r'[;\n!]|(?<!\d)\.(?!\d)|\b(?:but|however|although|except|whereas)\b')
MISSING={'','unknown','blank','blank/unknown','not recorded','none','nan','unknown/blank'}
def normalize(note):
    if note is None or pd.isna(note): return ''
    if not isinstance(note,str): raise TypeError('Complaint must be text')
    note=unicodedata.normalize('NFKC',note).casefold().strip()
    if note in MISSING: return ''
    note=re.sub(r'\bno\s+(?:change|improvement)\s+in\b','ongoing',note)
    return re.sub(r'[ \t]+',' ',REPLACER.sub(lambda m:ALIASES[m.group()],note))
def parse(note):
    text=normalize(note); mentions=[]; review=[]
    if re.search(r'[\u0600-\u06ff]',text): review.append('arabic_or_mixed_language_not_validated')
    if '...' in text or '…' in text: review.append('possibly_truncated_text')
    for clause in BOUNDARY.split(re.sub(r"\?", "?;", text)):
        cues=list(CUES.finditer(clause))
        matches=[(m.start(),m.end(),k,m.group(),False) for k,p in PATTERNS.items() for m in p.finditer(clause)]
        matches += [(m.start(),m.end(),AMBIG[m.group()],m.group(),True) for m in AMBIG_RE.finditer(clause)]
        for a,b,k,phrase,ambig in sorted(matches):
            preceding=[m for m in cues if m.end()<=a];status=preceding[-1].lastgroup if preceding else 'current'
            tail=clause[b:]
            if re.match(r'\s+(?:is |was )?(?:denied|absent|negative)\b',tail): status='negated'
            elif re.match(r'\s+(?:has |had )?(?:resolved|last year|years ago|yesterday|last night)\b',tail) and status=='current': status='historical'
            if re.match(r'\s*\?',tail) and status=='current': status='suspected'
            if ambig: review.append('ambiguous_abbreviation:'+phrase);status='ambiguous'
            mentions.append({'concept':k,'status':status,'phrase':phrase})
    grouped=defaultdict(set)
    for m in mentions: grouped[m['concept']].add(m['status'])
    for k,states in grouped.items():
        if len(states)>1: review.append('multiple_contexts:'+k)
    if text and not mentions: review.append('no_supported_concept')
    return {'normalized':text,'mentions':mentions,'review_flags':sorted(set(review)),'requires_clinician_confirmation':True}
CONCEPT_COLS=[f'nlp_{k}_{s}' for k in TERMS for s in STATUS]
EXTRA=['nlp_missing','nlp_unrecognized','nlp_ambiguous_count','nlp_multiple_context_count','nlp_truncated','nlp_unsupported_language']
def features(d):
    x=d.copy();records=[];texts=[];cache={}
    for note in x[TEXT].fillna(''):
        if note not in cache: cache[note]=parse(note)
        p=cache[note];texts.append(p['normalized'] or '__missing_complaint__');r=dict.fromkeys(CONCEPT_COLS,0)
        for m in p['mentions']: r[f"nlp_{m['concept']}_{m['status']}"]=1
        r.update(nlp_missing=int(not p['normalized']),nlp_unrecognized=int('no_supported_concept' in p['review_flags']),nlp_ambiguous_count=sum(f.startswith('ambiguous_abbreviation:') for f in p['review_flags']),nlp_multiple_context_count=sum(f.startswith('multiple_contexts:') for f in p['review_flags']),nlp_truncated=int('possibly_truncated_text' in p['review_flags']),nlp_unsupported_language=int('arabic_or_mixed_language_not_validated' in p['review_flags']));records.append(r)
    x=pd.concat([x,pd.DataFrame(records,index=x.index)],axis=1);x['nlp_normalized_text']=texts
    return x
def make_nlp_preprocessor(cols, chars=False):
    base=make_preprocessor([c for c in cols if c!='nlp_normalized_text']);blocks=list(base.transformers)
    if 'nlp_normalized_text' in cols:
        blocks.append(('word',TfidfVectorizer(ngram_range=(1,2),min_df=3,max_features=6000,sublinear_tf=True,dtype=np.float32),'nlp_normalized_text'))
        if chars: blocks.append(('char',TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),min_df=5,max_features=12000,sublinear_tf=True,dtype=np.float32),'nlp_normalized_text'))
    return ColumnTransformer(blocks,sparse_threshold=1.0)
